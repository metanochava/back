from django_resaas.views import BaseAPIView, registerView

from health.models.patient_identifier import PatientIdentifier
from health.serializers.patient_identifier import PatientIdentifierSerializer


@registerView("patient_identifiers")
class PatientIdentifierAPIView(BaseAPIView):
    queryset = PatientIdentifier.objects.all()
    serializer_class = PatientIdentifierSerializer
