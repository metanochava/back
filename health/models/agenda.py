from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class Agenda(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    paciente = models.ForeignKey(
        "health.Paciente",
        on_delete=models.CASCADE,
        related_name="agendas"
    )

    # null/blank: a "GERAL" (code="GERAL") specialty booking has no doctor
    # chosen at scheduling time - the patient is seen by whichever doctor is
    # available at the health unit when they arrive. Every other specialty
    # still requires one (see AgendaAPIView.perform_create/update).
    medico = models.ForeignKey(
        "hr.Employee",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="agendas"
    )

    # the ONE specialty the consultation was booked for (step 1 of the
    # booking dialog): the signature line and the certificate of the
    # consultation take it, not the doctor's other specialties
    especialidade = models.ForeignKey(
        "hr.Specialty",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agendas"
    )

    consultorio = models.ForeignKey(
        "health.Consultorio",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agendas"
    )

    consulta = models.OneToOneField(
        "health.Consulta",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agenda"
    )

    data = models.DateField()

    hora_inicio = models.TimeField()

    hora_fim = models.TimeField(null=True, blank=True)

    motivo = models.TextField(null=True, blank=True)

    observacao = models.TextField(null=True, blank=True)

    estado = models.CharField(
        max_length=30,
        choices=[
            ("marcada", "Scheduled"),
            ("confirmada", "Confirmed"),
            ("em_espera", "Waiting"),
            ("em_atendimento", "In Progress"),
            ("concluida", "Completed"),
            ("cancelada", "Cancelled"),
            ("faltou", "No-show"),
        ],
        default="marcada"
    )

    # "agendada": booked by a person. "automatica": created by the system when a
    # clinical document was requested with no appointment today (closed at once).
    origem = models.CharField(
        max_length=20,
        choices=[("agendada", "Booked"), ("automatica", "Automatic")],
        default="agendada",
    )

    # Urgent consultation: billed with the urgent consultation rules
    # (ClinicalBillingRule KIND_CONSULTATION_URGENT), never the normal ones.
    urgente = models.BooleanField(default=False, verbose_name="Urgent")

    # Patient-flow timestamps, set by the SERVER on the state transition
    # (saude/services/appointment_flow.py) - never sent by the client.
    # They give waiting time (checked_in_at -> service_started_at) and
    # appointment delay (data+hora_inicio -> service_started_at), two
    # different metrics.
    checked_in_at = models.DateTimeField(null=True, blank=True, editable=False)
    service_started_at = models.DateTimeField(null=True, blank=True, editable=False)
    completed_at = models.DateTimeField(null=True, blank=True, editable=False)
    # the patient left (reception check-out): set once, the patient leaves the queue
    checked_out_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "Agenda"
        verbose_name_plural = "Agendas"
        ordering = ["data", "hora_inicio"]

    class RESAAS:
        label_field = "paciente.person.full_name"
        search_fields = [
            "paciente__person__full_name",
            "paciente__nid",
            # 'medico' aqui já é o hr.Employee (não health.Medico) — daí
            # ir direto a person; o segundo 'medico' é o related_name
            # inverso de Medico.employee (OneToOneField) até chegar à
            # especialidade.
            "medico__person__full_name",
            "medico__medico__especialidade__title",
            "consultorio__nome",
            "estado",
            "motivo"
        ]
        crud = True
        routes = {
            "list": "list_agenda",
            "view": "view_agenda",
            "add": "add_agenda",
            "change": "change_agenda"
        }

    def __str__(self):
        return f"{self.paciente.person.full_name} - {self.data} {self.hora_inicio}"
