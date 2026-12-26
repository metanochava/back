"""The Receptionist searches the people of its own Entity, never another's."""
from django.test import TestCase

from django_resaas.useraccess.services.person_scope_service import membership_models
from health.profiles import SAUDE_PROFILES
from health.tests.test_operational_dashboards import _client_with, _patient
from testutils.tenant import bootstrap_tenant

RECEPTIONIST = next(p for p in SAUDE_PROFILES if p["name"] == "Receptionist")["permissions"]
PERSONS = "/api/django_resaas/persons/"


class PeopleByEntityTests(TestCase):

    def setUp(self):
        modules = ("health", "hr", "django_resaas")
        self.mine = bootstrap_tenant("people-mine", modules=modules)
        self.theirs = bootstrap_tenant("people-theirs", modules=modules)
        self.client = _client_with(self.mine, RECEPTIONIST)
        self.own = _patient(self.mine, "Zulmira").person
        self.other = _patient(self.theirs, "Zulmiro").person

    def _ids(self, url, **params):
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        return {r["id"] for r in (data["results"] if isinstance(data, dict) else data)}

    def test_the_search_finds_only_the_people_of_the_entity(self):
        for params in ({}, {"search": "zulmir"}, {"search": "zulmir", "select": "true", "preview": "true"}, {"objects": "all", "search": "zulmir"}):
            with self.subTest(params):
                ids = self._ids(PERSONS, page_size=100, **params)
                self.assertIn(str(self.own.id), ids)
                self.assertNotIn(str(self.other.id), ids)

    def test_the_relation_picker_finds_only_the_people_of_the_entity(self):
        ids = self._ids("/api/django_resaas/relations/", model="useraccess.Person", search="zulmir")
        self.assertEqual(ids, {str(self.own.id)})

    def test_a_person_registered_in_both_entities_is_listed_in_both(self):
        type(_patient(self.mine, "Outro")).objects.create(
            person=self.other, entity=self.mine["entity"], branch=self.mine["branch"], nid="NID-SHARED")
        self.assertIn(str(self.other.id), self._ids(PERSONS, page_size=100, search="zulmir"))

    def test_the_modules_that_own_people_declare_it(self):
        self.assertEqual(
            {m._meta.label for m, _ in membership_models()},
            {"health.Paciente", "hr.Employee", "academic.Student", "academic.Guardian",
             "purchases.Supplier", "sales.Customer", "sales.CustomerContact"},
        )
