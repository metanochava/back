"""Printing a vital signs record (saude/documents.py "saude.vital_signs"):
half an A6 sheet (A7) by default, on one page, tenant scoped, view_dadovital."""
from datetime import timedelta

from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from django_resaas.saas.core import printing
from django_resaas.saas.core.printing.render import _context, oriented, page_css
from health.models.dadovital import DadoVital
from health.tests.test_operational_dashboards import NURSING, _appointment, _client_with, _employee, _patient
from testutils.tenant import bootstrap_tenant


def _tenant(label):
    """A tenant whose Entity Type has saude active too (printing checks both,
    like the menus: core/printing/registry.available)."""
    from django_resaas.saas.models.app import App
    from django_resaas.organizations.models.entity_type_app import EntityTypeApp

    tenant = bootstrap_tenant(label, modules=("health", "hr"))
    EntityTypeApp.objects.get_or_create(entity_type=tenant["entity"].entity_type, app=App.objects.get(name="health"))
    return tenant

FULL = {
    "peso": "62.5", "altura": "1.80", "circunferencia_abdominal": "88", "temperatura": "38.4",
    "temperatura_local": "axilar", "frequencia_cardiaca": 110, "frequencia_respiratoria": 24, "pulso": 108,
    "saturacao_oxigenio": 93, "ta_sistolica": 150, "ta_diastolica": 95, "glicemia": "8.2",
    "glicemia_momento": "aleatoria", "dor": 4, "glasgow": 14, "estado_consciencia": "sonolento",
    "observacao": "Febre ha dois dias.",
}


class VitalSignsPrintTests(TestCase):

    def setUp(self):
        self.tenant = _tenant("vitals-print")
        professional = _employee(self.tenant, self.tenant["user"].person)
        self.patient = _patient(self.tenant, "Maria")
        self.agenda = _appointment(self.tenant, self.patient, professional,
                                   "em_espera", checked_in_at=timezone.now() - timedelta(minutes=5))
        self.client = _client_with(self.tenant, NURSING)
        response = self.client.post("/api/health/dadovitals/", {"agenda": str(self.agenda.id), **FULL}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.record = DadoVital.objects.get(id=response.json()["id"])

    def test_the_document_is_offered_on_an_a6_sheet_by_default(self):
        documents = self.client.get("/api/printing/documents/").json()["documents"]
        vitals = next(d for d in documents if d["code"] == "saude.vital_signs")
        self.assertEqual(vitals["default_format"], "a6")

    def test_the_pdf_of_a_record(self):
        response = self.client.get(f"/api/printing/saude.vital_signs/{self.record.id}/pdf/", {"paper": "a6"})
        self.assertEqual(response.status_code, 200, getattr(response, "content", b"")[:300])
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_every_value_fits_on_one_a7_portrait_page(self):
        from weasyprint import HTML

        document = printing.get("saude.vital_signs")
        request = self.client.get("/api/printing/documents/").wsgi_request
        request.entity_id, request.branch_id = self.tenant["entity"].id, self.tenant["branch"].id
        context = _context(request, document, self.record, "a7")
        context["request"], context["page_css"] = request, page_css(context["paper"])
        self.assertTrue(context["compact"])
        # half an A6 standing up: 74 x 105 mm
        self.assertEqual((context["paper"]["width"], context["paper"]["height"]), (74, 105))
        pages = HTML(string=render_to_string(document["template"], context)).render().pages
        self.assertEqual(len(pages), 1)

    def test_a6_uses_the_compact_layout_like_a7_and_fits_one_page(self):
        from weasyprint import HTML

        document = printing.get("saude.vital_signs")
        request = self.client.get("/api/printing/documents/").wsgi_request
        request.entity_id, request.branch_id = self.tenant["entity"].id, self.tenant["branch"].id
        context = _context(request, document, self.record, "a6")
        context["request"], context["page_css"] = request, page_css(context["paper"])
        self.assertTrue(context["compact"])
        self.assertEqual((context["paper"]["width"], context["paper"]["height"]), (105, 148))
        pages = HTML(string=render_to_string(document["template"], context)).render().pages
        self.assertEqual(len(pages), 1)

    def test_another_tenants_record_is_not_printed(self):
        other = _tenant("vitals-print-b")
        client = _client_with(other, NURSING)
        response = client.get(f"/api/printing/saude.vital_signs/{self.record.id}/pdf/")
        self.assertEqual(response.status_code, 404)


class FitLinesTests(SimpleTestCase):
    """The parameters' columns are shared by every row: together they must fit the sheet."""

    ROWS = [("T", "38.4", "°C"), ("SpO2", "93", "%"), ("FC", "110", "bpm"), ("PA", "220/140", "mmHg"),
            ("FR", "24", "rpm"), ("P", "-", ""), ("GLIC", "128.5", "mmol/L"), ("GCS", "-", ""),
            ("Peso", "162.55", "kg"), ("Alt", "-", ""), ("CA", "188.5", "cm"), ("Dor", "4", "/10")]

    def test_no_value_leaves_the_sheet_on_any_paper(self):
        from weasyprint import HTML

        from health.documents import _fit_lines, _sheet_sizes

        def boxes(box):
            yield box
            for child in getattr(box, "children", None) or []:
                yield from boxes(child)

        items = [{"sigla": s, "value": v, "unit": u, "level": "none"} for s, v, u in self.ROWS]
        for code in printing.PAPER_FORMATS:
            for landscape in (False, True):
                paper = oriented({}, code, landscape)
                lines = _fit_lines(items, paper)
                self.assertEqual([i for line in lines for i in line], items)
                html = render_to_string("saude/print/vital_signs.html", {
                    "document": {"label": "Vital signs"},
                    "paper": paper, "page_css": page_css(paper), "fonts": _sheet_sizes(paper), "lines": lines})
                for page in HTML(string=html).render().pages:
                    page_box = page._page_box
                    right = page_box.margin_left + page_box.width
                    for box in boxes(page_box):
                        if type(box).__name__ == "TextBox":
                            self.assertLessEqual(box.position_x + box.width, right + 0.5, (code, landscape, box.text))
