from django_resaas.saas.core.base.views import BaseAPIView, registerView
from health.models.exam_parameter import ExamParameter
from health.serializers.exam_parameter import ExamParameterSerializer


@registerView("examparameters")
class ExamParameterAPIView(BaseAPIView):
    """Parameters of an exam definition (configuration)."""

    queryset = ExamParameter.objects.select_related("exame")
    serializer_class = ExamParameterSerializer
