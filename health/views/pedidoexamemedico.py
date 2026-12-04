from health.services import clinical_billing_service, reprint
import uuid

from django_resaas.saas.core.base.views import BaseAPIView
from health.services.document_edit_policy import DocumentEditWindowMixin, author_name
from health.services.document_signer import signer_role, with_category
from django_resaas.saas.core.utils.translate import Translate
from django_resaas.saas.core.base.views import registerView
from health.models.pedidoexamemedico import PedidoExameMedico
from health.serializers.pedidoexamemedico import PedidoExameMedicoSerializer
from health.models.resultadoexamemedico import ResultadoExameMedico
from health.serializers.resultadoexamemedico import ResultadoExameMedicoSerializer
from health.serializers.itempedidoexamemedico import ItemPedidoExameMedicoSerializer
from rest_framework.decorators import action
from django_resaas.organizations.models.entity import Entity
from django_resaas.saas.core.utils import make_barcode_b64, png_bytes_to_b64, PDF, all

from django.db.models import Prefetch
import barcode
import qrcode

from django.db import transaction
from django_resaas.saas.core.decorators.action import resaas_action
from health.services import exam_request_service
from health.services.pdf_properties import pdf_properties


@registerView('pedidoexamemedicos')
# edited only by its author, within 24 h (document_edit_policy)
class PedidoExameMedicoAPIView(DocumentEditWindowMixin, BaseAPIView):
    queryset = PedidoExameMedico.objects.all()   
    serializer_class = PedidoExameMedicoSerializer

    def get_queryset(self):
        """?patient=<id>: one patient's requests - its own and the old ones
        made through a consultation (PedidoExameMedico.patient_filter); used
        by the results page's history. Applied on the tenant-scoped queryset;
        an id that is not a patient of this scope just matches nothing."""
        queryset = super().get_queryset()
        patient_id = self.request.query_params.get("patient")
        if patient_id:
            try:
                uuid.UUID(str(patient_id))
            except ValueError:
                return queryset.none()
            queryset = queryset.filter(PedidoExameMedico.patient_filter(patient_id))
        return queryset

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """Doctor request or exam only - see
        saude/services/exam_request_service.py. The patient and the
        consultation are resolved inside the current Entity; the client
        never picks the tenant."""

        paciente, consulta, origin = exam_request_service.resolve_request_context(request, request.data)

        data = request.data.copy()
        data.pop("consulta", None)
        data.pop("paciente", None)
        data.pop("origin", None)

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)

        pedidoexame = serializer.save(
            paciente=paciente,
            consulta=consulta,
            origin=origin,
            entity_id=request.entity_id,
            branch_id=request.branch_id,
            created_by=request.user,
            updated_by=request.user,
        )

        return all(request,
            data= self.get_serializer(pedidoexame).data,
            status=201
        )

    @resaas_action(detail=True, methods=["post"], label="Check in", icon="login", autorequest=True)
    def check_in(self, request, *args, **kwargs):
        """Patient arrived for these exams (laboratory waiting starts).
        Idempotent: repeating it keeps the first time."""

        pedido = exam_request_service.check_in(self.get_object(), request=request)
        # the requested exams are charged (a draft sale) once, when they have
        # billing rules and sales is active
        clinical_billing_service.charge_exam_request(pedido, request.user)
        data = dict(self.get_serializer(pedido).data)
        data["charge"] = clinical_billing_service.charge_of(clinical_billing_service.SOURCE_EXAM_REQUEST, pedido.id)
        return all(request, data=data)

   
    @action(
        detail=True,
        methods=['GET'],
    )
    def pdf(self, request, *args, **kwargs):
        pedido = self.get_object()
        entity = Entity.objects.get(id=pedido.entity.id)

        logo_b64 = None
        try:
            if entity.logo and entity.logo.path:
                with open(entity.logo.path, "rb") as f:
                    logo_b64 = png_bytes_to_b64(f.read())

        except FileNotFoundError:
            logo_b64 = None

        # patient, exams, address, age and the translated texts: exam_request_service.pdf_context
        return PDF(
            "saude/pedidoexamemedico.html",
            request, print_date=reprint.print_date(request),
            entity=entity,
            logo_b64=logo_b64,
            verify_object=pedido,  # the QR code: the verification link (core/utils PDF())
            barcode_b64=make_barcode_b64(str(pedido.id)),
            signer_name=with_category(pedido, author_name(pedido)),
            signer_role=signer_role(request, pedido, fallback=Translate.tdc(request, "Requesting doctor")),
            **pdf_properties("Exam Request", pedido),
            **exam_request_service.pdf_context(request, pedido),
        )





    # The request's exams with their results (laboratory, results upload). A
    # read of the request: view_pedidoexamemedico - a plain @action had no
    # permission, so BaseAPIView refused it to everyone but Root.
    @resaas_action(detail=True, methods=["get"], label="Exam request items", icon="list",
                   permission="view_pedidoexamemedico", visible=False)
    def items(self, request, *args, **kwargs):

        pedido = self.get_object()

        queryset = (
            pedido.items
            .select_related(
                "pedido",
                "exame",
                "exame__classe_exame_medico",
                "exame__classe_exame_medico__tipo_exame_medico",
            )
            .prefetch_related(
                Prefetch(
                    "resultados",
                    queryset=ResultadoExameMedico.objects.select_related(
                        "emitido_por",
                        "validado_por",
                    ).order_by(
                        "-numero_revisao",
                        "-created_at",
                    ),
                ),
            )
            .order_by(
                "exame__classe_exame_medico__tipo_exame_medico__ordem",
                "exame__classe_exame_medico__ordem",
                "exame__nome",
            )
        )

        serializer = ItemPedidoExameMedicoSerializer(
            queryset,
            many=True,
            context={
                "request": request,
            },
        )

        return all(
            request,
            data=serializer.data,
            status=200,
        )    


        
           
    # list_resultadoexamemedico: a plain @action had no permission (BaseAPIView refused it to everyone but Root)
    @resaas_action(detail=True, methods=['GET'], label="Results of the request", permission="list_resultadoexamemedico", visible=False)
    def resultados(self, request, *args, **kwargs):
        pedido = self.get_object()   # tenant-scoped

        resultados = ResultadoExameMedico.objects.filter(
            item_pedido__pedido=pedido
        ).select_related(
            "item_pedido",
            "item_pedido__exame",
            "emitido_por",
            "validado_por"
        )

        return all(
            request,
            data=ResultadoExameMedicoSerializer(resultados, many=True).data,
            status=200
        )
