from django_resaas.serializers import BaseSerializer
from inventory.models.inventorycountline import InventoryCountLine


class InventoryCountLineSerializer(BaseSerializer):

    class Meta:
        model = InventoryCountLine
        fields = "__all__"
