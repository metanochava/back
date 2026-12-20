from django_resaas.serializers import BaseSerializer
from health.models.emergency_access import EmergencyAccess


class EmergencyAccessSerializer(BaseSerializer):

    class Meta:
        model = EmergencyAccess
        fields = "__all__"
