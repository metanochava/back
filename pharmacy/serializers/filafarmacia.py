from django_resaas.serializers import BaseSerializer
from pharmacy.models.filafarmacia import FilaFarmacia


class FilaFarmaciaSerializer(BaseSerializer):

    class Meta:
        model = FilaFarmacia
        fields = "__all__"
