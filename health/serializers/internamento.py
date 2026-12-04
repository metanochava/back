from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.internamento import Internamento


class InternamentoSerializer(BaseSerializer):

    class Meta:
        model = Internamento
        fields = "__all__"
