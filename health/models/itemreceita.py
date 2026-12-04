import uuid
from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class ItemReceita(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    receita = models.ForeignKey(
        'health.ReceitaMedica',
        on_delete=models.CASCADE,
        related_name='itens'
    )

    medicamento = models.ForeignKey(
        'health.Medicamento',
        on_delete=models.CASCADE,
        related_name='itens_receita'
    )

    quantidade = models.CharField(
        max_length=200,
        null=True,
        blank=True
    )

    dosagem = models.CharField(
        max_length=200,
        null=True,
        blank=True
    )

    observacao = models.TextField(
        null=True,
        blank=True
    )

    class Meta:
        verbose_name = "Item da Receita"
        verbose_name_plural = "Itens da Receita"

        unique_together = (
            "receita",
            "medicamento"
        )

    class RESAAS:

        label_field = "medicamento.descricao"

        search_fields = [
            "medicamento__descricao",
            "receita__consulta__paciente__person__full_name",
            "quantidade",
            "dosagem"
        ]

        crud = True

        routes = {
            "list": "list_itemreceita",
            "view": "view_itemreceita",
            "add": "add_itemreceita",
            "change": "change_itemreceita"
        }

    def __str__(self):

        return (
            f"{self.medicamento.descricao}"
            f" - {self.receita.consulta.paciente.person.full_name}"
        )