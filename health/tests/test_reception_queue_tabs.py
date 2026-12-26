"""The Reception Queue card: the bookings, treatment, exams, pharmacy and
payment. Each tab is a widget of its own - own permissions, data of today and
of the current Entity/Branch only."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from catalog.models import Product
from django_resaas.useraccess.models.person import Person
from health.models.clinical_billing import ClinicalBillingRule
from health.models.consulta import Consulta
from health.models.itempedidoexamemedico import ItemPedidoExameMedico
from health.models.pedidoexamemedico import PedidoExameMedico
from health.models.receitamedica import ReceitaMedica
from health.services import clinical_billing_service as billing
from health.tests.test_clinical_billing import _product
from health.tests.test_operational_dashboards import (
    RECEPTION, _appointment, _audit, _client_with, _employee, _exame, _patient, _widget,
)
from pharmacy.models import FilaFarmacia
from sales.models import Sale
from testutils.tenant import bootstrap_tenant

ALL_TABS = RECEPTION + ["view_pedidoexamemedico", "view_itempedidoexamemedico", "view_sale", "check_in_pedidoexamemedico"]
TABS = ["reception_queue", "reception_treatment_queue", "reception_exam_queue", "reception_pharmacy_queue", "reception_payment_queue"]


class ReceptionQueueTabsTests(TestCase):

    def setUp(self):
        self.tenant = bootstrap_tenant("tabs", modules=("health", "hr", "sales", "pharmacy"))
        self.doctor = _employee(self.tenant, Person.objects.create(name="Ana", surname="Doctor"))
        self.patient = _patient(self.tenant, "Maria")
        self.client = _client_with(self.tenant, ALL_TABS)

    def _rows(self, widget, client=None):
        response = _widget(client or self.client, "health_reception", widget)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["data"]["rows"]

    def _tabs(self, client):
        widgets = client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
        return {w["name"]: w for w in widgets if w["name"] in TABS}

    def _exam_request(self, tenant=None, patient=None, days_ago=0):
        tenant = tenant or self.tenant
        pedido = PedidoExameMedico.objects.create(paciente=patient or self.patient, origin="direct", **_audit(tenant))
        ItemPedidoExameMedico.objects.create(pedido=pedido, exame=_exame(tenant, nome=f"Exam {pedido.id}"), **_audit(tenant))
        if days_ago:
            PedidoExameMedico.objects.filter(pk=pedido.pk).update(data=timezone.localdate() - timedelta(days=days_ago))
        return pedido

    def test_the_card_keeps_the_bookings_and_adds_the_four_queues(self):
        tabs = self._tabs(self.client)

        self.assertEqual([tabs[name]["tab_label"] for name in TABS],
                         ["Consultation Bookings", "Treatment", "Exams", "Pharmacy", "Payment"])
        self.assertEqual({tabs[name]["tab_of"] for name in TABS[1:]}, {"reception_queue"})
        _appointment(self.tenant, self.patient, self.doctor, "marcada")
        self.assertEqual([r["estado"] for r in self._rows("reception_queue")], ["marcada"])
        # treatment: only who arrived and has not left
        self.assertEqual(self._rows("reception_treatment_queue"), [])
        for state in ("em_espera", "concluida"):
            _appointment(self.tenant, _patient(self.tenant, state), self.doctor, state, "10:00:00" if state == "em_espera" else "11:00:00")
        self.assertEqual([r["estado"] for r in self._rows("reception_treatment_queue")], ["em_espera"])
        self.assertEqual(len(self._rows("reception_queue")), 3)

    def test_a_tab_without_its_permission_is_neither_listed_nor_served(self):
        client = _client_with(self.tenant, RECEPTION)

        self.assertEqual(set(self._tabs(client)), {"reception_queue", "reception_treatment_queue", "reception_pharmacy_queue"})
        for widget in ("reception_exam_queue", "reception_payment_queue"):
            self.assertEqual(_widget(client, "health_reception", widget).status_code, 403)

    def test_exams_are_todays_open_requests_and_can_be_checked_in(self):
        today = self._exam_request()
        self._exam_request(days_ago=1)

        self.assertEqual([r["id"] for r in self._rows("reception_exam_queue")], [str(today.id)])

        action = next(a for a in self._tabs(self.client)["reception_exam_queue"]["row_actions"]
                      if a["name"] == "lab_check_in")
        response = self.client.post("/api/" + action["request"]["endpoint"].replace("{id}", str(today.id)), {}, format="json")
        self.assertLess(response.status_code, 300, response.content)
        self.assertEqual(self._rows("reception_exam_queue")[0]["checked_in"], "yes")

    def test_payment_has_the_charges_of_today_until_they_are_paid(self):
        product = _product(self.tenant, "Consulta", "1500", Product.TYPE_SERVICE)
        ClinicalBillingRule.objects.create(kind="consultation", product_id=product.id, **_audit(self.tenant))
        sale = billing.charge_consultation(
            _appointment(self.tenant, self.patient, self.doctor, "concluida"), self.tenant["user"])

        row, = self._rows("reception_payment_queue")
        self.assertEqual((row["service"], row["amount"], row["sale_id"]), ("Consultation", "1,500.00 MZN", str(sale.id)))

        Sale.objects.filter(pk=sale.pk).update(estado=Sale.ESTADO_PAGA)
        self.assertEqual(self._rows("reception_payment_queue"), [])

    def test_pharmacy_has_what_is_still_to_dispense_and_never_the_prescription(self):
        consulta = Consulta.objects.create(paciente=self.patient, employee=self.doctor, dc="Segredo", **_audit(self.tenant))
        # a saved prescription joins the pharmacy's queue by itself (pharmacy/listeners.py)
        receita = ReceitaMedica.objects.create(consulta=consulta, **_audit(self.tenant))
        entry = FilaFarmacia.objects.get(receita=receita)

        row, = self._rows("reception_pharmacy_queue")
        self.assertEqual(set(row), {"id", "paciente_id", "patient", "arrival", "waiting", "status", "ticket_step"})

        FilaFarmacia.objects.filter(pk=entry.pk).update(estado=FilaFarmacia.ESTADO_DISPENSADA)
        self.assertEqual(self._rows("reception_pharmacy_queue"), [])

    def test_another_clinic_sees_nothing_and_inactive_services_are_hidden(self):
        self._exam_request()
        other = bootstrap_tenant("tabs-other", modules=("health", "hr"))
        client = _client_with(other, ALL_TABS)

        self.assertEqual(self._rows("reception_exam_queue", client), [])
        for widget in ("reception_pharmacy_queue", "reception_payment_queue"):
            self.assertTrue(_widget(client, "health_reception", widget).json()["data"]["hidden"])
