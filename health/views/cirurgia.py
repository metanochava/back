from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView

from health.models.cirurgia import Cirurgia
from health.serializers.cirurgia import CirurgiaSerializer


@registerView("cirurgias")
class CirurgiaAPIView(BaseAPIView):

    queryset = Cirurgia.objects.all()
    serializer_class = CirurgiaSerializer
