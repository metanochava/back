from django_resaas.serializers import BaseSerializer
from health.models.doencacorrente import DoencaCorrente
from rest_framework import serializers

class DoencaCorrenteSerializer(BaseSerializer):
    
    class Meta:
        model = DoencaCorrente
        fields = "__all__"
    