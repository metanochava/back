"""Reception: explicit check-in / check-out of an appointment.

POST agendas/{id}/check_in/  scheduled/confirmed -> waiting, only on the day
POST agendas/{id}/check_out/ waiting/in progress -> completed
The server checks the state (409), the permission (403) and the tenant (404),
and stamps the times; the reception queue offers each button only in the
state it applies to.
"""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from django_resaas.useraccess.models.person import Person
from health.models.agenda import Agenda
from health.models.consulta import Consulta
from health.tests.test_operational_dashboards import (
    RECEPTION, _appointment, _client_with, _employee, _patient,
)
from testutils.tenant import bootstrap_tenant

URL = "/api/health/agendas/"
FRONT_DESK = RECEPTION + ["check_in_agenda", "check_out_agenda"]


class ReceptionCheckInOutTests(TestCase):

    def setUp(self):
        self.tenant = bootstrap_tenant("reception", modules=("health", "hr"))
        self.doctor = _employee(self.tenant, Person.objects.create(name="Ana", surname="Doctor"))
        self.patient = _patient(self.tenant, "Maria")
        self.client = _client_with(self.tenant, FRONT_DESK)

    def _post(self, agenda, action, client=None):
        return (client or self.client).post(f"{URL}{agenda.id}/{action}/", {}, format="json")

    def test_check_in_moves_to_waiting_and_stamps_the_time(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "confirmada")

        response = self._post(agenda, "check_in")

        self.assertEqual(response.status_code, 202, response.content)
        agenda.refresh_from_db()
        self.assertEqual(agenda.estado, "em_espera")
        self.assertIsNotNone(agenda.checked_in_at)

    def test_check_in_twice_is_409_and_keeps_the_first_time(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "marcada")
        self._post(agenda, "check_in")
        agenda.refresh_from_db()
        first = agenda.checked_in_at

        response = self._post(agenda, "check_in")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "invalid_appointment_state")
        agenda.refresh_from_db()
        self.assertEqual(agenda.checked_in_at, first)

    def test_check_in_only_on_the_appointment_day(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "marcada")
        Agenda.objects.filter(pk=agenda.pk).update(data=timezone.localdate() + timedelta(days=1))

        response = self._post(agenda, "check_in")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "not_appointment_day")

    def test_check_out_completes_a_waiting_or_in_progress_visit(self):
        for estado in ("em_espera", "em_atendimento"):
            agenda = _appointment(self.tenant, self.patient, self.doctor, estado)

            response = self._post(agenda, "check_out")

            self.assertEqual(response.status_code, 202, response.content)
            agenda.refresh_from_db()
            self.assertEqual(agenda.estado, "concluida")
            self.assertIsNotNone(agenda.completed_at)

    def test_check_out_of_a_scheduled_or_cancelled_visit_is_409(self):
        for estado in ("marcada", "cancelada"):
            agenda = _appointment(self.tenant, self.patient, self.doctor, estado)

            self.assertEqual(self._post(agenda, "check_out").status_code, 409, estado)

    def test_a_saved_consultation_is_checked_out_once(self):
        # concluida -> completed on the first check-out; a second one is refused
        agenda = _appointment(self.tenant, self.patient, self.doctor, "concluida")

        self.assertIn(self._post(agenda, "check_out").status_code, (200, 202))
        self.assertEqual(self._post(agenda, "check_out").status_code, 409)

    def test_each_action_needs_its_permission(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "marcada")
        client = _client_with(self.tenant, RECEPTION)

        self.assertEqual(self._post(agenda, "check_in", client).status_code, 403)
        self.assertEqual(self._post(agenda, "check_out", client).status_code, 403)
        agenda.refresh_from_db()
        self.assertEqual(agenda.estado, "marcada")

    def test_another_tenants_appointment_is_not_found(self):
        other = bootstrap_tenant("reception-other", modules=("health", "hr"))
        theirs = _appointment(other, _patient(other, "Rui"), _employee(other, Person.objects.create(name="X")))

        self.assertEqual(self._post(theirs, "check_in").status_code, 404)

    def test_the_reception_queue_offers_the_buttons_by_state(self):
        client = _client_with(self.tenant, FRONT_DESK)
        _appointment(self.tenant, self.patient, self.doctor, "marcada")

        widget = next(
            w for w in client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
            if w["name"] == "reception_queue"
        )
        actions = {a["name"]: a for a in widget["row_actions"]}
        rows = client.get("/api/django_resaas/dashboard/health_reception/widget/reception_queue/").json()["data"]["rows"]

        self.assertEqual(actions["check_in"]["when"], {"field": "estado", "in": ["marcada", "confirmada"]})
        self.assertEqual(actions["check_out"]["request"]["endpoint"], "health/agendas/{id}/check_out/")
        self.assertEqual(rows[0]["estado"], "marcada")

    def test_a_completed_consultation_links_to_its_documents(self):
        # the documents action opens the reception page of the row's consultation
        consulta = Consulta.objects.create(
            paciente=self.patient, employee=self.doctor, entity=self.tenant["entity"],
            branch=self.tenant["branch"], created_by=self.tenant["user"], updated_by=self.tenant["user"],
            state="Active",
        )
        _appointment(self.tenant, self.patient, self.doctor, "concluida", consulta=consulta)
        _appointment(self.tenant, self.patient, self.doctor, "marcada", hora="10:00:00")
        client = _client_with(self.tenant, RECEPTION)

        widget = next(
            w for w in client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
            if w["name"] == "reception_queue"
        )
        rows = client.get("/api/django_resaas/dashboard/health_reception/widget/reception_queue/").json()["data"]["rows"]
        by_state = {row["estado"]: row for row in rows}
        action = next(a for a in widget["row_actions"] if a["name"] == "consulta_documents")

        self.assertEqual(action["when"], {"field": "estado", "in": ["concluida"]})
        self.assertEqual(action["route"], {"name": "reception_consulta_documents", "params": {"id": "{consulta_id}"}})
        self.assertEqual(by_state["concluida"]["consulta_id"], str(consulta.id))
        self.assertIsNone(by_state["marcada"]["consulta_id"])

    # -- revert a step done by mistake --------------------------------

    def test_undo_check_in_puts_the_patient_back_to_scheduled(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "marcada")
        self._post(agenda, "check_in")

        response = self._post(agenda, "undo_check_in")

        self.assertIn(response.status_code, (200, 202), response.content)
        agenda.refresh_from_db()
        self.assertEqual(agenda.estado, "marcada")
        self.assertIsNone(agenda.checked_in_at)
        # and the patient can be checked in again
        self.assertIn(self._post(agenda, "check_in").status_code, (200, 202))

    def test_undo_check_in_only_while_waiting(self):
        for estado in ("marcada", "em_atendimento", "concluida", "cancelada"):
            agenda = _appointment(self.tenant, self.patient, self.doctor, estado)

            response = self._post(agenda, "undo_check_in")

            self.assertEqual(response.status_code, 409, estado)
            agenda.refresh_from_db()
            self.assertEqual(agenda.estado, estado)

    def test_undo_check_out_goes_back_to_in_progress_or_waiting(self):
        started = _appointment(self.tenant, self.patient, self.doctor, "concluida",
                               service_started_at=timezone.now(), completed_at=timezone.now())
        not_started = _appointment(self.tenant, self.patient, self.doctor, "concluida",
                                   checked_in_at=timezone.now(), completed_at=timezone.now())

        for agenda, expected in ((started, "em_atendimento"), (not_started, "em_espera")):
            response = self._post(agenda, "undo_check_out")

            self.assertIn(response.status_code, (200, 202), response.content)
            agenda.refresh_from_db()
            self.assertEqual(agenda.estado, expected)
            self.assertIsNone(agenda.completed_at)

    def test_undo_check_out_only_of_a_completed_visit(self):
        for estado in ("marcada", "em_espera", "em_atendimento", "faltou"):
            agenda = _appointment(self.tenant, self.patient, self.doctor, estado)

            self.assertEqual(self._post(agenda, "undo_check_out").status_code, 409, estado)

    def test_only_todays_appointments_can_be_reverted(self):
        agenda = _appointment(self.tenant, self.patient, self.doctor, "em_espera",
                              checked_in_at=timezone.now())
        Agenda.objects.filter(pk=agenda.pk).update(data=timezone.localdate() - timedelta(days=1))

        response = self._post(agenda, "undo_check_in")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "not_appointment_day")

    def test_reverting_needs_the_permission_of_the_step(self):
        waiting = _appointment(self.tenant, self.patient, self.doctor, "em_espera")
        done = _appointment(self.tenant, self.patient, self.doctor, "concluida")
        client = _client_with(self.tenant, RECEPTION)

        self.assertEqual(self._post(waiting, "undo_check_in", client).status_code, 403)
        self.assertEqual(self._post(done, "undo_check_out", client).status_code, 403)

    def test_another_tenants_appointment_cannot_be_reverted(self):
        other = bootstrap_tenant("reception-undo-other", modules=("health", "hr"))
        theirs = _appointment(other, _patient(other, "Rui"), _employee(other, Person.objects.create(name="X")), "em_espera")

        self.assertEqual(self._post(theirs, "undo_check_in").status_code, 404)

    def test_the_queue_offers_the_revert_buttons_by_state(self):
        client = _client_with(self.tenant, FRONT_DESK)
        widget = next(
            w for w in client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
            if w["name"] == "reception_queue"
        )
        actions = {a["name"]: a for a in widget["row_actions"]}

        self.assertEqual(actions["undo_check_in"]["when"], {"field": "estado", "in": ["em_espera"]})
        self.assertEqual(actions["undo_check_out"]["when"], {"field": "estado", "in": ["concluida"]})
        self.assertEqual(actions["undo_check_out"]["request"]["endpoint"], "health/agendas/{id}/undo_check_out/")

    def test_the_queue_links_to_the_patient_list_and_its_dialog(self):
        """One click: list_paciente; double click: the same list in a dialog
        (dblclick_action). Both need list_paciente."""
        client = _client_with(self.tenant, FRONT_DESK + ["list_paciente"])

        widget = next(
            w for w in client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
            if w["name"] == "reception_queue"
        )
        patients = {a["name"]: a for a in widget["actions"]}["patients"]

        self.assertEqual(patients["route"], {"name": "list_paciente"})
        self.assertEqual(patients["dblclick_action"]["dialog"], "saude.patient_list")

    def test_without_list_paciente_there_is_no_patient_list_button(self):
        client = _client_with(self.tenant, FRONT_DESK)

        widget = next(
            w for w in client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
            if w["name"] == "reception_queue"
        )

        self.assertNotIn("patients", [a["name"] for a in widget["actions"]])

    def test_without_the_permission_the_queue_hides_the_buttons(self):
        client = _client_with(self.tenant, RECEPTION)

        widget = next(
            w for w in client.get("/api/django_resaas/dashboard/health_reception/").json()["dashboard"]["widgets"]
            if w["name"] == "reception_queue"
        )

        # the step buttons are hidden; the read-only row actions (patient, documents) stay
        names = [a["name"] for a in widget["row_actions"]]
        self.assertEqual(set(names) & {"check_in", "check_out", "undo_check_in", "undo_check_out"}, set())
        self.assertIn("view_patient", names)


class BookNowTests(TestCase):
    """POST agendas/ with immediate=true ("Now"): the patient is here - the
    appointment is for today at the current time, already checked in, and
    waits in the nursing queue for vital signs. The server decides date,
    time and state; the check-in permission is required besides add_agenda."""

    def setUp(self):
        self.tenant = bootstrap_tenant("book-now", modules=("health", "hr"))
        self.doctor = _employee(self.tenant, Person.objects.create(name="Ana", surname="Doctor"))
        self.patient = _patient(self.tenant, "Maria")
        self.client = _client_with(self.tenant, FRONT_DESK + ["add_agenda"])

    def _book_now(self, client=None, **extra):
        payload = {
            "paciente": str(self.patient.id), "medico": str(self.doctor.id),
            "data": "2020-01-01", "hora_inicio": "03:00", "estado": "marcada",   # ignored: now wins
            "immediate": True, **extra,
        }
        return (client or self.client).post(URL, payload, format="json")

    def test_book_now_checks_the_patient_in_today(self):
        response = self._book_now()

        self.assertEqual(response.status_code, 201, response.content)
        agenda = Agenda.objects.get(id=response.json()["id"])
        self.assertEqual(agenda.estado, "em_espera")
        self.assertEqual(agenda.data, timezone.localdate())
        self.assertIsNotNone(agenda.checked_in_at)
        self.assertLess(abs((timezone.now() - agenda.checked_in_at).total_seconds()), 120)

    def test_the_patient_waits_for_vital_signs_in_the_nursing_queue(self):
        from health.tests.test_operational_dashboards import NURSING

        self._book_now()
        nursing = _client_with(self.tenant, NURSING)

        rows = nursing.get(
            "/api/django_resaas/dashboard/health_nursing/widget/nursing_queue/"
        ).json()["data"]["rows"]

        self.assertEqual([(r["patient"], r["vital_signs"]) for r in rows], [("Maria Flow", "Pending")])

    def test_book_now_does_not_need_a_free_time_slot(self):
        """A walk-in joins the doctor's queue, it does not reserve a slot."""
        now = timezone.localtime()
        _appointment(self.tenant, _patient(self.tenant, "Rui"), self.doctor, "marcada",
                     hora=now.time().replace(second=0, microsecond=0))

        self.assertEqual(self._book_now().status_code, 201)

    def test_book_now_needs_the_check_in_permission(self):
        client = _client_with(self.tenant, RECEPTION + ["add_agenda"])

        response = self._book_now(client)

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Agenda.objects.filter(paciente=self.patient).exists())

    def test_creating_an_appointment_as_waiting_needs_it_too(self):
        client = _client_with(self.tenant, RECEPTION + ["add_agenda"])

        response = self._book_now(client, immediate=False, data=str(timezone.localdate()),
                                  hora_inicio="10:00", estado="em_espera")

        self.assertEqual(response.status_code, 403)

    def test_a_normal_booking_is_unchanged(self):
        response = self._book_now(immediate=False, data=str(timezone.localdate() + timedelta(days=1)),
                                  hora_inicio="10:00", estado="marcada")

        self.assertEqual(response.status_code, 201, response.content)
        agenda = Agenda.objects.get(id=response.json()["id"])
        self.assertEqual((agenda.estado, agenda.checked_in_at), ("marcada", None))
