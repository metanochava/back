from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.classeexamemedico import ClasseExameMedico
from rest_framework import serializers
from django_resaas.saas.serializers.user import UserSerializer
from django_resaas.useraccess.models.user import User

class ClasseExameMedicoSerializer(BaseSerializer):
    
    class Meta:
        model = ClasseExameMedico
        fields = "__all__"
    