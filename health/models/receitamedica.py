from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class ReceitaMedica(BaseModel):

    # Active from creation (the right-menu history lists only Active ones)
    state = active_state_field()

    consulta = models.ForeignKey(
        'health.Consulta',
        on_delete=models.CASCADE,
        related_name='receitas_medicas'
    )

    data = models.DateField(
        null=True,
        blank=True
    )

    hora = models.TimeField(
        null=True,
        blank=True
    )

    # the prescription's place in the pharmacy queue; null = not in the queue
    estado = models.CharField(
        max_length=30,
        null=True,
        blank=True,
        choices=[
            ("pendente", "Pending"),
            ("dispensada", "Dispensed"),
            ("cancelada", "Cancelled"),
        ],
    )

    class Meta:
        verbose_name = "Receita Médica"
        verbose_name_plural = "Receitas Médicas"

    class RESAAS:

        label_field = "consulta.paciente.person.full_name"

        search_fields = [
            "consulta__paciente__person__full_name",
            "consulta__employee__person__full_name",
        ]

        crud = True

        routes = {
            "list": "list_receitamedica",
            "view": "view_receitamedica",
            "add": "add_receitamedica",
            "change": "change_receitamedica"
        }

    def __str__(self):

        paciente = getattr(
            self.consulta.paciente.person,
            "full_name",
            "Paciente"
        )

        return f"Receita Médica - {paciente}"