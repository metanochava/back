from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.medicamento import Medicamento
from rest_framework import serializers

class MedicamentoSerializer(BaseSerializer):
    
    class Meta:
        model = Medicamento
        fields = "__all__"
    