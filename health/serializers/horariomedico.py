from django_resaas.serializers import BaseSerializer
from health.models.horariomedico import HorarioMedico


class HorarioMedicoSerializer(BaseSerializer):

    class Meta:
        model = HorarioMedico
        fields = "__all__"
