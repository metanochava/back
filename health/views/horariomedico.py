from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView

from health.models.horariomedico import HorarioMedico
from health.serializers.horariomedico import HorarioMedicoSerializer


@registerView('horariomedicos')
class HorarioMedicoAPIView(BaseAPIView):
    queryset = HorarioMedico.objects.all()
    serializer_class = HorarioMedicoSerializer
