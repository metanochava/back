from django_resaas.views import BaseAPIView
from django_resaas.views import registerView

from health.models.consultorio import Consultorio
from health.serializers.consultorio import ConsultorioSerializer


@registerView("consultorios")
class ConsultorioAPIView(BaseAPIView):

    queryset = Consultorio.objects.all()
    serializer_class = ConsultorioSerializer
