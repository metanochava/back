from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class Procedimento(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    consulta = models.ForeignKey(
        "health.Consulta",
        on_delete=models.CASCADE,
        related_name="procedimentos"
    )

    nome = models.CharField(
        max_length=200
    )

    descricao = models.TextField(
        blank=True,
        null=True
    )

    data = models.DateTimeField(
        auto_now_add=True
    )

    realizado_por = models.ForeignKey(
        "health.Medico",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="procedimentos"
    )

    # the treatment's place in the reception/treatment queue; null = not in the queue
    estado = models.CharField(
        max_length=30,
        null=True,
        blank=True,
        choices=[
            ("pendente", "Pending"),
            ("em_curso", "In progress"),
            ("realizado", "Done"),
            ("cancelado", "Cancelled"),
        ],
    )

    class Meta:
        verbose_name="Procedimento"
        verbose_name_plural="Procedimentos"

    class RESAAS:

        label_field="nome"

        search_fields=[
            "nome",
            "consulta__paciente__person__full_name"
        ]

        crud=True

        routes={
            "list": "list_procedimento",
            "view":"view_procedimento",
            "add":"add_procedimento",
            "change":"change_procedimento"
        }

    def __str__(self):
        return self.nome
