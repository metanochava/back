from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView

from health.models.imunizacao import Imunizacao
from health.serializers.imunizacao import ImunizacaoSerializer


@registerView("imunizacaos")
class ImunizacaoAPIView(BaseAPIView):

    queryset = Imunizacao.objects.all()
    serializer_class = ImunizacaoSerializer
