from django_resaas.serializers import BaseSerializer
from pharmacy.models.itemdispensa import ItemDispensa


class ItemDispensaSerializer(BaseSerializer):

    class Meta:
        model = ItemDispensa
        fields = "__all__"
