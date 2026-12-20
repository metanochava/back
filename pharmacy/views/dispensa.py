from django_resaas.views import BaseAPIView, registerView
from pharmacy.models.dispensa import Dispensa
from pharmacy.serializers.dispensa import DispensaSerializer


@registerView("dispensas")
class DispensaAPIView(BaseAPIView):
    queryset = Dispensa.objects.all()
    serializer_class = DispensaSerializer
