"""Tickets of the Reception Queue tabs.

Health knows WHO is in each tab; django_resaas.queues numbers, orders and
calls. One ticket a day per row of a tab: asking again answers the same one,
unless it was cancelled. The tickets of one patient on one day share a visit.
"""
from dataclasses import dataclass
from typing import Callable

from django.apps import apps
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from django_resaas.organizations.models.entity_app import EntityApp
from django_resaas.queues import services as queue_services
from django_resaas.queues.enums import CancelReason, TicketStatus
from django_resaas.queues.models import QueueTicket
from django_resaas.saas.core.base.permissions import isPermited
from django_resaas.saas.core.exceptions import ConflictError, ResaasAPIException

from health.models.agenda import Agenda
from health.models.clinical_billing import ClinicalCharge
from health.models.pedidoexamemedico import PedidoExameMedico
from health.models.reception_queue import ReceptionQueue, ReceptionStage, ReceptionTicket
from health.services import appointment_flow, clinical_billing_service

HERE = (appointment_flow.WAITING, appointment_flow.IN_PROGRESS)

TICKET_COLUMNS = [
    {"name": "ticket", "label": "Ticket"},
    {"name": "ticket_status", "label": "Ticket status", "badge": {
        "Waiting": "warning", "Called": "info", "In service": "accent", "Paused": "grey-7", "No show": "negative",
        "Completed": "positive",
    }},
]


# ------------------------------------------------------------ the tabs

def _appointments(entity_id):
    # arrived and not finished: nobody absent is put in a calling order
    return Agenda.objects.filter(data=timezone.localdate(), estado__in=HERE)


def _exam_requests(entity_id):
    from health.dashboard_flow_providers import IN_PROCESS, PENDING_COLLECTION

    return PedidoExameMedico.objects.filter(items__estado_exame__in=PENDING_COLLECTION + IN_PROCESS).distinct()


def _pharmacy_entries(entity_id):
    if not apps.is_installed("pharmacy"):
        return None
    from pharmacy.dashboard_providers import ReceptionPharmacyQueueProvider

    return apps.get_model("pharmacy", "FilaFarmacia").objects.filter(estado__in=ReceptionPharmacyQueueProvider.OPEN)


def _charges(entity_id):
    charges = ClinicalCharge.objects.filter(entity_id=entity_id, created_at__date=timezone.localdate())
    due = clinical_billing_service.sales_due(entity_id, charges.values_list("sale_id", flat=True))
    return charges.filter(sale_id__in=due)


@dataclass(frozen=True)
class Tab:
    rows: Callable  # the rows that may get a ticket
    patient: Callable
    permissions: tuple  # the ones of the tab itself (health/dashboard.py)


TABS = {
    ReceptionStage.TREATMENT: Tab(_appointments, lambda row: row.paciente, ("view_agenda",)),
    ReceptionStage.EXAMS: Tab(_exam_requests, lambda row: row.patient,
                              ("view_pedidoexamemedico", "view_itempedidoexamemedico")),
    ReceptionStage.PHARMACY: Tab(_pharmacy_entries, lambda row: row.receita.consulta.paciente, ("view_agenda",)),
    ReceptionStage.PAYMENT: Tab(_charges, lambda row: row.paciente, ("view_agenda", "view_sale")),
}


def _not_found():
    return ResaasAPIException("Not found.", code="not_found", status_code=404)


def _links(entity_id, branch_id, stage):
    """The tab's queue, when it is set and the module is active."""
    active = EntityApp.objects.filter(
        entity_id=entity_id, app__name__in=["django_resaas.queues", "queues"], state="Active").exists()
    links = ReceptionQueue.objects.filter(
        entity_id=entity_id, branch_id=branch_id, stage=stage, queue__deleted_at__isnull=True, queue__state="Active")
    return links if active else links.none()


def _todays(stage, branch_id):
    return ReceptionTicket.objects.filter(
        stage=stage, branch_id=branch_id, ticket__service_date=timezone.localdate(),
    ).select_related("ticket").order_by("created_at")


# ------------------------------------------------------------ issue

@transaction.atomic
def issue(request, stage, source_id):
    tab = TABS.get(stage)
    if tab is None:
        raise _not_found()
    if not all(isPermited(request=request, role=codename) for codename in tab.permissions):
        raise PermissionDenied()

    # the lock makes a double click wait, and then find the first one's ticket
    link = _links(request.entity_id, request.branch_id, stage).select_for_update(of=("self",)).first()
    if link is None:
        raise ConflictError("Choose the queue of this tab first.", code="reception_queue_not_set")

    rows = tab.rows(request.entity_id)
    row = None if rows is None else rows.filter(
        pk=source_id, entity_id=request.entity_id, branch_id=request.branch_id).first()
    if row is None:
        raise _not_found()

    given = _todays(stage, request.branch_id).filter(source_id=source_id).last()
    if given is not None and given.ticket.status != TicketStatus.CANCELLED:
        return given.ticket

    patient = tab.patient(row)
    person = patient.person if patient else None
    earlier = person and QueueTicket.objects.filter(
        branch_id=request.branch_id, person=person, service_date=timezone.localdate()).order_by("created_at").last()
    ticket = queue_services.issue(
        queue=link.queue, user=request.user, person=person, visit=earlier.visit if earlier else None)
    ReceptionTicket.objects.create(
        stage=stage, source_id=source_id, ticket=ticket, entity_id=request.entity_id, branch_id=request.branch_id,
        state="Active", created_by=request.user, updated_by=request.user)
    return ticket


def withdraw(stage, row, user, reason=CancelReason.OTHER):
    """The patient left the tab: a ticket nobody is serving is no longer called."""
    given = _todays(stage, row.branch_id).filter(
        source_id=row.pk, ticket__status__in=[TicketStatus.WAITING, TicketStatus.CALLED]).last()
    if given is not None:
        queue_services.cancel(ticket=given.ticket, user=user, reason=reason)


# ------------------------------------------------------------ show

def with_tickets(request, stage, data, can_issue=lambda row: True):
    """Adds the tickets to a tab's table. `ticket_step` (not a column) says
    which actions a row has: issue, waiting (show and call), given (show), none."""
    branch_id = getattr(request, "branch_id", None)
    if not _links(getattr(request, "entity_id", None), branch_id, stage).exists():
        return {**data, "rows": [{**row, "ticket_step": "none"} for row in data["rows"]]}

    given = {
        str(link.source_id): link.ticket
        for link in _todays(stage, branch_id).filter(source_id__in=[row["id"] for row in data["rows"]])
    }
    rows = []
    for row in data["rows"]:
        ticket = given.get(row["id"])
        if ticket is None or ticket.status == TicketStatus.CANCELLED:
            extra = {"ticket": "-", "ticket_status": "-", "ticket_step": "issue" if can_issue(row) else "none"}
        else:
            extra = {
                "ticket": ticket.number, "ticket_status": ticket.get_status_display(), "ticket_id": str(ticket.pk),
                "ticket_step": "waiting" if ticket.status == TicketStatus.WAITING else "given",
            }
        rows.append({**row, **extra})
    return {**data, "columns": [data["columns"][0], *TICKET_COLUMNS, *data["columns"][1:]], "rows": rows}
