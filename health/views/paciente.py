import json
import uuid
from django_resaas.useraccess.services.person_registration_service import documents_with_files

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status as http_status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response

from django_resaas.saas.core.base.views import BaseAPIView, registerView
from django_resaas.saas.core.base.permissions import isPermited
from django_resaas.saas.core.utils.translate import Translate
from django_resaas.saas.core.decorators import resaas_action
from django.utils.dateparse import parse_date
from rest_framework.response import Response

from health.models.exam_parameter import ExamParameter
from health.models.result_parameter_value import ResultParameterValue
from health.services import lab_result_service, patient_card_service, patient_portal_service
from django_resaas.saas.core.utils import (
    PDF,
    all,
    fail,
    make_barcode_b64,
    png_bytes_to_b64,
)
from django_resaas.organizations.models.entity import Entity
from django_resaas.useraccess.models.person import Person

from health.models.consent_grant import ConsentGrant
from health.models.paciente import Paciente
from health.serializers.consent_grant import ConsentGrantSerializer
from health.serializers.paciente import PacienteSerializer
from health.serializers.patient_merge import PatientMergeSerializer
from health.services.consent_service import ConsentService
from health.services.patient_matching_service import PatientMatchingService
from health.services.patient_registration_service import (
    require_identity_document,
    register_patient,
    generate_nid,
    PatientRegistrationError,
    PatientAlreadyExists,
)
from health.services.patient_merge_service import PatientMergeService
from health.services.patient_timeline_service import PatientTimelineService
from health.services.pdf_properties import pdf_properties


def _as_drf_validation_error(exc):
    return DRFValidationError(
        exc.messages if hasattr(exc, "messages") else str(exc)
    )


def _query_dates(params):
    """?from=&to= as dates (YYYY-MM-DD). A value that is not a date is a
    ValueError - parse_date() alone returns None and the filter would be
    silently dropped."""
    out = []
    for key in ("from", "to"):
        raw = (params.get(key) or "").strip()
        value = parse_date(raw) if raw else None
        if raw and value is None:
            raise ValueError(key)
        out.append(value)
    return tuple(out)


@registerView("pacientes")
class PacienteAPIView(BaseAPIView):
    queryset = Paciente.objects.all()
    serializer_class = PacienteSerializer

    def create(self, request, *args, **kwargs):
        data = request.data.copy()
        data["nid"] = generate_nid()
        data["state"] = "Active"

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self._check_identity_document(serializer.validated_data.get("person"))

        paciente = serializer.save(
            entity_id=request.entity_id,
            branch_id=request.branch_id,
            created_by=request.user,
            updated_by=request.user,
        )

        return all(
            request,
            data=self.get_serializer(paciente).data,
            status=201,
        )

    # change_paciente: the patient's Person keeps an identity document
    # (type + number) of this Entity, or the change is refused
    def perform_update(self, serializer):
        self._check_identity_document(serializer.instance.person)
        super().perform_update(serializer)

    def _check_identity_document(self, person):
        try:
            require_identity_document(self.request, person)
        except PatientRegistrationError as exc:
            raise DRFValidationError(exc.errors)

    # =========================
    # REGISTRATION (add_paciente)
    # =========================
    # Person(+reuse)/Document/PersonContact/Paciente, all in one DB
    # transaction (patient_registration_service.register_patient) - the
    # health-side twin of EmployeeAPIView.register, same payload shape
    # (multipart: a JSON `payload` + the new person's photo + one file per
    # document) and same double permission check. Duplicate detection is
    # the shared PersonAPIView.match, called by the frontend BEFORE this.
    @resaas_action(detail=False, methods=["post"])
    def register(self, request, *args, **kwargs):
        try:
            payload = json.loads(request.data.get("payload") or "{}")
        except (TypeError, ValueError):
            return Response(
                {"detail": Translate.tdc(request, "Invalid payload.")},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        person_id = payload.get("person_id") or None

        # add_paciente/register_paciente already gate the action itself;
        # these are the EXTRA capabilities the specific payload exercises.
        required_extra = []

        if not person_id:
            required_extra.append("add_person")
        if payload.get("documents"):
            required_extra.append("add_document")
        if payload.get("contacts"):
            required_extra.append("add_personcontact")

        missing = [p for p in required_extra if not isPermited(request=request, role=p)]

        if missing:
            return Response(
                {"detail": f"{Translate.tdc(request, 'Missing permission(s)')}: {', '.join(missing)}."},
                status=http_status.HTTP_403_FORBIDDEN,
            )

        # each document may carry several files (_file_keys)
        documents = documents_with_files(request, payload.get("documents"))

        try:
            paciente = register_patient(
                request=request,
                person_id=person_id,
                person_data=payload.get("person"),
                photo=request.FILES.get("person_photo"),
                documents=documents,
                contacts=payload.get("contacts"),
                patient_data=payload.get("patient") or {},
            )
        except PatientAlreadyExists as exc:
            return Response(
                {
                    "detail": Translate.tdc(request, "This person is already a patient in this branch."),
                    "existing_paciente_id": str(exc.paciente.id),
                },
                status=http_status.HTTP_409_CONFLICT,
            )
        except PatientRegistrationError as exc:
            return Response(exc.errors, status=http_status.HTTP_400_BAD_REQUEST)

        return Response(
            PacienteSerializer(paciente, context={"request": request}).data,
            status=http_status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"])
    def pdf(self, request, *args, **kwargs):
        paciente = self.get_object()
        person = paciente.person
        user = getattr(person, "user", None)

        # the Person's photo; the user's profile picture as a fallback
        profile_b64 = self.file_to_b64(getattr(person, "photo", None)) or (
            self.file_to_b64(getattr(user, "profile", None)) if user else None
        )

        return PDF(
            "saude/paciente.html",
            request,
            **patient_card_service.pdf_context(request, paciente),
            **pdf_properties("Patient card", paciente),
            logo_b64=self.file_to_b64(getattr(paciente.entity, "logo", None)),
            profile_b64=profile_b64,
            verify_object=paciente,  # the QR code: the verification link (core/utils PDF())
            barcode_b64=make_barcode_b64(str(paciente.nid or paciente.id)),
        )

    @staticmethod
    def file_to_b64(file):
        try:
            if file and file.path:
                with open(file.path, "rb") as content:
                    return png_bytes_to_b64(content.read())
        except Exception:
            pass

        return None

    def get_pdf_list_context(self, request, queryset):
        context = super().get_pdf_list_context(request, queryset)
        context.update({
            "titulo": "Lista de Pacientes",
            "pacientes": queryset,
        })
        return context

    @resaas_action(
        methods=["get"],
        detail=False,
        label="Search Candidates",
        icon="search",
        tooltip="Procurar Paciente já existente noutra Entity antes de registar um novo",
        position="t",
        order=1,
    )
    def search_candidates(self, request):
        """
        Fase 1 da iniciativa Patient longitudinal (ver
        docs/architecture/patient-longitudinal-health-pharmacy.md) -
        sugere Paciente/Person já existentes, cross-entity, sem
        nunca criar ou fundir automaticamente. Acção explícita e
        própria (não `list` genérico) para não expor varrimento
        livre de Person entre Entities - só quem tiver a permission
        `search_candidates_paciente` pode chamar.
        """
        params = request.query_params

        candidates = PatientMatchingService.find_candidates(
            nid=params.get("nid"),
            identifier=params.get("identifier"),
            email=params.get("email"),
            phone=params.get("phone"),
            name=params.get("name"),
            date_of_birth=params.get("date_of_birth") or None,
        )

        if candidates is None:
            return fail(
                request,
                "At least one search criterion is required "
                "(nid, identifier, email, phone, or name + date_of_birth).",
                status=400,
            )

        return all(request, candidates=candidates)

    @resaas_action(
        methods=["get"],
        detail=False,
        label="Timeline",
        icon="timeline",
        tooltip="Linha do tempo clínica, incluindo eventos autorizados de outras Entities",
        position="t",
        order=1,
    )
    def timeline(self, request):
        """
        Fase 4 (ver docs/architecture/patient-longitudinal-health-pharmacy.md)
        - por person_id (não paciente pk): a Entity actual pode não
        ter sequer um Paciente próprio para esta Person ainda (ex.:
        primeiro acesso via emergency access). Nunca usa o
        get_object()/get_queryset() tenant-scoped - a agregação
        cross-entity é feita explicitamente pelo service, sempre
        filtrada pelo scope autorizado.
        """
        person_id = request.query_params.get("person_id")

        if not person_id:
            return fail(request, "person_id is required.", status=400)

        person = Person.objects.filter(id=person_id).first()

        if not person:
            return fail(request, "Person not found.", status=404)

        requesting_entity = self.get_request_entity(request)

        events = PatientTimelineService.build_timeline(
            person=person,
            requesting_entity=requesting_entity,
        )

        return all(request, events=events)

    # ------------------------------------------------------------------
    # Patient portal access (saude/services/patient_portal_service.py)
    # PROTECTED: grant_portal_access_paciente (both actions); the patient
    # is get_object() - inside the current Entity/Branch.
    # ------------------------------------------------------------------

    @resaas_action(methods=["post"], detail=True, label="Grant portal access", icon="key")
    def grant_portal_access(self, request, *args, **kwargs):
        """Gives the patient's account the Patient profile at the patient's
        Branch and returns the username - and, when the person has no permanent
        password yet, a new temporary password, shown once."""
        return Response(patient_portal_service.grant(request, self.get_object()))

    @resaas_action(methods=["post"], detail=True, label="Revoke portal access", icon="key_off",
                   permission="grant_portal_access_paciente")
    def revoke_portal_access(self, request, *args, **kwargs):
        patient_portal_service.revoke(request, self.get_object())
        return Response({"portal_access": False})

    # ------------------------------------------------------------------
    # Structured laboratory history (saude/services/lab_result_service.py)
    # PROTECTED: lab_evolution_paciente. The patient is get_object() -
    # inside the current Entity/Branch - never a free patient id; values
    # are limited to that patient and to the current Entity.
    # ------------------------------------------------------------------

    def _lab_values(self, request):
        patient = self.get_object()
        return ResultParameterValue.objects.filter(
            result__paciente=patient, entity_id=request.entity_id
        )

    @resaas_action(methods=["get"], detail=True, label="Lab parameters", icon="query_stats",
                   permission="lab_evolution_paciente", visible=False)
    def lab_parameters(self, request, *args, **kwargs):
        """Parameters this patient has validated values for (to pick one)."""
        values = lab_result_service.current_revision_values(
            self._lab_values(request).filter(result__validado=True, result__na_lixeira=False)
        )
        rows = (
            values.values("parameter_code", "parameter_name", "unit", "data_type", "parameter__graphable")
            .order_by("parameter_code", "-recorded_at")
        )
        seen, parameters = set(), []
        for row in rows:
            if row["parameter_code"] in seen:
                continue
            seen.add(row["parameter_code"])
            parameters.append({
                "code": row["parameter_code"],
                "name": row["parameter_name"],
                "unit": row["unit"],
                # numeric and graphable (a deleted parameter: its numeric snapshot decides)
                "graphable": row["data_type"] in ExamParameter.NUMERIC_TYPES
                and row["parameter__graphable"] is not False,
            })
        return Response(parameters)

    @resaas_action(methods=["get"], detail=True, label="Lab summary", icon="science",
                   permission="lab_evolution_paciente", visible=False)
    def lab_summary(self, request, *args, **kwargs):
        """The patient's open exams and latest RELEASED results with the
        previous value of each parameter (lab phase 13, consultation panel).
        Data only: no interpretation."""
        return Response(lab_result_service.doctor_summary(self.get_object(), request.entity_id))

    # The patient's exam requests (own and the old ones through a
    # consultation - PedidoExameMedico.patient_filter), newest first: the
    # patient list's and header's "Enter results" pick one. A read of the
    # requests: list_pedidoexamemedico; the patient is the scoped get_object().
    @resaas_action(methods=["get"], detail=True, label="Exam requests", icon="biotech",
                   permission="list_pedidoexamemedico", visible=False)
    def exam_requests(self, request, *args, **kwargs):
        from health.models.pedidoexamemedico import PedidoExameMedico
        from health.serializers.pedidoexamemedico import PedidoExameMedicoSerializer

        patient = self.get_object()
        queryset = (
            PedidoExameMedico.objects
            .filter(PedidoExameMedico.patient_filter(patient), entity_id=patient.entity_id)
            .order_by("-created_at")[:50]
        )
        data = PedidoExameMedicoSerializer(queryset, many=True, context={"request": request}).data
        return Response(data)

    @resaas_action(methods=["get"], detail=True, label="Lab history", icon="history",
                   permission="lab_evolution_paciente", visible=False)
    def lab_history(self, request, *args, **kwargs):
        """?exam=<id>&parameter=<code>&from=&to=&page=&page_size= - the
        patient's validated exam results with their snapshot values, newest
        first, filtered and paginated in the database (lab phase 11)."""
        patient = self.get_object()
        params = request.query_params
        try:
            date_from, date_to = _query_dates(params)
            page, page_size = int(params.get("page") or 1), int(params.get("page_size") or 20)
        except ValueError:
            return fail(request, "Invalid filter.", status=400)

        exam_id = params.get("exam") or None
        if exam_id:
            try:
                uuid.UUID(str(exam_id))
            except ValueError:
                return fail(request, "Invalid filter.", status=400)

        return Response(lab_result_service.history(
            patient, request.entity_id, exam_id=exam_id, parameter_code=params.get("parameter") or None,
            date_from=date_from, date_to=date_to, page=page, page_size=page_size,
        ))

    @resaas_action(methods=["get"], detail=True, label="Lab evolution", icon="show_chart",
                   visible=False)
    def lab_evolution(self, request, *args, **kwargs):
        """?parameter=<code>&from=YYYY-MM-DD&to=YYYY-MM-DD - time series of
        one parameter (validated results, latest revision of each exam),
        plus current vs previous."""
        code = request.query_params.get("parameter")
        if not code:
            return fail(request, "parameter is required.", status=400)

        try:
            date_from, date_to = _query_dates(request.query_params)
        except ValueError:
            return fail(request, "Invalid date.", status=400)

        values = self._lab_values(request)
        data = lab_result_service.evolution(values, code, date_from=date_from, date_to=date_to)
        data["comparison"] = lab_result_service.comparison(values, code)
        return Response(data)

    @resaas_action(
        methods=["post"],
        detail=True,
        label="Grant Consent",
        icon="share",
        tooltip="Autoriza outra Entity a ver um scope dos dados clínicos deste Paciente",
        position="t",
        order=2,
    )
    def grant_consent(self, request, pk=None):
        """
        Fase 2 (ver docs/architecture/patient-longitudinal-health-pharmacy.md)
        - grant_consent/revoke_consent operam sobre um Paciente da
        Entity ACTUAL (scope normal, get_object() já garante isso) -
        é a Entity dona do registo que decide partilhá-lo, nunca o
        contrário. Único ponto de escrita: ConsentService.
        """
        paciente = self.get_object()

        target_entity_id = request.data.get("target_entity_id")

        if not target_entity_id:
            return fail(request, "target_entity_id is required.", status=400)

        target_entity = Entity.objects.filter(id=target_entity_id).first()

        if not target_entity:
            return fail(request, "target_entity not found.", status=404)

        source_entity = self.get_request_entity(request)

        try:
            consent = ConsentService.grant(
                person=paciente.person,
                source_entity=source_entity,
                target_entity=target_entity,
                scope=request.data.get("scope") or [],
                reason=request.data.get("reason"),
                expires_at=request.data.get("expires_at") or None,
                granted_by=request.user,
            )
        except DjangoValidationError as exc:
            raise _as_drf_validation_error(exc)

        return all(
            request,
            data=ConsentGrantSerializer(consent).data,
            status=201,
        )

    @resaas_action(
        methods=["post"],
        detail=True,
        label="Revoke Consent",
        icon="block",
        tooltip="Revoga um consentimento previamente concedido para este Paciente",
        position="t",
        order=3,
    )
    def revoke_consent(self, request, pk=None):
        paciente = self.get_object()

        consent_grant_id = request.data.get("consent_grant_id")

        if not consent_grant_id:
            return fail(request, "consent_grant_id is required.", status=400)

        consent = ConsentGrant.objects.filter(
            id=consent_grant_id, person=paciente.person
        ).first()

        if not consent:
            return fail(
                request,
                "ConsentGrant not found for this Paciente.",
                status=404,
            )

        requesting_entity = self.get_request_entity(request)

        try:
            ConsentService.revoke(
                consent,
                revoked_by=request.user,
                requesting_entity=requesting_entity,
            )
        except DjangoValidationError as exc:
            raise _as_drf_validation_error(exc)

        return all(request, data=ConsentGrantSerializer(consent).data)

    @resaas_action(
        methods=["post"],
        detail=False,
        label="Merge Patients",
        icon="merge_type",
        tooltip="Funde duas identidades de Paciente que afinal são a mesma pessoa",
        position="t",
        order=4,
    )
    def merge_patients(self, request):
        """
        Fase 5 (ver docs/architecture/patient-longitudinal-health-pharmacy.md)
        - última e mais arriscada por ser parcialmente irreversível.
        `survivor_paciente_id` tem de pertencer à Entity actual (é a
        Entity dona do registo sobrevivente que decide a fusão);
        `duplicate_paciente_id` pode pertencer a qualquer Entity
        (tipicamente encontrado via search_candidates). Único ponto
        de escrita: PatientMergeService.
        """
        survivor_paciente_id = request.data.get("survivor_paciente_id")
        duplicate_paciente_id = request.data.get("duplicate_paciente_id")

        if not survivor_paciente_id or not duplicate_paciente_id:
            return fail(
                request,
                "survivor_paciente_id and duplicate_paciente_id are required.",
                status=400,
            )

        survivor_paciente = Paciente.objects.filter(
            id=survivor_paciente_id,
            entity_id=request.entity_id,
        ).first()

        if not survivor_paciente:
            return fail(
                request,
                "survivor Paciente not found in your Entity.",
                status=404,
            )

        duplicate_paciente = Paciente.objects.filter(id=duplicate_paciente_id).first()

        if not duplicate_paciente:
            return fail(request, "duplicate Paciente not found.", status=404)

        try:
            merge_record = PatientMergeService.merge(
                survivor_person=survivor_paciente.person,
                duplicate_person=duplicate_paciente.person,
                performed_by=request.user,
                entity_id=request.entity_id,
                branch_id=request.branch_id,
                reason=request.data.get("reason"),
            )
        except DjangoValidationError as exc:
            raise _as_drf_validation_error(exc)

        return all(
            request,
            data=PatientMergeSerializer(merge_record).data,
            status=201,
        )

    # @resaas_action(
    #     methods=["post"],
    #     detail=True,
    #     label="Test Action",
    #     icon="event",
    #     tooltip="Test RESAAS action",
    #     position="r",
    #     order=10,
    #     visible=True,
    # )
    # def test_action(self, request, pk=None):
    #     return Response({"success": True})

    # @resaas_action(
    #     methods=["post"],
    #     detail=False,
    #     label="Action",
    #     icon="science",
    #     tooltip="Test action",
    #     position="t",
    #     order=10,
    #     visible=True,
    #     autorequest=True,
    # )
    # def pdf_post(self, request, pk=None):
    #     return Response({"Post": True})

    # @resaas_action(
    #     methods=["post"],
    #     detail=False,
    #     label="Mais",
    #     icon="event",
    #     tooltip="Test RESAAS action",
    #     position="t",
    #     order=10,
    #     visible=True,
    #     autorequest=True,
    # )
    # def pdf_up(self, request, pk=None):
    #     return Response({"Mais": True})

    # @resaas_action(
    #     methods=["get"],
    #     detail=True,
    #     label="Test Action",
    #     icon="science",
    #     tooltip="Test RESAAS action",
    #     position="l",
    #     order=10,
    # )
    # def pdf_get(self, request, pk=None):
    #     return Response({"success get": True})

    # @resaas_action(
    #     methods=["get"],
    #     detail=True,
    #     label="Menu",
    #     icon="science",
    #     tooltip="Test RESAAS action",
    #     position="M",
    #     order=10,
    # )
    # def pdf_getk(self, request, pk=None):
    #     return Response({"success get": True})