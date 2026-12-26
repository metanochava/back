from health.models.paciente import Paciente
from health.models.patient_identifier import PatientIdentifier
from health.models.consent_grant import ConsentGrant
from health.models.emergency_access import EmergencyAccess
from health.models.patient_merge import PatientMerge
from health.models.consulta import Consulta
from health.models.receitamedica import ReceitaMedica
from health.models.itemreceita import ItemReceita
from health.models.atestadomedico import AtestadoMedico
from health.models.relatoriomedico import RelatorioMedico
from health.models.clinicalsummary import ClinicalSummary
from health.models.guiatransferencia import GuiaTransferencia
from health.models.pedidoexamemedico import PedidoExameMedico
from health.models.dadovital import DadoVital
from health.models.examemedico import ExameMedico
from health.models.classeexamemedico import ClasseExameMedico
from health.models.favouriteexam import FavouriteExam
from health.models.examset import ExamSet
from health.models.tipoexamemedico import TipoExameMedico
from health.models.medicamento import Medicamento
from health.models.medicacaocorrente import MedicacaoCorrente
from health.models.doencacorrente import DoencaCorrente
from health.models.alergiacorrente import AlergiaCorrente
from health.models.exam_parameter import ExamParameter
from health.models.exam_reference_range import ExamReferenceRange
from health.models.result_parameter_value import ResultParameterValue
from health.models.appointment_request import AppointmentRequest
from health.models.reception_queue import ReceptionQueue, ReceptionTicket
from health.models.clinical_billing import ClinicalBillingRule, ExamMaterialRule, ClinicalCharge, MaterialConsumption
# Every model is registered when the app loads (apps.populate imports this
# package): a model imported only later (e.g. Medico, from a view) misses the
# reverse relations Django has already cached on the related model -
# Employee.medico was then unknown to queries ("Cannot resolve keyword
# 'medico'") depending on which request came first.
from health.models.agenda import Agenda
from health.models.alergiamedicamentosa import AlergiaMedicamentosa
from health.models.cirurgia import Cirurgia
from health.models.consultorio import Consultorio
from health.models.diagnostico import Diagnostico
from health.models.episodioclinico import EpisodioClinico
from health.models.horariomedico import HorarioMedico
from health.models.imunizacao import Imunizacao
from health.models.internamento import Internamento
from health.models.itempedidoexamemedico import ItemPedidoExameMedico
from health.models.medico import Medico
from health.models.observacaoclinica import ObservacaoClinica
from health.models.procedimento import Procedimento
from health.models.resultadoexamemedico import ResultadoExameMedico
from health.models.vacina import Vacina
