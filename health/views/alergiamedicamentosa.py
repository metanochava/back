from django_resaas.views import BaseAPIView
from django_resaas.views import registerView

from health.models.alergiamedicamentosa import AlergiaMedicamentosa
from health.serializers.alergiamedicamentosa import AlergiaMedicamentosaSerializer


@registerView("alergiamedicamentosas")
class AlergiaMedicamentosaAPIView(BaseAPIView):

    queryset = AlergiaMedicamentosa.objects.all()
    serializer_class = AlergiaMedicamentosaSerializer

