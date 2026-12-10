from health.services import reprint
from rest_framework.decorators import action
from rest_framework.response import Response
from django.shortcuts import get_object_or_404

from django_resaas.saas.core.base.views import BaseAPIView, registerView
from health.services.document_edit_policy import DocumentEditWindowMixin
from django_resaas.organizations.models.entity import Entity
from django_resaas.saas.core.utils import (
    make_barcode_b64,
    png_bytes_to_b64,
    PDF
)

from health.models.consulta import Consulta
from health.models.agenda import Agenda
from health.serializers.consulta import ConsultaSerializer
from health.services.exam_request_service import require_professional, resolve_patient
from health.services import consultation_service, prescription_service
from django_resaas.saas.core.decorators.action import resaas_action
from health.services.pdf_properties import pdf_properties
from health.views.patient_filter import PatientFilterMixin


@registerView("consultas")
# edited only by its author, within 24 h (document_edit_policy)
class ConsultaAPIView(PatientFilterMixin, DocumentEditWindowMixin, BaseAPIView):
    patient_lookup = "paciente"

    queryset = Consulta.objects.all()
    serializer_class = ConsultaSerializer

    # POST consultas/ (add_consulta): the professional is the caller's
    # Employee in this Branch (never the client's value) and the patient must
    # be of this Entity.
    def perform_create(self, serializer):
        patient = serializer.validated_data.get("paciente")
        resolve_patient(self.request, patient.id if patient else None)
        serializer.validated_data["employee"] = require_professional(self.request)
        super().perform_create(serializer)
        # the consultation of today's appointment with this doctor
        prescription_service.link_to_todays_appointment(serializer.instance)
        self._complete_appointment(serializer.instance)

    # saving the consultation completes its appointment (concluida); billing stays
    # with the reception's check-out (agenda check_out), which charges it once
    def perform_update(self, serializer):
        super().perform_update(serializer)
        self._complete_appointment(serializer.instance)

    def _complete_appointment(self, consulta):
        consultation_service.check_out_linked_appointment(self.request, consulta, charge=False)

    # What the consultation form shows: the professional signing it and the
    # patient (tenant scoped). Read only; needs add_consulta.
    @resaas_action(detail=False, methods=["get"], label="Consultation form", icon="medical_services",
                   permission="add_consulta", visible=False)
    def intake(self, request, *args, **kwargs):
        return Response(consultation_service.intake_context(request, request.query_params.get("paciente")))





    # (the consultation's prescriptions / exam requests / referrals / reports
    # are listed through each resource with ?consulta= - ConsultationDocumentsList;
    # the unimplemented receitas/exames/transferencias/relatorios stubs were removed)

    # ==========================================
    # PDF
    # ==========================================

    @action(
        detail=True,
        methods=["GET"],
    )
    def pdf(self, request, *args, **kwargs):

        consulta = self.get_object()

        entity = Entity.objects.get(
            id=consulta.entity.id
        )

        logo_b64 = None

        try:
            if entity.logo and entity.logo.path:
                with open(entity.logo.path, "rb") as f:
                    logo_b64 = png_bytes_to_b64(
                        f.read()
                    )

        except FileNotFoundError:
            pass

        barcode_b64 = make_barcode_b64(str(consulta.id))

        return PDF(
            "saude/consultamedica.html",
            request, print_date=reprint.print_date(request),
            entity=entity,
            logo_b64=logo_b64,
            verify_object=consulta,  # the QR code: the verification link (core/utils PDF())
            barcode_b64=barcode_b64,
            consulta=consulta,
            # same content and order as the consultation form (ConsultaSEPage)
            **consultation_service.pdf_context(request, consulta),
            **pdf_properties("Consultation", consulta),
        )

    # ==========================================
    # HISTÓRICO DO PACIENTE
    # ==========================================

    # list_consulta: a plain @action had no permission (BaseAPIView refused it to everyone but Root)
    @resaas_action(detail=True, methods=['GET'], label="History", permission="list_consulta", visible=False)
    def historico(self, request, *args, **kwargs):

        consulta = self.get_object()

        # the tenant-scoped queryset, never Consulta.objects (another Entity /
        # Branch must not show up)
        rows = self.get_queryset().filter(
            paciente=consulta.paciente
        ).exclude(
            id=consulta.id
        )

        serializer = self.get_serializer(
            rows,
            many=True
        )

        return Response(serializer.data)

    # ==========================================
    # CONSULTAS POR PACIENTE
    # ==========================================

    # list_consulta: a plain @action had no permission (BaseAPIView refused it to everyone but Root)
    @resaas_action(detail=False, methods=['GET'], url_path='paciente/(?P<paciente_id>[^/.]+)', label="Patient consultations", permission="list_consulta", visible=False)
    def paciente(self, request, paciente_id=None):

        # tenant-scoped (get_queryset), never Consulta.objects
        rows = self.get_queryset().filter(
            paciente_id=paciente_id
        )

        serializer = self.get_serializer(
            rows,
            many=True
        )

        return Response(serializer.data)

    # ==========================================
    # CRIAR CONSULTA A PARTIR DE AGENDAMENTO
    # ==========================================

    # add_consulta: a plain @action had no permission (BaseAPIView refused it to everyone but Root)
    @resaas_action(detail=False, methods=['POST'], label="Start consultation", permission="add_consulta", visible=False)
    def iniciar(self, request):

        agenda_id = request.data.get("agenda")

        # only an appointment of the caller's own Entity and Branch (an id of
        # another tenant is a 404, never a consultation created there)
        agenda = get_object_or_404(
            Agenda,
            id=agenda_id,
            entity_id=request.entity_id,
            branch_id=request.branch_id,
        )

        consulta = Consulta.objects.create(
            paciente=agenda.paciente,
            employee=agenda.medico,
            entity=agenda.entity,
            branch=agenda.branch,
            created_by=request.user,
            updated_by=request.user,
        )

        agenda.consulta = consulta
        agenda.estado = "concluida"  # appointment_flow.COMPLETED (was 3: not a valid state)
        agenda.save()

        return Response(
            self.get_serializer(
                consulta
            ).data
        )