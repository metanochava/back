from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.procedimento import Procedimento


class ProcedimentoSerializer(BaseSerializer):

    class Meta:
        model = Procedimento
        fields = "__all__"