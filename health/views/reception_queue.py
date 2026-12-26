from rest_framework.response import Response

from django_resaas.queues.serializers import QueueTicketSerializer
from django_resaas.saas.core.decorators import resaas_action
from django_resaas.views import BaseAPIView, registerView

from health.models.reception_queue import ReceptionQueue
from health.serializers.reception_queue import ReceptionQueueSerializer
from health.services import reception_ticket_service


@registerView("receptionqueues")
class ReceptionQueueAPIView(BaseAPIView):
    """Which queue gives the tickets of each tab of the Reception Queue."""

    queryset = ReceptionQueue.objects.select_related("queue")
    serializer_class = ReceptionQueueSerializer

    @resaas_action(detail=False, methods=["post"], label="Issue ticket", icon="confirmation_number", visible=False,
                   url_path=r"tickets/(?P<stage>[a-z]+)/(?P<source>[0-9a-fA-F-]{36})")
    def issue_ticket(self, request, stage=None, source=None):
        """The ticket of one row of a tab. Repeating it answers the same ticket."""
        ticket = reception_ticket_service.issue(request, stage, source)
        return Response(QueueTicketSerializer(ticket, context=self.get_serializer_context()).data)
