from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class AlergiaMedicamentosa(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    paciente = models.ForeignKey(
        "health.Paciente",
        on_delete=models.CASCADE,
        related_name="alergias_medicamentosas"
    )

    medicamento = models.ForeignKey(
        "health.Medicamento",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="alergias_reportadas"
    )

    nome_medicamento = models.CharField(max_length=200, null=True, blank=True)

    reacao = models.TextField(null=True, blank=True)

    gravidade = models.CharField(
        max_length=30,
        choices=[
            ("leve", "Mild"),
            ("moderada", "Moderate"),
            ("grave", "Severe"),
            ("anafilaxia", "Anaphylaxis"),
        ],
        default="leve"
    )

    data_identificacao = models.DateField(null=True, blank=True)

    confirmado = models.BooleanField(default=False)

    observacao = models.TextField(null=True, blank=True)

    class Meta:
        verbose_name = "Alergia Medicamentosa"
        verbose_name_plural = "Alergias Medicamentosas"
        ordering = ["paciente__person__full_name", "gravidade"]

    class RESAAS:
        label_field = "paciente.person.full_name"
        search_fields = [
            "paciente__person__full_name",
            "paciente__nid",
            "medicamento__descricao",
            "nome_medicamento",
            "reacao",
            "gravidade"
        ]
        crud = True
        routes = {
            "list": "list_alergiamedicamentosa",
            "view": "view_alergiamedicamentosa",
            "add": "add_alergiamedicamentosa",
            "change": "change_alergiamedicamentosa"
        }

    def __str__(self):
        medicamento = self.medicamento.descricao if self.medicamento else self.nome_medicamento
        return f"{self.paciente.person.full_name} - {medicamento}"
