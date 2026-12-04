from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.alergiacorrente import AlergiaCorrente
from rest_framework import serializers

class AlergiaCorrenteSerializer(BaseSerializer):
    
    class Meta:
        model = AlergiaCorrente
        fields = "__all__"
    