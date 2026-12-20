from django_resaas.views import BaseAPIView
from django_resaas.views import registerView

from health.models.internamento import Internamento
from health.serializers.internamento import InternamentoSerializer


@registerView("internamentos")
class InternamentoAPIView(BaseAPIView):

    queryset = Internamento.objects.all()
    serializer_class = InternamentoSerializer
