
from django_resaas.views import BaseAPIView
from django_resaas.views import registerView
from health.models.alergiacorrente import AlergiaCorrente
from health.serializers.alergiacorrente import AlergiaCorrenteSerializer


@registerView('alergiacorrentes')
class AlergiaCorrenteAPIView(BaseAPIView):
    queryset = AlergiaCorrente.objects.all()   
    serializer_class = AlergiaCorrenteSerializer
    
