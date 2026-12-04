
from django_resaas.saas.core.base.views import BaseAPIView
from django_resaas.saas.core.base.views import registerView
from health.models.classeexamemedico import ClasseExameMedico
from health.serializers.classeexamemedico import ClasseExameMedicoSerializer


@registerView('classeexamemedicos')
class ClasseExameMedicoAPIView(BaseAPIView):
    queryset = ClasseExameMedico.objects.all()   
    serializer_class = ClasseExameMedicoSerializer
    
