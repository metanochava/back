from django_resaas.serializers import BaseSerializer
from health.models.observacaoclinica import ObservacaoClinica


class ObservacaoClinicaSerializer(BaseSerializer):

    class Meta:
        model = ObservacaoClinica
        fields = "__all__"
