from django.db import models
from django_resaas.saas.core.base.models import BaseModel
from health.models.clinical_document_state import active_state_field


class Imunizacao(BaseModel):

    # a patient document: Active from creation (saude/models/clinical_document_state.py)
    state = active_state_field()

    paciente = models.ForeignKey(
        "health.Paciente",
        on_delete=models.CASCADE,
        related_name="imunizacoes"
    )

    vacina = models.ForeignKey(
        "health.Vacina",
        on_delete=models.CASCADE,
        related_name="imunizacoes"
    )

    consulta = models.ForeignKey(
        "health.Consulta",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="imunizacoes"
    )

    aplicado_por = models.ForeignKey(
        "hr.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="imunizacoes_aplicadas"
    )

    data_aplicacao = models.DateField()

    dose = models.CharField(max_length=50, null=True, blank=True)

    lote = models.CharField(max_length=100, null=True, blank=True)

    validade = models.DateField(null=True, blank=True)

    local_aplicacao = models.CharField(max_length=100, null=True, blank=True)

    proxima_dose = models.DateField(null=True, blank=True)

    reacao_adversa = models.TextField(null=True, blank=True)

    observacao = models.TextField(null=True, blank=True)

    class Meta:
        verbose_name = "Imunização"
        verbose_name_plural = "Imunizações"
        ordering = ["-data_aplicacao"]

    class RESAAS:
        label_field = "paciente.person.full_name"
        search_fields = [
            "paciente__person__full_name",
            "paciente__nid",
            "vacina__nome",
            "lote",
            "dose",
            "aplicado_por__person__full_name"
        ]
        crud = True
        routes = {
            "list": "list_imunizacao",
            "view": "view_imunizacao",
            "add": "add_imunizacao",
            "change": "change_imunizacao"
        }

    def __str__(self):
        return f"{self.paciente.person.full_name} - {self.vacina.nome}"
