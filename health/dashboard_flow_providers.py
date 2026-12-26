"""Providers of the operational dashboards (saude/dashboard.py's DASHBOARDS:
Reception, Nursing, Doctor), built on the patient flow of an appointment
(saude/services/appointment_flow.py).

Every queryset goes through scoped_queryset() (current Entity + Branch from
the signed context, never from the client). "Mine" is always resolved from
request.user (Agenda.medico / Consulta.employee -> Person.user), never from
a parameter.

An Agenda is a consultation booking: every appointment in these queues is a
consultation. Vital signs count as recorded for an appointment when the
patient has a DadoVital taken after the check-in (or, without check-in, on
the appointment day).
"""
from datetime import timedelta

from django.db.models import Exists, OuterRef
from django.utils import timezone

from django_resaas.saas.core.dashboards.providers import (
    BaseDashboardProvider,
    register_provider,
)

from health.models.agenda import Agenda
from health.models.dadovital import DadoVital
from health.models.itempedidoexamemedico import ItemPedidoExameMedico
from health.models.resultadoexamemedico import ResultadoExameMedico
from health.models.result_parameter_value import ResultParameterValue
from health.services import appointment_flow

ESTADO_LABELS = dict(Agenda._meta.get_field("estado").choices)
BAND_LABELS = {"normal": "Normal", "attention": "Attention", "long_wait": "Long wait"}
OPEN_EXAM_STATES = ("pendente", "agendado", "colhido", "processamento")
RECENT_RESULTS_DAYS = 7


def _today():
    return timezone.localdate()


def _stat(value, suffix=""):
    if value is None:
        return {"value": None, "formatted_value": "-"}
    return {"value": value, "formatted_value": f"{value}{suffix}"}


def _with_vitals(qs):
    """Annotates has_vitals: a DadoVital recorded for this appointment
    (DadoVital.agenda), or - for records without that link - one of the
    patient taken after the check-in (or on the appointment day when there
    was no check-in)."""

    linked = DadoVital.objects.filter(agenda_id=OuterRef("pk"))
    after_check_in = DadoVital.objects.filter(
        paciente_id=OuterRef("paciente_id"),
        created_at__gte=OuterRef("checked_in_at"),
    )
    same_day = DadoVital.objects.filter(
        paciente_id=OuterRef("paciente_id"),
        data=OuterRef("data"),
    )

    return qs.annotate(
        _vitals_linked=Exists(linked),
        _vitals_after_check_in=Exists(after_check_in),
        _vitals_same_day=Exists(same_day),
    )


def _has_vitals(agenda):
    if getattr(agenda, "_vitals_linked", False):
        return True
    if agenda.checked_in_at:
        return agenda._vitals_after_check_in
    return agenda._vitals_same_day


def _average_waiting(agendas, now):
    values = [
        minutes
        for minutes in (appointment_flow.waiting_minutes(a, now) for a in agendas)
        if minutes is not None
    ]
    return round(sum(values) / len(values)) if values else None


class FlowProvider(BaseDashboardProvider):
    """Shared helpers - today's appointments of the current Entity/Branch."""

    def today_appointments(self):
        return self.scoped_queryset(Agenda.objects.filter(data=_today()))

    def my_today_appointments(self):
        return self.today_appointments().filter(medico__person__user=self.request.user)

    def paginate(self, qs):
        page = max(int(self.request.query_params.get("page") or 1), 1)
        page_size = min(max(int(self.request.query_params.get("page_size") or 10), 1), 100)
        total = qs.count()
        start = (page - 1) * page_size
        return list(qs[start:start + page_size]), {
            "count": total,
            "next": start + page_size < total,
            "previous": page > 1,
        }

    def queue_rows(self, agendas, now, *, vitals=True):
        rows = []

        for a in agendas:
            waiting = appointment_flow.waiting_minutes(a, now)
            row = {
                "id": str(a.id),
                "paciente_id": str(a.paciente_id),
                "patient": a.paciente.person.full_name,
                "scheduled": a.hora_inicio.strftime("%H:%M"),
                "check_in": timezone.localtime(a.checked_in_at).strftime("%H:%M") if a.checked_in_at else "-",
                "doctor": a.medico.person.full_name if a.medico_id else "-",
                "waiting": waiting if waiting is not None else "-",
                "waiting_band": BAND_LABELS.get(appointment_flow.waiting_band(waiting), "-"),
                "status": ESTADO_LABELS.get(a.estado, a.estado),
                # machine value (not a column): decides which row actions apply
                "estado": a.estado,
                # machine value (not a column): the consultation's documents action
                "consulta_id": str(a.consulta_id) if a.consulta_id else None,
            }
            if vitals:
                row["vital_signs"] = "Recorded" if _has_vitals(a) else "Pending"
            rows.append(row)

        return rows


QUEUE_COLUMNS = [
    {"name": "patient", "label": "Patient"},
    {"name": "scheduled", "label": "Scheduled"},
    {"name": "check_in", "label": "Check-in"},
    {"name": "doctor", "label": "Doctor"},
    {"name": "waiting", "label": "Waiting (min)"},
    {"name": "waiting_band", "label": "Waiting", "badge": {"Normal": "positive", "Attention": "warning", "Long wait": "negative"}},
    # badge: the dashboard table shows these values as coloured labels
    # (Quasar brand colours - they follow the Theme; any other value is grey)
    {"name": "vital_signs", "label": "Vital Signs", "badge": {"Recorded": "positive", "Pending": "warning"}},
    {"name": "status", "label": "Status", "badge": {
        "Scheduled": "info",
        "Confirmed": "primary",
        "Waiting": "warning",
        "In Progress": "accent",
        "Completed": "positive",
        "Cancelled": "negative",
        "No-show": "grey-7",
    }},
]


# ============================================================
# RECEPTION
# ============================================================

@register_provider("saude.reception.appointments_today")
class ReceptionAppointmentsTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.today_appointments().exclude(estado="cancelada").count())


@register_provider("saude.reception.checked_in_today")
class ReceptionCheckedInTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.today_appointments().filter(checked_in_at__isnull=False).count())


@register_provider("saude.flow.waiting_now")
class WaitingNowProvider(FlowProvider):

    def resolve(self):
        return _stat(self.today_appointments().filter(estado=appointment_flow.WAITING).count())


@register_provider("saude.flow.average_waiting_today")
class AverageWaitingTodayProvider(FlowProvider):
    """Average check-in -> service start of today's checked-in patients
    (still-waiting ones counted up to now)."""

    def resolve(self):
        agendas = self.today_appointments().filter(checked_in_at__isnull=False).only(
            "estado", "checked_in_at", "service_started_at"
        )
        return _stat(_average_waiting(agendas, timezone.now()), " min")


@register_provider("saude.reception.queue")
class ReceptionQueueProvider(FlowProvider):
    """Today's appointments (not cancelled), in scheduled order."""

    def appointments(self):
        return self.today_appointments().exclude(estado="cancelada").order_by("hora_inicio")

    def resolve(self):
        qs = _with_vitals(self.appointments().select_related("paciente__person", "medico__person"))
        agendas, pagination = self.paginate(qs)
        rows = self.queue_rows(agendas, timezone.now())

        # the billing of each row: its consultation's sale, one query for the page
        from health.models.clinical_billing import ClinicalCharge
        from health.services import clinical_billing_service

        sales = {
            str(source_id): str(sale_id)
            for source_id, sale_id in ClinicalCharge.objects.filter(
                source_type=clinical_billing_service.SOURCE_AGENDA,
                source_id__in=[a.id for a in agendas],
            ).values_list("source_id", "sale_id")
        }
        for row in rows:
            # machine values (not columns): the billing action opens the sale
            row["sale_id"] = sales.get(row["id"])
            row["billing"] = "charged" if row["sale_id"] else "not_charged"

        from health.services import reception_ticket_service

        return reception_ticket_service.with_tickets(
            self.request, "treatment", {"columns": QUEUE_COLUMNS, "rows": rows, "pagination": pagination},
            can_issue=lambda row: row["estado"] in reception_ticket_service.HERE,
        )


@register_provider("saude.reception.treatment_queue")
class ReceptionTreatmentQueueProvider(ReceptionQueueProvider):
    """The reception's treatment tab: who arrived today and has not left, by arrival."""

    def appointments(self):
        from health.services.reception_ticket_service import HERE

        return self.today_appointments().filter(estado__in=HERE).order_by("checked_in_at", "hora_inicio")


# ============================================================
# NURSING
# ============================================================

def _waiting_with_vitals(provider):
    return _with_vitals(provider.today_appointments().filter(estado=appointment_flow.WAITING))


@register_provider("saude.nursing.vitals_pending")
class NursingVitalsPendingProvider(FlowProvider):

    def resolve(self):
        pending = [a for a in _waiting_with_vitals(self).only("checked_in_at", "data", "paciente_id") if not _has_vitals(a)]
        return _stat(len(pending))


@register_provider("saude.nursing.ready_for_doctor")
class NursingReadyForDoctorProvider(FlowProvider):

    def resolve(self):
        ready = [a for a in _waiting_with_vitals(self).only("checked_in_at", "data", "paciente_id") if _has_vitals(a)]
        return _stat(len(ready))


@register_provider("saude.nursing.vitals_recorded_today")
class NursingVitalsRecordedTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.scoped_queryset(DadoVital.objects.filter(data=_today())).count())


@register_provider("saude.nursing.queue")
class NursingQueueProvider(FlowProvider):
    """Patients checked in and waiting - vital signs pending first, then by
    arrival."""

    def resolve(self):
        qs = _with_vitals(
            self.today_appointments()
            .filter(estado=appointment_flow.WAITING)
            .select_related("paciente__person", "medico__person")
        ).order_by("_vitals_after_check_in", "checked_in_at", "hora_inicio")
        agendas, pagination = self.paginate(qs)

        return {
            "columns": QUEUE_COLUMNS,
            "rows": self.queue_rows(agendas, timezone.now()),
            "pagination": pagination,
        }


# ============================================================
# DOCTOR (always the authenticated user's own work)
# ============================================================

@register_provider("saude.doctor.my_appointments_today")
class DoctorMyAppointmentsTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.my_today_appointments().exclude(estado="cancelada").count())


@register_provider("saude.doctor.waiting_for_me")
class DoctorWaitingForMeProvider(FlowProvider):

    def resolve(self):
        return _stat(self.my_today_appointments().filter(estado=appointment_flow.WAITING).count())


@register_provider("saude.doctor.completed_today")
class DoctorCompletedTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.my_today_appointments().filter(estado=appointment_flow.COMPLETED).count())


@register_provider("saude.doctor.pending_exams")
class DoctorPendingExamsProvider(FlowProvider):
    """Open exam items requested in the doctor's own consultations."""

    def resolve(self):
        qs = self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(
                pedido__consulta__employee__person__user=self.request.user,
                estado_exame__in=OPEN_EXAM_STATES,
            )
        )
        return _stat(qs.count())


@register_provider("saude.doctor.my_queue")
class DoctorMyQueueProvider(FlowProvider):
    """The doctor's appointments today that are not closed - waiting and in
    progress first."""

    def resolve(self):
        qs = _with_vitals(
            self.my_today_appointments()
            .exclude(estado__in=appointment_flow.CLOSED_WITHOUT_SERVICE | {appointment_flow.COMPLETED})
            .select_related("paciente__person", "medico__person")
        ).order_by("hora_inicio")
        agendas, pagination = self.paginate(qs)
        columns = [c for c in QUEUE_COLUMNS if c["name"] != "doctor"]

        return {
            "columns": columns,
            "rows": self.queue_rows(agendas, timezone.now()),
            "pagination": pagination,
        }


CALENDAR_DAYS_BEFORE = 30
CALENDAR_DAYS_AFTER = 90


class AppointmentCalendarProvider(FlowProvider):
    """Appointments as calendar events (30 days back, 90 ahead, cancelled
    excluded), inside the Entity/Branch of the signed context. Colours: the
    same as the queues' Status badge. Subclasses choose whose appointments."""

    with_doctor = False

    def appointments(self, qs):
        return qs

    def resolve(self):
        today = _today()
        date_from = today - timedelta(days=CALENDAR_DAYS_BEFORE)
        date_to = today + timedelta(days=CALENDAR_DAYS_AFTER)

        qs = self.appointments(
            self.scoped_queryset(Agenda.objects.filter(data__gte=date_from, data__lte=date_to))
        ).exclude(estado="cancelada").select_related("paciente__person", "medico__person").order_by("data", "hora_inicio")
        colours = next(c["badge"] for c in QUEUE_COLUMNS if c["name"] == "status")

        events = []
        for a in qs:
            end = a.hora_fim or a.hora_inicio
            label = ESTADO_LABELS.get(a.estado, a.estado)
            title = a.paciente.person.full_name
            if self.with_doctor and a.medico_id:
                title = f"{title} — {a.medico.person.full_name}"
            events.append({
                "id": str(a.id),
                "paciente_id": str(a.paciente_id),
                "title": title,
                "start": f"{a.data.isoformat()}T{a.hora_inicio.strftime('%H:%M:%S')}",
                "end": f"{a.data.isoformat()}T{end.strftime('%H:%M:%S')}",
                "status": label,
                "status_color": colours.get(label, "grey"),
            })

        return {"start": date_from.isoformat(), "end": date_to.isoformat(), "events": events}


@register_provider("saude.doctor.my_calendar")
class DoctorMyCalendarProvider(AppointmentCalendarProvider):
    """The doctor's own appointments. The doctor is the signed-in user
    (Agenda.medico -> Person.user), never an id from the client."""

    def appointments(self, qs):
        return qs.filter(medico__person__user=self.request.user)


@register_provider("saude.reception.calendar")
class ReceptionCalendarProvider(AppointmentCalendarProvider):
    """Every appointment of the unit (all doctors), with the doctor in the
    title - the reception's schedule."""

    with_doctor = True


@register_provider("saude.doctor.recent_results")
class DoctorRecentResultsProvider(FlowProvider):
    """RELEASED results of exams the doctor requested, last 7 days
    (released = made available to the requester; recorded or only
    validated results are never listed)."""

    def resolve(self):
        since = timezone.now() - timedelta(days=RECENT_RESULTS_DAYS)
        qs = self.scoped_queryset(
            ResultadoExameMedico.objects.filter(
                released=True,
                released_at__gte=since,
                item_pedido__pedido__consulta__employee__person__user=self.request.user,
            )
        ).select_related("paciente__person").order_by("-released_at")[:10]

        return {
            "items": [
                {
                    "id": str(r.id),
                    "paciente_id": str(r.paciente_id) if r.paciente_id else None,
                    "title": r.paciente.person.full_name if r.paciente_id else "-",
                    "description": r.nome or "",
                    "date": r.released_at.isoformat() if r.released_at else None,
                    "icon": "science",
                }
                for r in qs
            ]
        }


# ============================================================
# LABORATORY (doctor requests and exam-only requests alike)
# ============================================================

from django.db.models import F, Min, Prefetch, Q  # noqa: E402

from health.models.pedidoexamemedico import PedidoExameMedico  # noqa: E402
from health.services import exam_request_service  # noqa: E402

PENDING_COLLECTION = ("pendente", "agendado")
IN_PROCESS = ("colhido", "processamento")
ITEM_STATE_LABELS = dict(ItemPedidoExameMedico._meta.get_field("estado_exame").choices)
ORIGIN_LABELS = dict(PedidoExameMedico.ORIGIN_CHOICES)


def _results_to_validate(provider):
    """Results linked to an exam item (the explorer's organising folders
    are not; `tipo` can't tell them apart - the result screen saves
    results with the model default)."""
    return provider.scoped_queryset(
        ResultadoExameMedico.objects.filter(
            validado=False,
            na_lixeira=False,
            item_pedido__isnull=False,
        )
    )


@register_provider("saude.lab.requests_today")
class LabRequestsTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.scoped_queryset(PedidoExameMedico.objects.filter(data=_today())).count())


@register_provider("saude.lab.pending_collection")
class LabPendingCollectionProvider(FlowProvider):

    def resolve(self):
        return _stat(self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(estado_exame__in=PENDING_COLLECTION)
        ).count())


@register_provider("saude.lab.in_process")
class LabInProcessProvider(FlowProvider):

    def resolve(self):
        return _stat(self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(estado_exame__in=IN_PROCESS)
        ).count())


@register_provider("saude.lab.results_to_validate_count")
class LabResultsToValidateCountProvider(FlowProvider):

    def resolve(self):
        return _stat(_results_to_validate(self).count())


@register_provider("saude.lab.queue")
class LabQueueProvider(FlowProvider):
    """Requests with open exam items: checked-in patients first (by arrival),
    urgent first. Waiting = check-in -> first collection."""

    def narrow(self, requests):
        """The requests this queue shows, out of every open one."""
        return requests

    def resolve(self):
        open_states = PENDING_COLLECTION + IN_PROCESS
        qs = (
            self.scoped_queryset(
                PedidoExameMedico.objects.filter(items__estado_exame__in=open_states).distinct()
            )
            .select_related("paciente__person", "consulta__paciente__person")
            .prefetch_related(Prefetch(
                "items",
                queryset=ItemPedidoExameMedico.objects.select_related("exame").order_by("exame__nome"),
            ))
            .annotate(first_collection=Min("items__data_colheita"))
            .order_by(F("checked_in_at").asc(nulls_last=True), "-urgente", "data", "hora")
        )
        pedidos, pagination = self.paginate(self.narrow(qs))
        now = timezone.now()
        rows = []

        for pedido in pedidos:
            patient = pedido.patient
            items = list(pedido.items.all())
            waiting = exam_request_service.lab_waiting_minutes(pedido, pedido.first_collection, now)
            states = {}
            for item in items:
                label = ITEM_STATE_LABELS.get(item.estado_exame, item.estado_exame)
                states[label] = states.get(label, 0) + 1

            rows.append({
                "id": str(pedido.id),
                "paciente_id": str(patient.id) if patient else None,
                "patient": patient.person.full_name if patient else "-",
                "arrival": timezone.localtime(pedido.checked_in_at).strftime("%H:%M") if pedido.checked_in_at else "-",
                "waiting": waiting if waiting is not None else "-",
                "waiting_band": BAND_LABELS.get(appointment_flow.waiting_band(waiting), "-"),
                "exams": ", ".join(item.exame.nome for item in items),
                "origin": ORIGIN_LABELS.get(pedido.origin, pedido.origin),
                "urgent": "Yes" if pedido.urgente else "No",
                "status": ", ".join(f"{count} {label}" for label, count in states.items()),
                # machine value for the check-in row action's "when" (not a column)
                "checked_in": "yes" if pedido.checked_in_at else "no",
            })

        return {
            "columns": [
                {"name": "patient", "label": "Patient"},
                {"name": "arrival", "label": "Arrival"},
                {"name": "waiting", "label": "Waiting (min)"},
                {"name": "waiting_band", "label": "Waiting", "badge": {"Normal": "positive", "Attention": "warning", "Long wait": "negative"}},
                {"name": "exams", "label": "Exams"},
                {"name": "origin", "label": "Origin"},
                {"name": "urgent", "label": "Urgent"},
                {"name": "status", "label": "Status"},
            ],
            "rows": rows,
            "pagination": pagination,
        }


@register_provider("saude.reception.exam_queue")
class ReceptionExamQueueProvider(LabQueueProvider):
    """The reception's exams tab: the laboratory queue's requests of today
    (requested today, or whose patient arrived today)."""

    def narrow(self, requests):
        return requests.filter(Q(data=_today()) | Q(checked_in_at__date=_today()))

    def resolve(self):
        from health.services import reception_ticket_service

        return reception_ticket_service.with_tickets(self.request, "exams", super().resolve())


@register_provider("saude.reception.payment_queue")
class ReceptionPaymentQueueProvider(FlowProvider):
    """The reception's payment tab: today's clinical charges whose sale is
    neither paid nor voided, oldest first. `hidden` without sales active."""

    def resolve(self):
        from health.models.clinical_billing import ClinicalCharge
        from health.services import clinical_billing_service, reception_ticket_service

        columns = [
            {"name": "patient", "label": "Patient"},
            {"name": "charged_at", "label": "Time"},
            {"name": "service", "label": "Service"},
            {"name": "amount", "label": "Amount due", "align": "right"},
            {"name": "status", "label": "Status", "badge": {"Draft": "warning", "Confirmed": "primary"}},
        ]
        empty = {"columns": columns, "rows": [], "pagination": {"count": 0, "next": False, "previous": False}}
        entity_id = getattr(self.request, "entity_id", None)
        if not clinical_billing_service.billing_enabled(entity_id):
            return {**empty, "hidden": True}

        charges = self.scoped_queryset(ClinicalCharge.objects.filter(created_at__date=_today()))
        due = clinical_billing_service.sales_due(entity_id, charges.values_list("sale_id", flat=True))
        page, pagination = self.paginate(
            charges.filter(sale_id__in=due).select_related("paciente__person").order_by("created_at")
        )
        services = {
            clinical_billing_service.SOURCE_AGENDA: "Consultation",
            clinical_billing_service.SOURCE_EXAM_REQUEST: "Exams",
        }
        return reception_ticket_service.with_tickets(self.request, "payment", {
            "columns": columns,
            "rows": [
                {
                    "id": str(charge.id),
                    "paciente_id": str(charge.paciente_id),
                    "patient": charge.paciente.person.full_name,
                    "charged_at": timezone.localtime(charge.created_at).strftime("%H:%M"),
                    "service": services.get(charge.source_type, "-"),
                    "amount": due[charge.sale_id]["amount"],
                    "status": due[charge.sale_id]["status"],
                    # machine values (not columns): the action opens the sale
                    "sale_id": str(charge.sale_id),
                    "billing": "charged",
                }
                for charge in page
            ],
            "pagination": pagination,
        })


@register_provider("saude.lab.results_to_validate")
class LabResultsToValidateProvider(FlowProvider):

    def resolve(self):
        qs = _results_to_validate(self).select_related("paciente__person").order_by("created_at")[:10]

        return {
            "items": [
                {
                    "id": str(r.id),
                    "title": r.paciente.person.full_name if r.paciente_id else "-",
                    "description": r.nome or "",
                    "date": r.created_at.isoformat(),
                    "icon": "fact_check",
                }
                for r in qs
            ]
        }


# ============================================================
# LABORATORY - structured results, release, TAT, attention
# ============================================================

from health.services import lab_result_service  # noqa: E402

RESULT_STAGE = ("colhido", "processamento")


@register_provider("saude.lab.results_to_record")
class LabResultsToRecordProvider(FlowProvider):
    """Collected / processing exam items without any result yet."""

    def resolve(self):
        return _stat(self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(estado_exame__in=RESULT_STAGE, resultados__isnull=True)
        ).count())


def _to_release(provider):
    newer = ResultadoExameMedico.objects.filter(
        item_pedido_id=OuterRef("item_pedido_id"), numero_revisao__gt=OuterRef("numero_revisao"),
    )
    return provider.scoped_queryset(
        ResultadoExameMedico.objects.filter(
            validado=True, released=False, na_lixeira=False, item_pedido__isnull=False,
        ).annotate(_superseded=Exists(newer)).filter(_superseded=False)
    )


@register_provider("saude.lab.results_to_release")
class LabResultsToReleaseProvider(FlowProvider):

    def resolve(self):
        return _stat(_to_release(self).count())


@register_provider("saude.lab.average_tat_today")
class LabAverageTatTodayProvider(FlowProvider):
    """Average collection -> release of results released today."""

    def resolve(self):
        released = self.scoped_queryset(
            ResultadoExameMedico.objects.filter(released_at__date=_today(), item_pedido__data_colheita__isnull=False)
        ).values_list("item_pedido__data_colheita", "released_at")
        minutes = [m for m in (lab_result_service.turnaround_minutes(c, r) for c, r in released) if m is not None]
        if not minutes:
            return _stat(None)
        average = round(sum(minutes) / len(minutes))
        return {"value": average, "formatted_value": lab_result_service.format_duration(average)}


# ---- lab phase 15: waiting, completed, released, average waiting ----

@register_provider("saude.lab.patients_waiting")
class LabPatientsWaitingProvider(FlowProvider):
    """Requests whose patient arrived at the laboratory (check-in) and has
    nothing collected yet, with an exam still waiting for collection."""

    def resolve(self):
        return _stat(self.scoped_queryset(
            PedidoExameMedico.objects.filter(
                checked_in_at__isnull=False, items__estado_exame__in=PENDING_COLLECTION,
            ).annotate(first_collection=Min("items__data_colheita")).filter(first_collection__isnull=True)
        ).distinct().count())


@register_provider("saude.lab.completed_today")
class LabCompletedTodayProvider(FlowProvider):
    """Exam items completed today: their result was validated today and
    the item is completed (validation completes it - lab phase 10)."""

    def resolve(self):
        return _stat(self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(
                estado_exame="concluido", resultados__validado=True,
                resultados__data_validacao__date=_today(),
            )
        ).distinct().count())


@register_provider("saude.lab.released_today")
class LabReleasedTodayProvider(FlowProvider):

    def resolve(self):
        return _stat(self.scoped_queryset(
            ResultadoExameMedico.objects.filter(released_at__date=_today(), item_pedido__isnull=False)
        ).count())


@register_provider("saude.lab.average_waiting_today")
class LabAverageWaitingTodayProvider(FlowProvider):
    """Average LABORATORY waiting time (check-in -> first collection) of
    the patients who arrived today and were collected - never the doctor's
    waiting time (agenda check-in -> consultation)."""

    def resolve(self):
        rows = self.scoped_queryset(
            PedidoExameMedico.objects.filter(checked_in_at__date=_today())
        ).annotate(first_collection=Min("items__data_colheita")).filter(
            first_collection__isnull=False,
        ).values_list("checked_in_at", "first_collection")
        minutes = [max(0, int((collected - arrived).total_seconds() // 60)) for arrived, collected in rows]
        if not minutes:
            return _stat(None)
        average = round(sum(minutes) / len(minutes))
        return {"value": average, "formatted_value": lab_result_service.format_duration(average)}


@register_provider("saude.lab.recollection_required")
class LabRecollectionRequiredProvider(FlowProvider):

    def resolve(self):
        return _stat(self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(estado_exame="recolha_necessaria")
        ).count())


@register_provider("saude.lab.attention")
class LabAttentionProvider(FlowProvider):
    """Situations that need attention, from real data only: rejected
    samples waiting for recollection, and results flagged critical by a
    CONFIGURED critical range that are not released yet. No rule is
    invented: without configured critical limits there are no critical
    flags."""

    def resolve(self):
        items = []

        for item in self.scoped_queryset(
            ItemPedidoExameMedico.objects.filter(estado_exame="recolha_necessaria")
        ).select_related("exame", "pedido__paciente__person", "pedido__consulta__paciente__person")[:10]:
            patient = item.pedido.patient
            items.append({
                "id": str(item.id),
                "title": patient.person.full_name if patient else "-",
                "description": f"{item.exame.nome}: Recollection Required - {item.rejection_reason or ''}".strip(" -"),
                "date": item.rejected_at.isoformat() if item.rejected_at else None,
                "icon": "block",
                "status": "Recollection Required",
            })

        critical = self.scoped_queryset(
            ResultParameterValue.objects.filter(
                flag__in=(ResultParameterValue.CRITICAL_LOW, ResultParameterValue.CRITICAL_HIGH),
                result__released=False,
            )
        ).select_related("result__paciente__person")[:10]

        for value in critical:
            patient = value.result.paciente
            items.append({
                "id": str(value.result_id),
                "title": patient.person.full_name if patient else "-",
                "description": f"{value.parameter_name}: {value.display_value} {value.unit or ''}".strip(),
                "date": value.recorded_at.isoformat(),
                "icon": "priority_high",
                "status": dict(ResultParameterValue.FLAG_CHOICES).get(value.flag, value.flag),
            })

        return {"items": items}
