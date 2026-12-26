from datetime import datetime, timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response

from django_resaas.saas.core.decorators.action import resaas_action
from django_resaas.saas.core.base.permissions import isPermited
from django_resaas.saas.core.exceptions import ResaasAPIException
from django.utils import timezone

from django_resaas.views import BaseAPIView, registerView
from hr.models.employee import Employee

from health.models.agenda import Agenda
from health.services import appointment_flow, booking_service, clinical_billing_service, consultation_service
from django_resaas.queues.enums import CancelReason
from health.models.reception_queue import ReceptionStage
from health.services import reception_ticket_service
from health.services.exam_request_service import require_professional, resolve_patient
from health.serializers.agenda import AgendaSerializer

DEFAULT_DURATION = timedelta(minutes=30)


def _as_datetime(t):
    return datetime.combine(datetime.min, t)


def _effective_end(hora_inicio, hora_fim):
    """hora_fim é opcional no modelo - o próprio diálogo de marcação
    (AgendaConsultaDialog.vue's buildSlots()) já trata uma marcação
    sem hora_fim como ocupando 30 min a partir de hora_inicio para
    efeitos de "horário ocupado"; replicamos aqui a mesma convenção
    para o cálculo de sobreposição ficar consistente com o que o
    utilizador já vê no ecrã."""

    if hora_fim:
        return hora_fim
    return (_as_datetime(hora_inicio) + DEFAULT_DURATION).time()


def _assert_no_overlap(*, medico_id, data, hora_inicio, hora_fim, exclude_id=None):
    """
    Impede duas marcações sobrepostas para o mesmo médico no mesmo
    dia (CLAUDE.md secção 23: "appointment slot allocation" é
    explicitamente listado como caso crítico de concorrência).

    select_for_update() na própria Employee funciona como mutex por
    médico: mesmo quando ainda não existe nenhuma Agenda nesse dia
    (nada para bloquear ainda), duas tentativas concorrentes de
    marcar o MESMO médico serializam-se aqui - fecha a janela de
    corrida que o filtro de "horários ocupados" do frontend, sozinho,
    não fecha (é só uma leitura feita antes de gravar, não uma
    reserva).

    Só exclui marcações "cancelada" (mesmo critério já usado pelo
    frontend) - uma marcação "concluida"/"faltou" no passado continua
    a contar como ocupando esse horário nesse dia, para não introduzir
    uma regra de negócio diferente da que já é mostrada ao utilizador.
    """

    Employee.objects.select_for_update().get(id=medico_id)

    novo_fim = _effective_end(hora_inicio, hora_fim)

    existentes = (
        Agenda.objects
        .select_for_update()
        .filter(medico_id=medico_id, data=data)
        .exclude(estado="cancelada")
    )

    if exclude_id:
        existentes = existentes.exclude(id=exclude_id)

    for outra in existentes:
        outro_fim = _effective_end(outra.hora_inicio, outra.hora_fim)

        if hora_inicio < outro_fim and novo_fim > outra.hora_inicio:
            raise DjangoValidationError(
                "O médico já tem uma marcação entre "
                f"{outra.hora_inicio.strftime('%H:%M')} e "
                f"{outro_fim.strftime('%H:%M')} neste dia."
            )


@registerView("agendas")
class AgendaAPIView(BaseAPIView):

    queryset = Agenda.objects.all()
    serializer_class = AgendaSerializer

    # the booking dialog reads and books for a branch of this Entity, which
    # may be another one than the current (booking_service.resolve_branch:
    # same Entity only, other branch only with book_other_branch_agenda)
    cross_branch_actions = ["booking_options", "booking_slots", "book_other_branch"]

    # set by book_other_branch for the appointment it creates
    _target_branch = None

    @transaction.atomic
    def perform_create(self, serializer):
        validated = serializer.validated_data
        medico = validated.get("medico")

        # "Book now" (walk-in): today, now, checked in - the server decides
        # date, time and state, whatever the client sent.
        immediate = validated.pop("immediate", False)
        if immediate:
            now = timezone.localtime()
            validated["data"] = now.date()
            validated["hora_inicio"] = now.time().replace(second=0, microsecond=0)
            validated["hora_fim"] = None
            validated["estado"] = appointment_flow.WAITING

        # Created already checked in (book now, or a "waiting" state chosen by
        # hand): the check-in permission is required too, not only add_agenda.
        if validated.get("estado") == appointment_flow.WAITING and not isPermited(
            request=self.request, role="check_in_agenda"
        ):
            raise ResaasAPIException(
                "You are not allowed to check patients in.", code="permission_denied", status_code=403
            )

        # No doctor chosen yet (a "GERAL"-specialty booking, see Agenda.medico) -
        # nothing to check for overlap against. A walk-in joins the doctor's
        # queue: it does not reserve a time slot, so it is not checked either.
        if medico and not immediate:
            try:
                _assert_no_overlap(
                    medico_id=medico.id,
                    data=validated["data"],
                    hora_inicio=validated["hora_inicio"],
                    hora_fim=validated.get("hora_fim"),
                )
            except DjangoValidationError as exc:
                raise DRFValidationError(exc.messages)

        # outside the branch's opening hours the appointment is urgent (decided
        # here, never by the client alone): it is booked, not refused
        branch = self._target_branch or booking_service.resolve_branch(self.request, None)
        if validated.get("data") and validated.get("hora_inicio"):
            outside = booking_service.is_outside_opening_hours(
                branch.id, validated["data"], validated["hora_inicio"],
                _effective_end(validated["hora_inicio"], validated.get("hora_fim")),
            )
            validated["urgente"] = bool(validated.get("urgente")) or outside

        super().perform_create(serializer)

        # booked for another branch of the Entity (book_other_branch)
        if self._target_branch is not None and serializer.instance.branch_id != self._target_branch.id:
            serializer.instance.branch_id = self._target_branch.id
            serializer.instance.save(update_fields=["branch"])

        # a walk-in created directly as "em_espera" is checked in now
        self._stamp(serializer.instance, previous_estado=None)

    @transaction.atomic
    def perform_update(self, serializer):
        instance = serializer.instance
        validated = serializer.validated_data
        validated.pop("immediate", None)  # only meaningful when booking

        # Só revalida sobreposição se um campo de horário/médico está
        # mesmo a mudar - um PATCH que só altera "estado" (ex.:
        # cancelar) não deve poder ser bloqueado por dados antigos
        # que, por hipótese, já se sobrepusessem antes deste guard
        # existir.
        touches_schedule = any(
            field in validated
            for field in ("medico", "data", "hora_inicio", "hora_fim")
        )

        if touches_schedule:
            medico = validated.get("medico", instance.medico)
            data = validated.get("data", instance.data)
            hora_inicio = validated.get("hora_inicio", instance.hora_inicio)
            hora_fim = validated.get("hora_fim", instance.hora_fim)

            if medico:
                try:
                    _assert_no_overlap(
                        medico_id=medico.id,
                        data=data,
                        hora_inicio=hora_inicio,
                        hora_fim=hora_fim,
                        exclude_id=instance.id,
                    )
                except DjangoValidationError as exc:
                    raise DRFValidationError(exc.messages)

        previous_estado = instance.estado

        super().perform_update(serializer)

        self._stamp(serializer.instance, previous_estado=previous_estado)

    def _stamp(self, agenda, *, previous_estado):
        """Patient-flow timestamps (appointment_flow.stamp_transition) -
        server-side, whatever path changed the state."""

        fields = appointment_flow.stamp_transition(agenda, previous_estado)
        if fields:
            agenda.save(update_fields=fields)

    # ------------------------------------------------------------------
    # Reception (PROTECTED: check_in_agenda / check_out_agenda, checked by
    # BaseAPIView per action; get_object() keeps the appointment inside the
    # current Entity/Branch). The row is locked, so a double click moves it
    # once and the second one gets 409.
    # ------------------------------------------------------------------

    def _locked(self):
        agenda = self.get_object()
        return Agenda.objects.select_for_update().get(pk=agenda.pk)

    # ---------------- BOOKING FOR A BRANCH ----------------
    # The booking dialog: the branches one may book in, that branch's
    # doctors (with their specialties), and the free times of a doctor on a
    # day (booking_service). Reads for booking: add_agenda.

    @resaas_action(detail=False, methods=["get"], permission="add_agenda", visible=False)
    def booking_options(self, request):
        branch = booking_service.resolve_branch(request, request.query_params.get("branch"))
        return Response({
            "branches": booking_service.bookable_branches(request),
            "branch": str(branch.id),
            "doctors": booking_service.branch_doctors(request, branch),
        })

    @resaas_action(detail=False, methods=["get"], permission="add_agenda", visible=False)
    def booking_slots(self, request):
        branch = booking_service.resolve_branch(request, request.query_params.get("branch"))
        day = booking_service.parse_day(request.query_params.get("data"))
        return Response(booking_service.free_time(request, branch, request.query_params.get("medico"), day,
                                                  exclude_id=request.query_params.get("exclude")))

    @resaas_action(detail=False, methods=["post"], label="Book in another branch", icon="add_location_alt", visible=False)
    @transaction.atomic
    def book_other_branch(self, request):
        """An appointment for another branch of this Entity (body: the usual
        appointment + "branch"). Permission: book_other_branch_agenda."""
        self._target_branch = booking_service.resolve_branch(request, request.data.get("branch"))
        data = {key: value for key, value in request.data.items() if key != "branch"}
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(self.get_serializer(serializer.instance).data, status=201)

    @resaas_action(detail=True, methods=["post"], label="Check in", icon="login")
    @transaction.atomic
    def check_in(self, request, *args, **kwargs):
        agenda = appointment_flow.check_in(self._locked())
        return Response(self.get_serializer(agenda).data)

    # The doctor starts the attendance from the patient header: the patient's single
    # open appointment today moves to em_atendimento when it is waiting (checked in).
    # Anything else changes nothing and is not an error (the header just opens the
    # consultation). Same permission as the check-in.
    @resaas_action(detail=False, methods=["post"], label="Start service", icon="play_arrow",
                   permission="check_in_agenda", visible=False)
    @transaction.atomic
    def start_service(self, request, *args, **kwargs):
        patient = resolve_patient(request, request.data.get("paciente"))
        professional = require_professional(request)
        agenda = consultation_service.single_open_appointment_today(
            request, patient, professional, linked=True)
        if agenda is None or agenda.estado != appointment_flow.WAITING:
            return Response({"started": False})
        agenda = appointment_flow.start_service(agenda)
        return Response({"started": True, **self.get_serializer(agenda).data})

    @resaas_action(detail=True, methods=["post"], label="Check out", icon="logout")
    @transaction.atomic
    def check_out(self, request, *args, **kwargs):
        agenda = appointment_flow.check_out(self._locked())
        # the consultation is charged (a draft sale) when it has billing rules
        # and sales is active - once; never blocks the check-out
        clinical_billing_service.charge_consultation(agenda, request.user)
        reception_ticket_service.withdraw(ReceptionStage.TREATMENT, agenda, request.user)
        data = dict(self.get_serializer(agenda).data)
        data["charge"] = clinical_billing_service.charge_of(clinical_billing_service.SOURCE_AGENDA, agenda.id)
        return Response(data)

    # Undo a reception step done by mistake: the same permission as the step
    # (whoever may check in may undo a check-in), state checked by the service.
    @resaas_action(detail=True, methods=["post"], label="Undo check-in", icon="undo", permission="check_in_agenda")
    @transaction.atomic
    def undo_check_in(self, request, *args, **kwargs):
        agenda = appointment_flow.undo_check_in(self._locked())
        reception_ticket_service.withdraw(ReceptionStage.TREATMENT, agenda, request.user, CancelReason.MISTAKE)
        return Response(self.get_serializer(agenda).data)

    @resaas_action(detail=True, methods=["post"], label="Undo check-out", icon="undo", permission="check_out_agenda")
    @transaction.atomic
    def undo_check_out(self, request, *args, **kwargs):
        agenda = appointment_flow.undo_check_out(self._locked())
        return Response(self.get_serializer(agenda).data)

