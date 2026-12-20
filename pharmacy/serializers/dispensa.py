from django_resaas.serializers import BaseSerializer
from pharmacy.models.dispensa import Dispensa


class DispensaSerializer(BaseSerializer):

    class Meta:
        model = Dispensa
        fields = "__all__"
