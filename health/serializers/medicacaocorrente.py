from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.medicacaocorrente import MedicacaoCorrente
from rest_framework import serializers

class MedicacaoCorrenteSerializer(BaseSerializer):
    
    class Meta:
        model = MedicacaoCorrente
        fields = "__all__"
    