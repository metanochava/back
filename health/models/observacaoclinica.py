from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class ObservacaoClinica(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    paciente = models.ForeignKey(
        "health.Paciente",
        on_delete=models.CASCADE,
        related_name="observacoes_clinicas"
    )

    consulta = models.ForeignKey(
        "health.Consulta",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="observacoes_clinicas"
    )

    medico = models.ForeignKey(
        "health.Medico",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="observacoes_clinicas"
    )

    titulo = models.CharField(max_length=200, null=True, blank=True)

    observacao = models.TextField()

    tipo = models.CharField(
        max_length=50,
        choices=[
            ("geral", "General"),
            ("evolucao", "Progress Note"),
            ("enfermagem", "Nursing"),
            ("medica", "Medical"),
            ("administrativa", "Administrative"),
        ],
        default="geral"
    )

    data = models.DateTimeField(auto_now_add=True)

    privado = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Observação Clínica"
        verbose_name_plural = "Observações Clínicas"
        ordering = ["-data"]

    class RESAAS:
        label_field = "titulo"
        search_fields = [
            "paciente__person__full_name",
            "paciente__nid",
            "medico__employee__person__full_name",
            "titulo",
            "observacao",
            "tipo"
        ]
        crud = True
        routes = {
            "list": "list_observacaoclinica",
            "view": "view_observacaoclinica",
            "add": "add_observacaoclinica",
            "change": "change_observacaoclinica"
        }

    def __str__(self):
        return self.titulo or f"Observação - {self.paciente.person.full_name}"
