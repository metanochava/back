"""The reception's queues and their tickets (django_resaas.queues).

- ReceptionQueue: which queue gives the tickets of each tab of the Reception
  Queue (one per tab and branch).
- ReceptionTicket: the ticket given for one row of a tab. `source_id` is a
  loose id (appointment, exam request, pharmacy entry or charge), so health
  does not depend on pharmacy.
"""
from django.db.models import Q

from django_resaas.db import models


class ReceptionStage(models.TextChoices):
    TREATMENT = "treatment", "Treatment"
    EXAMS = "exams", "Exams"
    PHARMACY = "pharmacy", "Pharmacy"
    PAYMENT = "payment", "Payment"


class ReceptionQueue(models.BaseModel):
    stage = models.CharField(max_length=20, choices=ReceptionStage.choices, verbose_name="Reception tab")
    queue = models.ForeignKey("queues.Queue", on_delete=models.PROTECT, related_name="reception_links",
                              verbose_name="Queue")

    class Meta:
        verbose_name = "Reception queue"
        verbose_name_plural = "Reception queues"
        ordering = ["stage"]
        constraints = [
            models.UniqueConstraint(fields=["branch", "stage"], condition=Q(deleted_at__isnull=True),
                                    name="health_reception_queue_stage"),
        ]

    class RESAAS:
        label_field = "stage"
        search_fields = ["stage", "queue__name"]
        crud = True

    def __str__(self):
        return self.stage


class ReceptionTicket(models.BaseModel):
    stage = models.CharField(max_length=20, choices=ReceptionStage.choices, editable=False)
    source_id = models.UUIDField(editable=False)
    ticket = models.OneToOneField("queues.QueueTicket", on_delete=models.PROTECT, related_name="reception",
                                  editable=False)

    class Meta:
        verbose_name = "Reception ticket"
        verbose_name_plural = "Reception tickets"
        indexes = [models.Index(fields=["stage", "source_id"], name="health_reception_ticket_idx")]

    class RESAAS:
        label_field = "stage"
        crud = False

    def __str__(self):
        return self.stage
