from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class GuiaTransferencia(BaseModel):

    # Active from creation (the right-menu history lists only Active ones)
    state = active_state_field()

    consulta = models.ForeignKey(
        'health.Consulta',
        on_delete=models.CASCADE,
        related_name='guias_transferencia'
    )

    destino = models.CharField(
        max_length=300,
        null=True,
        blank=True
    )

    motivo = models.CharField(
        max_length=300,
        null=True,
        blank=True
    )

    diagnostico = models.TextField(
        null=True,
        blank=True
    )

    observacao = models.TextField(
        null=True,
        blank=True
    )

    class Meta:
        verbose_name = "Guia de Transferência"
        verbose_name_plural = "Guias de Transferência"

    class RESAAS:

        label_field = "consulta.paciente.person.full_name"

        search_fields = [
            "consulta__paciente__person__full_name",
            "consulta__employee__person__full_name",
            "destino",
            "motivo",
            "diagnostico",
            "observacao"
        ]

        crud = True

        routes = {
            'list': "list_guiatransferencia",
            'view': "view_guiatransferencia",
            'add': "add_guiatransferencia",
            'change': "change_guiatransferencia"
        }

    def __str__(self):

        paciente = getattr(
            self.consulta.paciente.person,
            "full_name",
            "Paciente"
        )

        return (
            f"Guia de Transferência - "
            f"{paciente}"
        )