from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.imunizacao import Imunizacao


class ImunizacaoSerializer(BaseSerializer):

    class Meta:
        model = Imunizacao
        fields = "__all__"
