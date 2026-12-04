from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.consultorio import Consultorio


class ConsultorioSerializer(BaseSerializer):

    class Meta:
        model = Consultorio
        fields = "__all__"
