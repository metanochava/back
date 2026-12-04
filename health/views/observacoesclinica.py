from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView

from health.models.observacaoclinica import ObservacaoClinica
from health.serializers.observacaoclinica import ObservacaoClinicaSerializer


@registerView("observacoesclinicas")
class ObservacaoClinicaAPIView(BaseAPIView):

    queryset = ObservacaoClinica.objects.all()
    serializer_class = ObservacaoClinicaSerializer

