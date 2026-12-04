
from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView
from health.models.alergiacorrente import AlergiaCorrente
from health.serializers.alergiacorrente import AlergiaCorrenteSerializer


@registerView('alergiacorrentes')
class AlergiaCorrenteAPIView(BaseAPIView):
    queryset = AlergiaCorrente.objects.all()   
    serializer_class = AlergiaCorrenteSerializer
    
