from django_resaas.serializers import BaseSerializer
from health.models.patient_identifier import PatientIdentifier


class PatientIdentifierSerializer(BaseSerializer):

    class Meta:
        model = PatientIdentifier
        fields = "__all__"
