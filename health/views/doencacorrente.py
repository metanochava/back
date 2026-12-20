
from django_resaas.views import BaseAPIView
from django_resaas.views import registerView
from health.models.doencacorrente import DoencaCorrente
from health.serializers.doencacorrente import DoencaCorrenteSerializer


@registerView('doencacorrentes')
class DoencaCorrenteAPIView(BaseAPIView):
    queryset = DoencaCorrente.objects.all()   
    serializer_class = DoencaCorrenteSerializer
    
