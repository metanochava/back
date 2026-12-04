
from health.services import reprint
from django_resaas.saas.core.base.views import BaseAPIView
from health.services.document_edit_policy import DocumentEditWindowMixin, author_name
from health.services.document_signer import signer_role, with_category
from django_resaas.saas.core.utils.translate import Translate
from django_resaas.saas.core.base.views import registerView
from health.services import consultation_service
from health.models.atestadomedico import AtestadoMedico
from health.serializers.atestadomedico import AtestadoMedicoSerializer
from rest_framework.decorators import action
from django_resaas.organizations.models.entity import Entity
from django_resaas.saas.core.utils import make_barcode_b64, png_bytes_to_b64, PDF, all

import barcode
import qrcode
from health.services.pdf_properties import pdf_properties
from health.services.medical_certificate_service import certificate_context
from health.views.patient_filter import PatientFilterMixin




@registerView('atestadomedicos')
# edited only by its author, within 24 h (document_edit_policy)
class AtestadoMedicoAPIView(PatientFilterMixin, DocumentEditWindowMixin, BaseAPIView):
    queryset = AtestadoMedico.objects.all()   
    serializer_class = AtestadoMedicoSerializer

    def create(self, request, *args, **kwargs):

        # the document belongs to a consultation of TODAY of this patient
        # (consultation_service.resolve_for_document): started from today's
        # appointment when there is no consultation yet, never a patient of
        # another Entity
        _patient, _professional, consulta = consultation_service.resolve_for_document(
            request, request.data.get("paciente"), request.data.get("consulta"), create_missing=True
        )

        data = request.data.copy()
        data['consulta'] = consulta.id
        serializer = self.get_serializer(
            data=data
        )

        serializer.is_valid(
            raise_exception=True
        )

        receita = serializer.save(
            consulta=consulta,
            entity=consulta.entity,
            branch=consulta.branch,
            created_by=request.user,
            updated_by=request.user
        )

        return all(request, 
            data= self.get_serializer(receita).data,
            status=201
        )
    

    @action(
        detail=True,
        methods=['GET'],
    )
    def pdf(self, request, *args, **kwargs):
        entity = Entity.objects.get(id=self.get_object().entity.id)
        atestado = self.get_object()

        logo_b64 = None
        try:
            if entity.logo and entity.logo.path:
                with open(entity.logo.path, "rb") as f:
                    logo_b64 = png_bytes_to_b64(f.read())

        except FileNotFoundError:
            logo_b64 = None

        barcode_b64 = make_barcode_b64(f"{atestado.id}")
        
        return PDF("saude/atestadomedico.html", request, print_date=reprint.print_date(request), 
            entity=entity,
            logo_b64=logo_b64,
            verify_object=atestado,  # the QR code: the verification link (core/utils PDF())
            barcode_b64=barcode_b64,
            atestado=atestado,
            signer_name=with_category(atestado, author_name(atestado)),
            signer_role=signer_role(request, atestado, fallback=Translate.tdc(request, "Doctor")),
            cert=certificate_context(atestado),
            **pdf_properties("Medical Certificate", atestado),
        )
