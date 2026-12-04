from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView

from health.models.vacina import Vacina
from health.serializers.vacina import VacinaSerializer


@registerView("vacinas")
class VacinaAPIView(BaseAPIView):

    queryset = Vacina.objects.all()
    serializer_class = VacinaSerializer
