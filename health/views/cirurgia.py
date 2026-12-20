from django_resaas.views import BaseAPIView
from django_resaas.views import registerView

from health.models.cirurgia import Cirurgia
from health.serializers.cirurgia import CirurgiaSerializer


@registerView("cirurgias")
class CirurgiaAPIView(BaseAPIView):

    queryset = Cirurgia.objects.all()
    serializer_class = CirurgiaSerializer
