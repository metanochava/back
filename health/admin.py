
from django_resaas.saas.core.base.admin import BaseAdmin, all_fields
from django.contrib import admin

admin.site.site_title = 'Saude'
admin.site.index_title = 'Saude'

from health.models.paciente import Paciente
@admin.register(Paciente)
class PacienteAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.patient_identifier import PatientIdentifier
@admin.register(PatientIdentifier)
class PatientIdentifierAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id", "paciente", "identifier_type", "identifier")

from health.models.consent_grant import ConsentGrant
@admin.register(ConsentGrant)
class ConsentGrantAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id", "person", "source_entity", "target_entity", "status")

from health.models.emergency_access import EmergencyAccess
@admin.register(EmergencyAccess)
class EmergencyAccessAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id", "person", "accessed_by", "started_at", "ended_at")

from health.models.patient_merge import PatientMerge
@admin.register(PatientMerge)
class PatientMergeAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id", "survivor_person", "merged_person", "performed_at")

from health.models.consulta import Consulta
@admin.register(Consulta)
class ConsultaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.receitamedica import ReceitaMedica
@admin.register(ReceitaMedica)
class ReceitaMedicaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.itemreceita import ItemReceita
@admin.register(ItemReceita)
class ItemReceitaMedicaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",'receita')

from health.models.atestadomedico import AtestadoMedico
@admin.register(AtestadoMedico)
class AtestadoMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.relatoriomedico import RelatorioMedico
@admin.register(RelatorioMedico)
class RelatorioMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.clinicalsummary import ClinicalSummary
@admin.register(ClinicalSummary)
class ClinicalSummaryAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.medico import Medico
@admin.register(Medico)
class MedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.guiatransferencia import GuiaTransferencia
@admin.register(GuiaTransferencia)
class GuiaTransferenciaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.pedidoexamemedico import PedidoExameMedico
@admin.register(PedidoExameMedico)
class PedidoExameMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.dadovital import DadoVital
@admin.register(DadoVital)
class DadoVitalAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.examemedico import ExameMedico
@admin.register(ExameMedico)
class ExameMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.classeexamemedico import ClasseExameMedico
@admin.register(ClasseExameMedico)
class ClasseExameMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.tipoexamemedico import TipoExameMedico
@admin.register(TipoExameMedico)
class TipoExameMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.medicamento import Medicamento
@admin.register(Medicamento)
class MedicamentoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.horariomedico import HorarioMedico
@admin.register(HorarioMedico)
class HorarioMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

    

from health.models.medicacaocorrente import MedicacaoCorrente
@admin.register(MedicacaoCorrente)
class MedicacaoCorrenteAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.doencacorrente import DoencaCorrente
@admin.register(DoencaCorrente)
class DoencaCorrenteAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)

from health.models.alergiacorrente import AlergiaCorrente
@admin.register(AlergiaCorrente)
class AlergiaCorrenteAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)



from health.models.alergiamedicamentosa import AlergiaMedicamentosa
@admin.register(AlergiaMedicamentosa)
class AlergiaMedicamentosaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.consultorio import Consultorio
@admin.register(Consultorio)
class ConsultorioAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.agenda import Agenda
@admin.register(Agenda)
class AgendaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.diagnostico import Diagnostico
@admin.register(Diagnostico)
class DiagnosticoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.episodioclinico import EpisodioClinico
@admin.register(EpisodioClinico)
class EpisodioClinicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.internamento import Internamento
@admin.register(Internamento)
class InternamentoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)



from health.models.itempedidoexamemedico import ItemPedidoExameMedico
@admin.register(ItemPedidoExameMedico)
class ItemPedidoExameMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.resultadoexamemedico import ResultadoExameMedico
@admin.register(ResultadoExameMedico)
class ResultadoExameMedicoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.cirurgia import Cirurgia
@admin.register(Cirurgia)
class CirurgiaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.observacaoclinica import ObservacaoClinica
@admin.register(ObservacaoClinica)
class ObservacaoClinicaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.procedimento import Procedimento
@admin.register(Procedimento)
class ProcedimentoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.vacina import Vacina
@admin.register(Vacina)
class VacinaAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)


from health.models.imunizacao import Imunizacao
@admin.register(Imunizacao)
class ImunizacaoAdmin(BaseAdmin):
    def get_list_display(self, request): return all_fields(self.model)
    list_display = ("id",)