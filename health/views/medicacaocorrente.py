
from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView
from health.models.medicacaocorrente import MedicacaoCorrente
from health.serializers.medicacaocorrente import MedicacaoCorrenteSerializer


@registerView('medicacaocorrentes')
class MedicacaoMorrenteAPIView(BaseAPIView):
    queryset = MedicacaoCorrente.objects.all()   
    serializer_class = MedicacaoCorrenteSerializer
    
