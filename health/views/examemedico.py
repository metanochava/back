
from django_resaas.views import BaseAPIView
from django_resaas.views import registerView
from health.models.examemedico import ExameMedico
from health.serializers.examemedico import ExameMedicoSerializer
from rest_framework.decorators import action


@registerView('examemedicos')
class ExameMedicoAPIView(BaseAPIView):
    queryset = ExameMedico.objects.all()   
    serializer_class = ExameMedicoSerializer
    
