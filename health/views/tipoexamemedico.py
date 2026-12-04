
from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView
from health.models.tipoexamemedico import TipoExameMedico
from health.serializers.tipoexamemedico import TipoExameMedicoSerializer


@registerView('tipoexamemedicos')
class TipoExameMedicoAPIView(BaseAPIView):
    queryset = TipoExameMedico.objects.all()   
    serializer_class = TipoExameMedicoSerializer
    
