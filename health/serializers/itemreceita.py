# saude/serializers/itemreceita.py
from django_resaas.serializers import BaseSerializer
from health.models.itemreceita import ItemReceita
class ItemReceitaSerializer(BaseSerializer):
    class Meta:
        model = ItemReceita
        fields = "__all__"