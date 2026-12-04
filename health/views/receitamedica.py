from health.services import reprint
from health.services.document_edit_policy import author_name
from health.services.document_signer import signer_role, with_category
from django_resaas.saas.core.utils.translate import Translate

from django_resaas.saas.core.base.views import BaseAPIView
from health.services.document_edit_policy import DocumentEditWindowMixin
from django_resaas.saas.core.base.views import registerView
from health.models.receitamedica import ReceitaMedica
from health.models.itemreceita import ItemReceita
from health.serializers.receitamedica import ReceitaMedicaSerializer
from rest_framework.decorators import action
from django_resaas.organizations.models.entity import Entity
from django_resaas.saas.core.utils import make_barcode_b64, png_bytes_to_b64, PDF, all

import barcode
import qrcode

from health.services import prescription_service
from health.services.pdf_properties import pdf_properties
from health.views.patient_filter import PatientFilterMixin



 

 
@registerView('receitamedicas')
# edited only by its author, within 24 h (document_edit_policy)
class ReceitaMedicaAPIView(PatientFilterMixin, DocumentEditWindowMixin, BaseAPIView):
    queryset = ReceitaMedica.objects.all()   
    serializer_class = ReceitaMedicaSerializer
    

    # POST receitamedicas/ {paciente, consulta?}: the prescription belongs to a
    # consultation of TODAY of this patient (prescription_service), started from
    # the patient's appointment today when there is none yet; never a patient
    # of another Entity.
    def create(self, request, *args, **kwargs):

        _patient, _professional, consulta = prescription_service.resolve_consultation(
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
        receita = self.get_object()

        logo_b64 = None
        try:
            if entity.logo and entity.logo.path:
                with open(entity.logo.path, "rb") as f:
                    logo_b64 = png_bytes_to_b64(f.read())

        except FileNotFoundError:
            logo_b64 = None

        # the codes identify THIS prescription (they used to carry the Entity id)
        barcode_b64 = make_barcode_b64(str(receita.id).split("-")[0].upper())

        return PDF(
            "saude/receitamedica.html", request, print_date=reprint.print_date(request),
            entity=entity, logo_b64=logo_b64, verify_object=receita, barcode_b64=barcode_b64,
            signer_name=with_category(receita, author_name(receita)),
            signer_role=signer_role(request, receita, fallback=Translate.tdc(request, "Doctor")),
            **prescription_service.pdf_context(request, receita),
            **pdf_properties("Prescription", receita),
        )
