from django_resaas.serializers import BaseSerializer
from health.models.cirurgia import Cirurgia


class CirurgiaSerializer(BaseSerializer):

    class Meta:
        model = Cirurgia
        fields = "__all__"
