"""The saude documents that can be printed (django_resaas core/printing)."""
from django_resaas.saas.core.utils.translate import Translate

# the clinical abbreviation printed in front of each vital sign ("T: 36.5 °C")
VITAL_SIGLAS = {
    "temperatura": "T", "saturacao_oxigenio": "SpO2", "frequencia_cardiaca": "FC",
    "ta_sistolica": "PA", "frequencia_respiratoria": "FR", "pulso": "P",
    "glicemia": "GLIC", "glasgow": "GCS", "peso": "Peso", "altura": "Alt",
    "circunferencia_abdominal": "CA", "dor": "Dor",
}

# the abbreviation printed for each calculated parameter (vital_signs_service.calculations keys)
CALC_SIGLAS = {
    "bmi": "IMC", "map": "PAM", "pulse_pressure": "PP", "shock_index": "IC", "waist_height": "RCA",
}


def _vital_signs(request):
    from health.models.dadovital import DadoVital

    # the request's Entity and Branch only (clinical data: view_dadovital)
    return DadoVital.objects.filter(
        entity_id=request.entity_id, branch_id=request.branch_id,
    ).select_related("paciente__person", "employee__person", "agenda", "entity")


def _vital_signs_context(request, record, paper):
    from health.services import vital_signs_service as vs

    t = lambda text: Translate.tdc(request, text)  # noqa: E731
    values = vs._values(record)

    def shown(value):
        # 36.50 -> 36.5, 70.00 -> 70 (Decimal fields keep their places)
        from decimal import Decimal

        return f"{value.normalize():f}" if isinstance(value, Decimal) else str(value)

    rows = []
    for field, label in vs.LABELS.items():
        if field == "ta_diastolica":
            continue
        if field == "ta_sistolica":
            sys, dia = values.get("ta_sistolica"), values.get("ta_diastolica")
            # every parameter keeps its line on the sheet, even when it was not filled ("-")
            if sys is None and dia is None:
                rows.append({"sigla": VITAL_SIGLAS["ta_sistolica"], "label": t("Blood pressure"),
                             "value": "-", "unit": "", "status": None, "level": "none"})
                continue
            rows.append({"sigla": VITAL_SIGLAS["ta_sistolica"], "label": t("Blood pressure"),
                         "value": f"{sys if sys is not None else '-'}/{dia if dia is not None else '-'}",
                         "unit": "mmHg", "status": _status(t, vs.status_of("ta_sistolica", values)),
                         "level": vs.status_of("ta_sistolica", values)["level"]})
            continue
        value = values.get(field)
        if value is None:
            rows.append({"sigla": VITAL_SIGLAS.get(field, t(label)), "label": t(label), "value": "-",
                         "unit": "", "status": None, "level": "none"})
            continue
        unit = "/10" if field == "dor" else vs.UNITS.get(field, "")
        rows.append({"sigla": VITAL_SIGLAS.get(field, t(label)), "label": t(label), "value": shown(value), "unit": unit,
                     "status": _status(t, vs.status_of(field, values)), "level": vs.status_of(field, values)["level"]})

    calcs = [{"label": t(c["label"]), "sigla": CALC_SIGLAS.get(c["key"], t(c["label"])),
              "value": "-" if c["value"] is None else c["value"], "unit": "" if c["value"] is None else c["unit"],
              "status": _status(t, c["status"]), "level": (c["status"] or {}).get("level", "none")}
             for c in vs.calculations(values)]

    patient = record.paciente.person
    # a small sheet (A7 = half an A6, A6; `paper` is its oriented PAPER_FORMATS row):
    # everything on one page - the measurements and calculations two per line
    paper = paper or {}
    # small sheets (A7, A6: short side <= 105 mm) and any sheet lying down: the compact grid (one page)
    compact = not paper.get("thermal") and (paper.get("landscape") or paper.get("short_side", paper.get("width", 999)) <= 105)
    # three values per line on the compact sheet (the slip is narrow but short: the values fit in columns)
    per_line = 3 if compact else 2
    choice = lambda name: dict(record._meta.get_field(name).choices).get(getattr(record, name), getattr(record, name))  # noqa: E731
    return {
        "record": record,
        "patient": patient.full_name,
        "nid": record.paciente.nid,
        "age": patient.age,
        "professional": getattr(getattr(record.employee, "person", None), "full_name", None),
        "tipo": t(choice("tipo")),
        "rows": rows,
        "calcs": calcs,
        "compact": compact,
        "fonts": _sheet_sizes(paper),
        "per_line": per_line,
        "pairs": [rows[i:i + per_line] for i in range(0, len(rows), per_line)],
        # rows of parameters sized to the sheet's width (see _fit_lines): no row goes to a second line
        "lines": _fit_lines(rows, paper),
        "calc_lines": _fit_lines(calcs, paper),
        "labels": {key: t(text) for key, text in {
            "title": "Vital signs and anthropometrics", "patient": "Patient", "nid": "NID", "age": "Age", "years": "years",
            "date": "Date", "type": "Type", "recorded_by": "Recorded by", "measurement": "Measurement",
            "value": "Value", "calculations": "Calculations",
        }.items()},
    }


def _fit_lines(items, paper):
    """Groups parameters into table rows that fit the sheet's width.

    The table's columns are shared by all its rows, each as wide as its widest
    cell: the number of columns is the largest one whose columns fit together,
    so no value wraps or leaves the sheet. The width of a cell is estimated from
    its text and the table's font size (bold digits are about 0.7 em wide)."""
    thermal = bool(paper.get("thermal"))
    # the page margins: the roll's own, or the sheets' 3.5 mm (vital_signs.html)
    margin_mm = (paper.get("margin") or 3) if thermal else 3.5
    usable_mm = max((paper.get("width") or 74) - 2 * margin_mm, 20)
    size_pt = float(_sheet_sizes(paper)["table"].rstrip("pt"))
    pad_mm = 0.8 if thermal else 2.2
    widths = [len(f"{item['sigla']}: {item['value']} {item['unit']}") * 0.7 * size_pt * 0.3528 + 2 * pad_mm
              for item in items]
    columns = next((n for n in range(len(items), 1, -1)
                    if sum(max(widths[c::n]) for c in range(n)) <= usable_mm), 1)
    return [items[i:i + columns] for i in range(0, len(items), columns)]


def _sheet_sizes(paper):
    # the A7 sizes are the base; an A6 sheet (105 mm wide, 1.42 x the A7's 74 mm)
    # scales the text and the header images by the same proportion
    factor = 105 / 74 if paper.get("width") == 105 and not paper.get("thermal") else 1.0
    return {
        "body": f"{5.5 * factor:.2f}pt",
        # the parameters' table: a little smaller than the body
        "table": f"{5 * factor:.2f}pt",
        "title": f"{8 * factor:.1f}px",
        # the patient's name: one point above the title (px -> pt: 0.75)
        "name": f"{8 * factor * 0.75 + 1:.2f}pt",
        "cell": f"{56 * factor:.0f}px",
        "img": f"{52 * factor:.0f}px",
        "footer": f"{5 * factor:.2f}pt",
    }


def _status(t, status):
    if not status or not status.get("label") or status.get("level") in (None, "none", "normal"):
        return None
    return t(status["label"])


def _vital_signs_title(record):
    return f"vital-signs-{str(record.id).split('-')[0]}"


DOCUMENTS = [
    {
        "code": "saude.vital_signs",
        "label": "Vital signs",
        "permission": "view_dadovital",
        "template": "saude/print/vital_signs.html",
        # the owner's slip: half an A6 standing up (A7, 74 x 105 mm) by default; the others on request
        "formats": ["a7", "a6", "a5", "a4", "thermal_80", "thermal_58"],
        "default_format": "a7",
        # the owner's slip: half an A6, standing up (portrait)
        "landscape": False,
        "queryset": _vital_signs,
        "context": _vital_signs_context,
        "title": _vital_signs_title,
    },
]
