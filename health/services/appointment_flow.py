"""Patient flow of an appointment (Agenda): state-transition timestamps and
the waiting-time metrics built on them.

Two different metrics, never mixed:
- waiting time  = check-in -> service start (how long the PATIENT waited);
- delay         = scheduled time -> service start (how late the SERVICE was).

Example: scheduled 10:00, check-in 09:50, doctor starts 10:17
-> waiting 27 min, delay 17 min.

Timestamps are stamped by the server whenever `estado` moves into the state
(PATCH from the patient screen or any other path), once: a repeated
transition never overwrites the first time.
"""
from datetime import datetime

from django.conf import settings
from django.utils import timezone

WAITING = "em_espera"
IN_PROGRESS = "em_atendimento"
COMPLETED = "concluida"
# open appointments: saving the consultation completes them (consultation_service)
OPEN_STATES = ("marcada", "confirmada", WAITING, IN_PROGRESS)
CLOSED_WITHOUT_SERVICE = {"cancelada", "faltou"}

# state -> the timestamp field the transition into it sets
TRANSITION_TIMESTAMPS = {
    WAITING: "checked_in_at",
    IN_PROGRESS: "service_started_at",
    COMPLETED: "completed_at",
}

# Default UI bands, in minutes (Normal <= attention_after < Attention <=
# long_wait_after < Long wait). Configurable defaults, not clinical rules:
# override with settings.SAUDE_WAITING_THRESHOLDS.
DEFAULT_WAITING_THRESHOLDS = {"attention_after": 15, "long_wait_after": 30}


def waiting_thresholds():
    return {**DEFAULT_WAITING_THRESHOLDS, **getattr(settings, "SAUDE_WAITING_THRESHOLDS", {})}


def stamp_transition(agenda, previous_estado, now=None):
    """Sets the timestamp of the state `agenda.estado` just moved into.
    Returns the list of fields it set (to pass to save(update_fields=...))."""

    if agenda.estado == previous_estado:
        return []

    field = TRANSITION_TIMESTAMPS.get(agenda.estado)

    if not field or getattr(agenda, field):
        return []

    setattr(agenda, field, now or timezone.now())
    return [field]


# ------------------------------------------------------------------
# Reception: explicit check-in / check-out (AgendaAPIView.check_in /
# check_out). Unlike a free PATCH of `estado`, each one only moves from the
# states it makes sense from; anything else is 409 and nothing changes.
# ------------------------------------------------------------------
CHECK_IN_FROM = ("marcada", "confirmada")
# the doctor may not have pressed "start": a waiting patient can leave too.
# Completed too: the reception may check out a patient already completed (e.g.
# by saving the consultation); completed_at keeps its first value and the
# charge is made once, so this is idempotent.
CHECK_OUT_FROM = (WAITING, IN_PROGRESS, COMPLETED)


def _move(agenda, target, allowed_from, message, code, now=None):
    from django_resaas.saas.core.exceptions import ConflictError

    if agenda.estado not in allowed_from:
        raise ConflictError(message, code=code)

    previous = agenda.estado
    agenda.estado = target
    fields = ["estado", "updated_at"] + stamp_transition(agenda, previous, now=now)
    agenda.save(update_fields=fields)
    return agenda


def check_in(agenda, now=None):
    """The patient arrived: scheduled/confirmed -> waiting (checked_in_at).
    Only on the appointment day."""
    from django_resaas.saas.core.exceptions import ConflictError

    today = timezone.localdate(now) if now else timezone.localdate()
    if agenda.data != today:
        raise ConflictError("Check-in is only possible on the day of the appointment.",
                            code="not_appointment_day")
    return _move(agenda, WAITING, CHECK_IN_FROM,
                 "This appointment cannot be checked in in its current state.", "invalid_appointment_state", now)


def check_out(agenda, now=None):
    """The patient leaves: waiting / in progress / saved consultation -> completed
    (completed_at), and checked_out_at once. A second check-out is refused: the
    billing of the visit is charged by this step only."""
    from django_resaas.saas.core.exceptions import ConflictError

    if agenda.checked_out_at:
        raise ConflictError("This patient has already been checked out.", code="already_checked_out")
    agenda = _move(agenda, COMPLETED, CHECK_OUT_FROM,
                   "This appointment cannot be checked out in its current state.", "invalid_appointment_state", now)
    agenda.checked_out_at = now or timezone.now()
    agenda.save(update_fields=["checked_out_at", "updated_at"])
    return agenda


def start_service(agenda, now=None):
    """The doctor starts the attendance of a checked-in patient: waiting ->
    in progress (service_started_at). Already in progress: unchanged."""
    if agenda.estado == IN_PROGRESS:
        return agenda
    return _move(agenda, IN_PROGRESS, (WAITING,),
                 "This appointment cannot be started in its current state.", "invalid_appointment_state", now)


# ------------------------------------------------------------------
# Reception: undo a check-in / check-out done by mistake (the queue's
# "revert" buttons). Each one only goes back one step, only on the day of
# the appointment, and clears the timestamp of the step it undoes, so the
# waiting-time metrics stay true. Anything else is 409 and nothing changes.
# ------------------------------------------------------------------
SCHEDULED = "marcada"


def _undo(agenda, target, clear_field, now=None):
    from django_resaas.saas.core.exceptions import ConflictError

    today = timezone.localdate(now) if now else timezone.localdate()
    if agenda.data != today:
        raise ConflictError("Only today's appointments can be reverted.", code="not_appointment_day")

    agenda.estado = target
    setattr(agenda, clear_field, None)
    agenda.save(update_fields=["estado", clear_field, "updated_at"])
    return agenda


def undo_check_in(agenda, now=None):
    """Checked in by mistake: waiting -> scheduled (checked_in_at cleared).
    Not once the service started (the doctor has the patient)."""
    from django_resaas.saas.core.exceptions import ConflictError

    if agenda.estado != WAITING:
        raise ConflictError("Only a waiting patient's check-in can be reverted.", code="invalid_appointment_state")
    return _undo(agenda, SCHEDULED, "checked_in_at", now=now)


def undo_check_out(agenda, now=None):
    """Checked out by mistake: completed -> in progress when the service had
    started, else waiting (completed_at cleared)."""
    from django_resaas.saas.core.exceptions import ConflictError

    if agenda.estado != COMPLETED:
        raise ConflictError("Only a completed appointment's check-out can be reverted.", code="invalid_appointment_state")
    target = IN_PROGRESS if agenda.service_started_at else WAITING
    return _undo(agenda, target, "completed_at", now=now)


def scheduled_at(agenda):
    moment = datetime.combine(agenda.data, agenda.hora_inicio)
    return timezone.make_aware(moment) if timezone.is_naive(moment) else moment


def _minutes(start, end):
    return max(0, int((end - start).total_seconds() // 60))


def waiting_minutes(agenda, now=None):
    """Minutes between check-in and the start of the service - or until
    `now` while the patient is still waiting. None when there was no
    check-in, or the appointment closed without being served."""

    if not agenda.checked_in_at:
        return None

    if agenda.service_started_at:
        return _minutes(agenda.checked_in_at, agenda.service_started_at)

    if agenda.estado == WAITING:
        return _minutes(agenda.checked_in_at, now or timezone.now())

    return None


def delay_minutes(agenda):
    """Minutes the service started after the scheduled time (0 when it
    started on time or early). None until the service starts."""

    if not agenda.service_started_at:
        return None

    return _minutes(scheduled_at(agenda), agenda.service_started_at)


def waiting_band(minutes):
    """'normal' | 'attention' | 'long_wait' | None, for the UI badge."""

    if minutes is None:
        return None

    thresholds = waiting_thresholds()

    if minutes > thresholds["long_wait_after"]:
        return "long_wait"

    if minutes > thresholds["attention_after"]:
        return "attention"

    return "normal"
