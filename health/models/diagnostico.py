from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class Diagnostico(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    consulta = models.ForeignKey(
        "health.Consulta",
        on_delete=models.CASCADE,
        related_name="diagnosticos"
    )

    codigo = models.CharField(
        max_length=30,
        blank=True,
        null=True
    )

    descricao = models.TextField()

    tipo = models.CharField(
        max_length=30,
        choices=[
            ("principal","Primary"),
            ("secundario","Secondary"),
            ("diferencial","Differential")
        ],
        default="principal"
    )

    confirmado = models.BooleanField(
        default=True
    )

    observacao = models.TextField(
        blank=True,
        null=True
    )

    class Meta:
        verbose_name = "Diagnóstico"
        verbose_name_plural = "Diagnósticos"

    class RESAAS:

        label_field="descricao"

        search_fields=[
            "codigo",
            "descricao",
            "consulta__paciente__person__full_name"
        ]

        crud=True

        routes={
            "list": "list_diagnostico",
            "view":"view_diagnostico",
            "add":"add_diagnostico",
            "change":"change_diagnostico"
        }

    def __str__(self):
        return self.descricao