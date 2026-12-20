from django_resaas.serializers import BaseSerializer
from health.models.vacina import Vacina


class VacinaSerializer(BaseSerializer):

    class Meta:
        model = Vacina
        fields = "__all__"
