"""Tickets (django_resaas.queues) of the four Reception Queue tabs."""
from django.utils import timezone

from catalog.models import Product
from django.test import TestCase
from django_resaas.queues import services as queues
from django_resaas.queues.models import Queue, QueueCounter, QueueService, QueueTicket
from django_resaas.useraccess.models.person import Person
from health.models.agenda import Agenda
from health.models.clinical_billing import ClinicalBillingRule, ClinicalCharge
from health.models.consulta import Consulta
from health.models.itempedidoexamemedico import ItemPedidoExameMedico
from health.models.pedidoexamemedico import PedidoExameMedico
from health.models.reception_queue import ReceptionQueue, ReceptionTicket
from health.models.receitamedica import ReceitaMedica
from health.services import clinical_billing_service as billing
from health.tests.test_clinical_billing import _product
from health.tests.test_operational_dashboards import (
    RECEPTION, _appointment, _audit, _client_with, _employee, _exame, _patient, _widget,
)
from pharmacy.models import FilaFarmacia
from testutils.tenant import bootstrap_tenant

TAB = RECEPTION + ["view_pedidoexamemedico", "view_itempedidoexamemedico", "view_sale", "check_in_agenda", "check_out_agenda"]
TICKETS = ["issue_ticket_receptionqueue", "view_queueticket", "call_queueticket"]
MODULES = ("health", "hr", "sales", "pharmacy", "queues")
WIDGETS = {"treatment": "reception_queue", "exams": "reception_exam_queue",
           "pharmacy": "reception_pharmacy_queue", "payment": "reception_payment_queue"}


class ReceptionTicketTests(TestCase):

    def setUp(self):
        self.tenant = bootstrap_tenant("tickets", modules=MODULES)
        self.doctor = _employee(self.tenant, Person.objects.create(name="Ana", surname="Doctor"))
        self.patient = _patient(self.tenant, "Maria")
        self.client = _client_with(self.tenant, TAB + TICKETS)
        for stage, prefix in (("treatment", "T"), ("exams", "E"), ("pharmacy", "F"), ("payment", "P")):
            self._link(self.tenant, stage, prefix)

    def _link(self, tenant, stage, prefix):
        service = QueueService.objects.create(name=stage, **_audit(tenant))
        queue = Queue.objects.create(name=stage, service=service, prefix=prefix, **_audit(tenant))
        return ReceptionQueue.objects.create(stage=stage, queue=queue, **_audit(tenant))

    def _issue(self, stage, source, client=None):
        return (client or self.client).post(f"/api/health/receptionqueues/tickets/{stage}/{source.pk}/", {}, format="json")

    def _row(self, stage, client=None):
        response = _widget(client or self.client, "health_reception", WIDGETS[stage])
        self.assertEqual(response.status_code, 200, response.content)
        row, = response.json()["data"]["rows"]
        return row

    def _exam_request(self):
        pedido = PedidoExameMedico.objects.create(paciente=self.patient, origin="direct", **_audit(self.tenant))
        ItemPedidoExameMedico.objects.create(pedido=pedido, exame=_exame(self.tenant), **_audit(self.tenant))
        return pedido

    def _charge(self):
        product = _product(self.tenant, "Consulta", "1500", Product.TYPE_SERVICE)
        ClinicalBillingRule.objects.create(kind="consultation", product_id=product.id, **_audit(self.tenant))
        billing.charge_consultation(
            _appointment(self.tenant, self.patient, self.doctor, "concluida"), self.tenant["user"])
        return ClinicalCharge.objects.get()

    def _prescription(self):
        consulta = Consulta.objects.create(paciente=self.patient, employee=self.doctor, **_audit(self.tenant))
        receita = ReceitaMedica.objects.create(consulta=consulta, **_audit(self.tenant))
        return FilaFarmacia.objects.get(receita=receita)

    def test_exams_pharmacy_and_payment_rows_get_the_ticket_of_their_queue(self):
        for stage, source, number in (("exams", self._exam_request(), "E001"),
                                      ("pharmacy", self._prescription(), "F001"),
                                      ("payment", self._charge(), "P001")):
            with self.subTest(stage):
                self.assertEqual(self._row(stage)["ticket_step"], "issue")
                response = self._issue(stage, source)
                self.assertLess(response.status_code, 300, response.content)
                row = self._row(stage)
                self.assertEqual((row["ticket"], row["ticket_status"], row["ticket_step"]), (number, "Waiting", "waiting"))
        # the same patient on the same day: one visit
        self.assertEqual(QueueTicket.objects.values("visit").distinct().count(), 1)

    def test_only_who_arrived_for_treatment_gets_a_ticket(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "marcada")
        self.assertEqual(self._row("treatment")["ticket_step"], "none")
        self.assertEqual(self._issue("treatment", agenda).status_code, 404)

        self.assertLess(self.client.post(f"/api/health/agendas/{agenda.pk}/check_in/").status_code, 300)
        self.assertEqual(self._row("treatment")["ticket_step"], "issue")
        self.assertLess(self._issue("treatment", agenda).status_code, 300)
        self.assertEqual(self._row("treatment")["ticket"], "T001")

    def test_asking_twice_gives_one_ticket_and_a_cancelled_one_can_be_replaced(self):
        pedido = self._exam_request()
        self._issue("exams", pedido)
        self._issue("exams", pedido)
        ticket = QueueTicket.objects.get()

        queues.cancel(ticket=ticket, user=self.tenant["user"], reason="mistake")
        self.assertEqual(self._row("exams")["ticket_step"], "issue")
        self._issue("exams", pedido)
        self.assertEqual(self._row("exams")["ticket"], "E002")
        self.assertEqual(ReceptionTicket.objects.count(), 2)

    def test_a_called_ticket_is_no_longer_offered_to_be_called(self):
        self._issue("exams", self._exam_request())
        counter = QueueCounter.objects.create(name="1", **_audit(self.tenant))
        response = self.client.post(f"/api/queues/tickets/{QueueTicket.objects.get().pk}/call/",
                                    {"counter": str(counter.pk)}, format="json")
        self.assertLess(response.status_code, 300, response.content)
        row = self._row("exams")
        self.assertEqual((row["ticket_status"], row["ticket_step"]), ("Called", "given"))

    def test_who_leaves_the_treatment_queue_is_no_longer_called(self):
        for step, status in (("undo_check_in", "marcada"), ("check_out", "concluida")):
            with self.subTest(step):
                agenda = _appointment(self.tenant, _patient(self.tenant, step), self.doctor, "em_espera")
                Agenda.objects.filter(pk=agenda.pk).update(checked_in_at=timezone.now())
                self.assertLess(self._issue("treatment", agenda).status_code, 300)
                response = self.client.post(f"/api/health/agendas/{agenda.pk}/{step}/")
                self.assertLess(response.status_code, 300, response.content)
                agenda.refresh_from_db()
                self.assertEqual(agenda.estado, status)
                ticket = ReceptionTicket.objects.get(source_id=agenda.pk).ticket
                self.assertEqual(ticket.status, "cancelled")

    def test_permissions_and_tenants_are_respected(self):
        pedido = self._exam_request()
        self.assertEqual(self._issue("exams", pedido, _client_with(self.tenant, TAB)).status_code, 403)
        # may give tickets, but may not see exam requests
        self.assertEqual(self._issue("exams", pedido, _client_with(self.tenant, RECEPTION + TICKETS)).status_code, 403)

        other = bootstrap_tenant("tickets-other", modules=MODULES)
        self._link(other, "exams", "E")
        self.assertEqual(self._issue("exams", pedido, _client_with(other, TAB + TICKETS)).status_code, 404)
        self.assertEqual(self._issue("unknown", pedido).status_code, 404)
        self.assertFalse(QueueTicket.objects.exists())

    def test_without_a_queue_the_tab_stays_as_it_was(self):
        pedido = self._exam_request()
        ReceptionQueue.objects.get(stage="exams").delete()
        row = self._row("exams")
        self.assertEqual(row["ticket_step"], "none")
        self.assertNotIn("ticket", row)
        self.assertEqual(self._issue("exams", pedido).status_code, 409)

    def test_the_setup_takes_one_queue_of_this_branch_per_tab(self):
        client = _client_with(self.tenant, ["add_receptionqueue", "list_receptionqueue", "view_receptionqueue"])
        other = bootstrap_tenant("tickets-third", modules=MODULES)
        foreign = self._link(other, "exams", "E").queue
        mine = Queue.objects.get(name="exams", branch=self.tenant["branch"])

        def add(stage, queue):
            return client.post("/api/health/receptionqueues/", {"stage": stage, "queue": str(queue.pk)}, format="json")

        self.assertEqual(add("exams", mine).status_code, 400)
        ReceptionQueue.objects.filter(stage="exams", branch=self.tenant["branch"]).first().delete()
        self.assertEqual(add("exams", foreign).status_code, 400)
        response = add("exams", mine)
        self.assertEqual(response.status_code, 201, response.content)
