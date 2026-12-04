from django_resaas.saas.core.base.views import BaseAPIView, registerView
from pharmacy.models.itemdispensa import ItemDispensa
from pharmacy.serializers.itemdispensa import ItemDispensaSerializer


@registerView("itemdispensas")
class ItemDispensaAPIView(BaseAPIView):
    queryset = ItemDispensa.objects.all()
    serializer_class = ItemDispensaSerializer
