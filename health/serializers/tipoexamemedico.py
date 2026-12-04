from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.tipoexamemedico import TipoExameMedico
from rest_framework import serializers

class TipoExameMedicoSerializer(BaseSerializer):
    
    class Meta:
        model = TipoExameMedico
        fields = "__all__"
    