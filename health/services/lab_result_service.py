"""Structured laboratory results.

Definition (ExamParameter / ExamReferenceRange)
    -> record (ResultParameterValue, with a snapshot of the definition)
    -> validate (validate_resultadoexamemedico - exam_request_service)
    -> release  (release_resultadoexamemedico; the patient only ever sees
                 released results)

Rules
- The server decides which parameters a result has: unknown, inactive,
  repeated or other-exam parameters are rejected, required ones must be
  present, every value is validated by its data type.
- Reference ranges are configuration: the most specific active range that
  matches the patient's sex and age at the time of the result applies.
  Without a range there is no flag - nothing is invented.
- A value keeps the snapshot it was recorded with (name, unit, reference,
  flag); changing the configuration never rewrites history.
- A validated result is immutable. A correction is a new revision of the
  same exam item (amend); the previous one stays, superseded.
- Every step is recorded in the audit log (audit_service).
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework import status

from django_resaas.saas.core.exceptions import ConflictError, ResaasAPIException
from django_resaas.saas.core.services import audit_service

from health.models.exam_parameter import ExamParameter
from health.models.resultadoexamemedico import ResultadoExameMedico
from health.models.result_parameter_value import ResultParameterValue

# values that can be charted: numeric, and their parameter is graphable (a
# value whose parameter was deleted keeps only its snapshot: numeric decides)
GRAPHABLE_VALUES = Q(data_type__in=ExamParameter.NUMERIC_TYPES) & (
    Q(parameter__isnull=True) | Q(parameter__graphable=True)
)

TRUE_VALUES = {True, "true", "True", "1", 1, "yes", "Yes"}
FALSE_VALUES = {False, "false", "False", "0", 0, "no", "No"}


def _error(message, code, details=None, http_status=status.HTTP_400_BAD_REQUEST):
    return ResaasAPIException(message, code=code, details=details, status_code=http_status)


# ============================================================
# DEFINITION
# ============================================================

def active_parameters(exame):
    return list(ExamParameter.objects.filter(exame=exame, active=True).order_by("order", "name"))


def patient_age_days(patient, on_date=None):
    birth = getattr(getattr(patient, "person", None), "date_of_birth", None)
    if not birth:
        return None
    return ((on_date or date.today()) - birth).days


def applicable_range(parameter, patient, on_date=None):
    """Most specific active range for the patient's sex and age: a range
    naming the sex beats a sex-neutral one, a range with an age band beats
    one without. None when nothing matches (no flag then)."""

    if not parameter.is_numeric:
        return None

    sex = getattr(getattr(patient, "person", None), "gender", None)
    age = patient_age_days(patient, on_date)
    best, best_score = None, -1

    for rng in parameter.reference_ranges.filter(active=True):
        if rng.sex and rng.sex != sex:
            continue
        if rng.age_min_days is not None and (age is None or age < rng.age_min_days):
            continue
        if rng.age_max_days is not None and (age is None or age > rng.age_max_days):
            continue

        score = (2 if rng.sex else 0) + (1 if rng.age_min_days is not None or rng.age_max_days is not None else 0)
        if score > best_score:
            best, best_score = rng, score

    return best


def compute_flag(value, rng):
    if value is None or rng is None:
        return None
    if rng.critical_low is not None and value < rng.critical_low:
        return ResultParameterValue.CRITICAL_LOW
    if rng.critical_high is not None and value > rng.critical_high:
        return ResultParameterValue.CRITICAL_HIGH
    if rng.low is not None and value < rng.low:
        return ResultParameterValue.LOW
    if rng.high is not None and value > rng.high:
        return ResultParameterValue.HIGH
    return ResultParameterValue.NORMAL


def form_schema(item):
    """What the result form of an exam item is built from."""

    patient = item.pedido.patient
    parameters = active_parameters(item.exame)
    current = latest_result(item)
    values = {v.parameter_code: v for v in current.parameter_values.all()} if current else {}

    return {
        "item": str(item.id),
        "exam": item.exame.nome,
        "patient": patient.person.full_name if patient else None,
        "collected_at": item.data_colheita.isoformat() if item.data_colheita else None,
        "result": _result_summary(current),
        "parameters": [
            {
                "code": p.code,
                "name": p.name,
                "data_type": p.data_type,
                "unit": p.unit,
                "required": p.required,
                "graphable": p.is_graphable,
                "decimal_places": p.decimal_places,
                "choices": p.choices or [],
                "reference": _range_dict(applicable_range(p, patient)),
                "value": _value_dict(values[p.code]) if p.code in values else None,
            }
            for p in parameters
        ],
    }


# ============================================================
# RECORD
# ============================================================

def _coerce(parameter, raw):
    """(value_numeric, value_text, value_boolean, value_date) or a field
    error text."""

    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return None

    kind = parameter.data_type

    if kind in ExamParameter.NUMERIC_TYPES:
        try:
            number = Decimal(str(raw).replace(",", "."))
        except (InvalidOperation, ValueError):
            return "Enter a number."
        if not number.is_finite():
            return "Enter a number."
        if kind == ExamParameter.INTEGER and number != number.to_integral_value():
            return "Enter a whole number."
        if (kind == ExamParameter.DECIMAL and parameter.decimal_places is not None
                and -number.as_tuple().exponent > parameter.decimal_places):
            return f"Use at most {parameter.decimal_places} decimal places."
        return (number, None, None, None)

    if kind == ExamParameter.BOOLEAN:
        if raw in TRUE_VALUES:
            return (None, None, True, None)
        if raw in FALSE_VALUES:
            return (None, None, False, None)
        return "Choose yes or no."

    if kind == ExamParameter.CHOICE:
        if str(raw) not in [str(c) for c in parameter.choices or []]:
            return "Choose one of the allowed values."
        return (None, str(raw), None, None)

    if kind == ExamParameter.DATE:
        if isinstance(raw, date):
            return (None, None, None, raw)
        try:
            return (None, None, None, date.fromisoformat(str(raw).strip()[:10]))
        except ValueError:
            return "Enter a valid date (YYYY-MM-DD)."

    return (None, str(raw), None, None)


def _validate_values(item, values):
    if not isinstance(values, dict):
        raise _error("Values must be an object of parameter code to value.", "invalid_values")

    parameters = {p.code: p for p in active_parameters(item.exame)}
    field_errors, cleaned = {}, {}

    for code in values:
        if code not in parameters:
            field_errors[code] = ["Unknown parameter for this exam."]

    for code, parameter in parameters.items():
        coerced = _coerce(parameter, values.get(code))
        if isinstance(coerced, str):
            field_errors[code] = [coerced]
        elif coerced is None:
            if parameter.required:
                field_errors[code] = ["This parameter is required."]
        else:
            cleaned[code] = (parameter, coerced)

    if field_errors:
        raise _error("Some values are not valid.", "invalid_result_values", details=field_errors)

    return cleaned


def latest_result(item):
    return item.resultados.order_by("-numero_revisao", "-created_at").first()


def _next_revision(item):
    last = item.resultados.order_by("-numero_revisao").values_list("numero_revisao", flat=True).first()
    return (last or 0) + 1


@transaction.atomic
def record_result(request, item, values, *, observacao=None, laudo=None):
    """Creates or replaces the structured values of the item's current
    (not yet validated) result. A validated result is never changed: amend
    it first."""

    from health.services.exam_request_service import forbid_cancelled

    forbid_cancelled(item)
    cleaned = _validate_values(item, values)
    patient = item.pedido.patient
    now = timezone.now()

    result = latest_result(item)
    if result is not None:
        result = ResultadoExameMedico.objects.select_for_update().get(pk=result.pk)
    if result is not None and result.validado:
        raise ConflictError(
            "A validated result cannot be changed. Create a new revision (amend).",
            code="result_already_validated",
        )

    if result is None:
        result = ResultadoExameMedico.objects.create(
            paciente=patient,
            item_pedido=item,
            nome=item.exame.nome,
            tipo=ResultadoExameMedico.FILE,
            numero_revisao=_next_revision(item),
            data_colheita=item.data_colheita,
            data_resultado=now,
            observacao=observacao,
            laudo=laudo,
            emitido_por=request.user,
            entity_id=request.entity_id,
            branch_id=request.branch_id,
            created_by=request.user,
            updated_by=request.user,
            # TimeModel.state defaults to 'Inactive': the right-menu history
            # lists only Active documents
            state="Active",
        )
    else:
        result.data_resultado = now
        result.updated_by = request.user
        fields = ["data_resultado", "updated_by", "updated_at"]
        if observacao is not None:
            result.observacao = observacao
            fields.append("observacao")
        if laudo is not None:
            result.laudo = laudo
            fields.append("laudo")
        result.save(update_fields=fields)
        # a draft (never validated): its previous values are replaced; each
        # recording is in the audit log
        result.parameter_values.all().hard_delete()

    on_date = timezone.localdate(now)
    ResultParameterValue.objects.bulk_create([
        _build_value(result, parameter, coerced, patient, on_date, request, now)
        for parameter, coerced in cleaned.values()
    ])

    audit_service.record(action="LAB_RESULT_RECORDED", target=result, actor=request.user,
                         request=request, entity_id=request.entity_id)
    return result


REPORT_FIELDS = ("valor_resultado", "laudo", "observacao")
VALUE_MAX_LENGTH = ResultadoExameMedico._meta.get_field("valor_resultado").max_length


@transaction.atomic
def resolve_patient_folder(request, patient, folder_id):
    """The patient's results folder a result file is placed in (record_report
    `pai`): a folder of THIS patient in the caller's Entity/Branch, not in the
    trash. Empty = the patient's root. Anything else is refused - a file never
    lands in another patient's tree."""

    if folder_id in (None, "", "null", "None"):
        return None
    folder = (
        ResultadoExameMedico.objects
        .filter(pk=folder_id, tipo=ResultadoExameMedico.FOLDER, paciente=patient,
                entity_id=request.entity_id, branch_id=request.branch_id, na_lixeira=False)
        .first()
        if _is_uuid(folder_id) else None
    )
    if folder is None:
        raise _error("Choose a folder of this patient.", "invalid_folder",
                     details={"pai": ["Choose a folder of this patient."]})
    return folder


def _is_uuid(value):
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


def record_report(request, item, *, valor_resultado=None, laudo=None, observacao=None, file=None, folder=None):
    """The free-form way of entering a result (the one the result screen had
    before structured parameters): a value, the report text, an observation
    and/or an attached file, on the SAME result record the structured form
    uses - the item's current, not yet validated revision (created when there
    is none). A validated result is never changed: amend it first.

    Collection and result times are the server's (item.data_colheita, now).

    `folder` (id, optional): the patient's results folder the file goes into
    (resolve_patient_folder); not given = the result keeps its folder (a new
    one starts at the patient's root)."""

    from health.services.exam_request_service import forbid_cancelled

    forbid_cancelled(item)
    given = {"valor_resultado": valor_resultado, "laudo": laudo, "observacao": observacao}
    if all(value in (None, "") for value in given.values()) and not file:
        raise _error("Enter a value, a report, an observation or a file.", "empty_result")
    if valor_resultado and len(str(valor_resultado)) > VALUE_MAX_LENGTH:
        raise _error("Some values are not valid.", "invalid_result_values",
                     details={"valor_resultado": ["This value is too long."]})

    now = timezone.now()
    result = latest_result(item)
    if result is not None:
        result = ResultadoExameMedico.objects.select_for_update().get(pk=result.pk)
    if result is not None and result.validado:
        raise ConflictError(
            "A validated result cannot be changed. Create a new revision (amend).",
            code="result_already_validated",
        )

    if result is None:
        result = ResultadoExameMedico(
            paciente=item.pedido.patient,
            item_pedido=item,
            nome=item.exame.nome,
            tipo=ResultadoExameMedico.FILE,
            numero_revisao=_next_revision(item),
            data_colheita=item.data_colheita,
            emitido_por=request.user,
            entity_id=request.entity_id,
            branch_id=request.branch_id,
            created_by=request.user,
        )

    for field, value in given.items():
        if value is not None:
            setattr(result, field, value)
    if file:
        result.file = file
    if folder is not None:
        result.pai = resolve_patient_folder(request, item.pedido.patient, folder)
    result.data_resultado = now
    result.updated_by = request.user
    result.save()

    audit_service.record(action="LAB_RESULT_RECORDED", target=result, actor=request.user,
                         request=request, entity_id=request.entity_id)
    return result


def _build_value(result, parameter, coerced, patient, on_date, request, now):
    numeric, text, boolean, day = coerced
    rng = applicable_range(parameter, patient, on_date)

    return ResultParameterValue(
        result=result,
        parameter=parameter,
        parameter_code=parameter.code,
        parameter_name=parameter.name,
        data_type=parameter.data_type,
        unit=parameter.unit,
        reference_low=rng.low if rng else None,
        reference_high=rng.high if rng else None,
        reference_label=rng.label if rng else None,
        value_numeric=numeric,
        value_text=text,
        value_boolean=boolean,
        value_date=day,
        flag=compute_flag(numeric, rng),
        recorded_by=request.user,
        recorded_at=now,
        entity_id=result.entity_id,
        branch_id=result.branch_id,
        created_by=request.user,
        updated_by=request.user,
    )


# ============================================================
# RELEASE / AMEND
# ============================================================

@transaction.atomic
def release_result(request, result):
    result = ResultadoExameMedico.objects.select_for_update().get(pk=result.pk)

    if not result.validado:
        raise ConflictError("Only a validated result can be released.", code="result_not_validated")
    if result.released:
        raise ConflictError("This result is already released.", code="result_already_released")

    result.released = True
    result.released_by = request.user
    result.released_at = timezone.now()
    result.save(update_fields=["released", "released_by", "released_at", "updated_at"])

    audit_service.record(action="LAB_RESULT_RELEASED", target=result, actor=request.user,
                         request=request, entity_id=request.entity_id,
                         details={"revision": result.numero_revisao})
    return result


@transaction.atomic
def amend_result(request, result, reason):
    """New revision of a validated result (the correction path). The
    previous revision stays unchanged and becomes superseded; the new one
    starts as a copy of its values and must be validated and released
    again."""

    if not reason or not str(reason).strip():
        raise _error("A reason is required to amend a result.", "amend_reason_required",
                     details={"reason": ["This field is required."]})

    result = ResultadoExameMedico.objects.select_for_update().get(pk=result.pk)
    item = result.item_pedido

    if item is None:
        raise _error("Only exam results can be amended.", "not_an_exam_result")
    if not result.validado:
        raise ConflictError("Only a validated result is amended; change it directly.",
                            code="result_not_validated")
    if latest_result(item).pk != result.pk:
        raise ConflictError("A newer revision already exists.", code="result_superseded")

    now = timezone.now()
    revision = ResultadoExameMedico.objects.create(
        paciente=result.paciente,
        item_pedido=item,
        nome=result.nome,
        tipo=result.tipo,
        numero_revisao=_next_revision(item),
        data_colheita=result.data_colheita,
        data_resultado=now,
        observacao=f"Amendment of revision {result.numero_revisao}: {reason}",
        laudo=result.laudo,
        # a free-form result's value comes along too (before lab phase 10 it
        # was dropped, leaving an empty revision); the attachment below
        valor_resultado=result.valor_resultado,
        emitido_por=request.user,
        entity_id=result.entity_id,
        branch_id=result.branch_id,
        created_by=request.user,
        updated_by=request.user,
        state="Active",
    )

    if result.file:
        # same stored file and its metadata, without save() (which would
        # re-read the file from storage)
        ResultadoExameMedico.objects.filter(pk=revision.pk).update(
            file=result.file.name, tamanho=result.tamanho,
            extensao=result.extensao, mime_type=result.mime_type,
        )

    copies = []
    for value in result.parameter_values.all():
        value.pk = None
        value.id = None
        value.result = revision
        value.recorded_by = request.user
        value.recorded_at = now
        copies.append(value)
    ResultParameterValue.objects.bulk_create(copies)

    # the exam is open again until the new revision is validated
    details = {"reason": str(reason).strip(), "revision": result.numero_revisao,
               "new_revision": revision.numero_revisao}
    from health.models.itempedidoexamemedico import ItemPedidoExameMedico
    locked = ItemPedidoExameMedico.objects.select_for_update().get(pk=item.pk)
    if locked.estado_exame == "concluido":
        locked.estado_exame = "processamento"
        locked.save(update_fields=["estado_exame", "updated_at"])
        details.update({"item_from": "concluido", "item_to": "processamento"})

    audit_service.record(action="LAB_RESULT_AMENDED", target=result, actor=request.user,
                         request=request, entity_id=request.entity_id, details=details)
    return revision


# ============================================================
# HISTORY / EVOLUTION
# ============================================================

def current_revision_values(queryset, *, released_only=False):
    """Values of the latest revision of each exam item only (a superseded
    revision is history of the correction, not a second measurement).

    released_only (views of RELEASED results - patient, consultation panel):
    only a newer RELEASED revision supersedes, so an amendment still being
    corrected never hides the result already released (lab phase 14)."""

    newer = ResultadoExameMedico.objects.filter(
        item_pedido_id=OuterRef("result__item_pedido_id"),
        numero_revisao__gt=OuterRef("result__numero_revisao"),
    )
    if released_only:
        newer = newer.filter(released=True, na_lixeira=False)
    return queryset.annotate(_superseded=Exists(newer)).filter(_superseded=False)


def evolution(values_queryset, parameter_code, date_from=None, date_to=None, *, released_only=False):
    """Time series of one parameter (by its stable code) for a queryset of
    values already scoped to ONE patient and to the tenant. Validated
    results only; released ones only when released_only (patient view)."""

    qs = current_revision_values(values_queryset.filter(
        parameter_code=parameter_code,
        result__validado=True,
        result__na_lixeira=False,
    ), released_only=released_only)
    if released_only:
        qs = qs.filter(result__released=True, parameter__patient_visible=True)
    if date_from:
        qs = qs.filter(result__data_resultado__date__gte=date_from)
    if date_to:
        qs = qs.filter(result__data_resultado__date__lte=date_to)

    values = list(qs.select_related("result", "parameter").order_by("result__data_resultado", "result__created_at"))
    numeric = bool(values) and all(v.data_type in ExamParameter.NUMERIC_TYPES for v in values)
    last = values[-1] if values else None
    # charted only when numeric and the (current) parameter is graphable
    graphable = numeric and (last.parameter is None or last.parameter.graphable)

    return {
        "parameter": {
            "code": parameter_code,
            "name": last.parameter_name if last else None,
            "unit": last.unit if last else None,
            "numeric": numeric,
            "graphable": graphable,
        },
        "points": [
            {
                "result": str(v.result_id),
                "date": (v.result.data_resultado or v.result.created_at).isoformat(),
                "value": format(v.value_numeric.normalize(), "f") if v.value_numeric is not None else v.display_value,
                "unit": v.unit,
                "reference": {"low": _dec(v.reference_low), "high": _dec(v.reference_high), "label": v.reference_label},
                "flag": v.flag,
            }
            for v in values
        ],
    }


HISTORY_PAGE_SIZE = 20
HISTORY_MAX_PAGE_SIZE = 50


def history(patient, entity_id, *, exam_id=None, parameter_code=None, date_from=None, date_to=None,
            page=1, page_size=HISTORY_PAGE_SIZE, only_validated=True, search=None):
    """Validated exam results of ONE patient (lab phase 11), newest first,
    latest revision of each exam item only, each with its SNAPSHOT values
    (what was recorded, never today's configuration). Filtered and paginated
    in the database: by exam, by parameter (results that have it) and by
    result date. only_validated=False also returns what was entered and not
    validated yet (the results page's "Data" view); each row says which.
    search: text in the exam name, a parameter name or the free value."""

    newer = ResultadoExameMedico.objects.filter(
        item_pedido_id=OuterRef("item_pedido_id"), numero_revisao__gt=OuterRef("numero_revisao"),
    )
    qs = (
        ResultadoExameMedico.objects
        .filter(paciente=patient, entity_id=entity_id, item_pedido__isnull=False, na_lixeira=False)
        .annotate(_superseded=Exists(newer)).filter(_superseded=False)
    )
    if only_validated:
        qs = qs.filter(validado=True)
    if search:
        qs = qs.filter(
            Q(item_pedido__exame__nome__icontains=search)
            | Q(parameter_values__parameter_name__icontains=search)
            | Q(valor_resultado__icontains=search)
        ).distinct()
    if exam_id:
        qs = qs.filter(item_pedido__exame_id=exam_id)
    if parameter_code:
        qs = qs.filter(parameter_values__parameter_code=parameter_code).distinct()
    if date_from:
        qs = qs.filter(data_resultado__date__gte=date_from)
    if date_to:
        qs = qs.filter(data_resultado__date__lte=date_to)

    page_size = max(1, min(int(page_size or HISTORY_PAGE_SIZE), HISTORY_MAX_PAGE_SIZE))
    page = max(1, int(page or 1))
    total = qs.count()
    rows = (
        qs.select_related("item_pedido__exame", "validado_por")
        .prefetch_related("parameter_values")
        .order_by("-data_resultado", "-created_at")[(page - 1) * page_size: page * page_size]
    )

    return {
        "results": [_result_row(r) for r in rows],
        "pagination": {"page": page, "page_size": page_size, "total": total},
    }


def _result_row(r):
    """One result as the results page shows it: the exam, its SNAPSHOT values
    and what was typed with it (value, report, observation)."""

    item = r.item_pedido
    return {
        "id": str(r.id),
        "exam": {"id": str(item.exame_id), "name": item.exame.nome} if item else None,
        "date": (r.data_resultado or r.created_at).isoformat(),
        "revision": r.numero_revisao,
        "validated": r.validado,
        "released": r.released,
        "validated_at": r.data_validacao.isoformat() if r.data_validacao else None,
        "value": r.valor_resultado,
        "report": r.laudo,
        "observation": r.observacao,
        "values": [
            {"code": v.parameter_code, "name": v.parameter_name, **_value_dict(v)}
            for v in sorted(r.parameter_values.all(), key=lambda v: v.parameter_name)
        ],
    }


def result_values(result):
    """What was entered with a stored result file (the explorer's preview):
    the same row as the Data view; a file uploaded on its own (no exam
    request item) has no exam and no values."""

    return _result_row(result)


SUMMARY_RESULTS = 5
NEW_RESULT_DAYS = 7
OPEN_ITEM_STATES = ("pendente", "agendado", "colhido", "processamento", "recolha_necessaria")


def doctor_summary(patient, entity_id, now=None):
    """What the doctor needs about ONE patient's laboratory inside a
    consultation (lab phase 13) - data only, never an interpretation or a
    diagnosis:

    - pending: the patient's open exam items (any requester), oldest first;
    - recent: the latest RELEASED results (released = made available to the
      requester), each structured value with the previous released value of
      the same parameter and the change - a fixed number of queries.
    """
    from health.models.itempedidoexamemedico import ItemPedidoExameMedico
    from health.models.pedidoexamemedico import PedidoExameMedico

    now = now or timezone.now()
    labels = dict(ItemPedidoExameMedico._meta.get_field("estado_exame").choices)

    pending_qs = (
        ItemPedidoExameMedico.objects
        .filter(PedidoExameMedico.patient_filter(patient, prefix="pedido__"),
                entity_id=entity_id, estado_exame__in=OPEN_ITEM_STATES)
        .select_related("exame", "pedido")
        .order_by("pedido__created_at", "exame__nome")[:20]
    )
    pending = [
        {
            "id": str(i.id),
            "exam": i.exame.nome,
            "state": i.estado_exame,
            "state_label": labels.get(i.estado_exame, i.estado_exame),
            "priority": i.prioridade,
            "requested_at": i.pedido.created_at.isoformat() if i.pedido.created_at else None,
        }
        for i in pending_qs
    ]

    released = current_revision_values(ResultParameterValue.objects.filter(
        result__paciente=patient, entity_id=entity_id,
        result__validado=True, result__released=True, result__na_lixeira=False,
    ), released_only=True)
    newer = ResultadoExameMedico.objects.filter(
        item_pedido_id=OuterRef("item_pedido_id"), numero_revisao__gt=OuterRef("numero_revisao"),
        released=True, na_lixeira=False,
    )
    results = list(
        ResultadoExameMedico.objects
        .filter(paciente=patient, entity_id=entity_id, item_pedido__isnull=False,
                validado=True, released=True, na_lixeira=False)
        .annotate(_superseded=Exists(newer)).filter(_superseded=False)
        .select_related("item_pedido__exame")
        .order_by("-released_at", "-created_at")[:SUMMARY_RESULTS]
    )

    # every released value of the parameters shown, newest first, in ONE query
    shown = {}
    for v in released.filter(result_id__in=[r.id for r in results]):
        shown.setdefault(v.result_id, []).append(v)
    codes = {v.parameter_code for values in shown.values() for v in values}
    series = {}
    for v in (released.filter(parameter_code__in=codes)
              .select_related("result").order_by("parameter_code", "-result__data_resultado", "-result__created_at")):
        series.setdefault(v.parameter_code, []).append(v)

    def previous_of(value):
        history = series.get(value.parameter_code, [])
        index = next((i for i, h in enumerate(history) if h.pk == value.pk), None)
        return history[index + 1] if index is not None and index + 1 < len(history) else None

    def change(current, previous):
        if previous is None or current.value_numeric is None or previous.value_numeric is None:
            return None
        return format((current.value_numeric - previous.value_numeric).normalize(), "f")

    recent = []
    for r in results:
        values = []
        for v in sorted(shown.get(r.id, []), key=lambda v: v.parameter_name):
            prev = previous_of(v)
            values.append({
                "code": v.parameter_code, "name": v.parameter_name, **_value_dict(v),
                "previous": prev.display_value if prev else None,
                "previous_date": (prev.result.data_resultado or prev.result.created_at).isoformat() if prev else None,
                "change": change(v, prev),
            })
        recent.append({
            "id": str(r.id),
            "exam": r.item_pedido.exame.nome,
            "released_at": r.released_at.isoformat() if r.released_at else None,
            "new": bool(r.released_at and r.released_at >= now - timedelta(days=NEW_RESULT_DAYS)),
            "value": r.valor_resultado,
            "values": values,
        })

    return {"pending": pending, "recent": recent}


def comparison(values_queryset, parameter_code):
    """Current vs previous validated value of a parameter (data only - no
    interpretation)."""

    points = evolution(values_queryset, parameter_code)["points"]
    current = points[-1] if points else None
    previous = points[-2] if len(points) > 1 else None
    change = None
    if current and previous:
        try:
            change = format((Decimal(current["value"]) - Decimal(previous["value"])).normalize(), "f")
        except (InvalidOperation, TypeError):
            change = None
    return {"current": current, "previous": previous, "change": change}


# ============================================================
# TURNAROUND TIME
# ============================================================

def turnaround_minutes(collected_at, released_at):
    """TAT = sample collection -> result release (the laboratory's own
    time). Different from the laboratory WAITING time (check-in ->
    collection, exam_request_service.lab_waiting_minutes). None when either
    moment is missing."""
    if not collected_at or not released_at:
        return None
    return max(0, int((released_at - collected_at).total_seconds() // 60))


def format_duration(minutes):
    if minutes is None:
        return "-"
    hours, mins = divmod(int(minutes), 60)
    return f"{hours}h {mins:02d}m" if hours else f"{mins} min"


# ============================================================
# helpers
# ============================================================

def _dec(value):
    return format(value.normalize(), "f") if value is not None else None


def _range_dict(rng):
    if rng is None:
        return None
    return {"low": _dec(rng.low), "high": _dec(rng.high), "label": rng.label}


def _value_dict(v):
    return {
        "value": v.display_value,
        "unit": v.unit,
        "reference": {"low": _dec(v.reference_low), "high": _dec(v.reference_high), "label": v.reference_label},
        "flag": v.flag,
    }


def _result_summary(result):
    if result is None:
        return None
    return {
        "id": str(result.id),
        "revision": result.numero_revisao,
        "validated": result.validado,
        "released": result.released,
    }


# ------------------------------------------------------------------
# PDF of a result (saude/templates/saude/resultadopedidoexamemedico.html):
# the exam, the structured values with their reference and flag (the
# snapshot kept when they were recorded), observation, report and who
# validated / released it. Texts translated in the requester's language.
# ------------------------------------------------------------------

_FLAG_LEVEL = {
    "normal": "normal", "low": "attention", "high": "attention",
    "critical_low": "critical", "critical_high": "critical",
}


def _person_of_user(user):
    person = getattr(user, "person", None) if user else None
    return (person.full_name if person else None) or (user.username if user else None)


def pdf_context(request, resultado):
    from django_resaas.saas.core.utils.translate import Translate
    from health.services.document_signer import signer_role, with_category

    t = lambda text: Translate.tdc(request, text) if text else ""  # noqa: E731
    item = resultado.item_pedido
    pedido = item.pedido if item else None
    requester = pedido.consulta.employee.person.full_name if pedido and pedido.consulta_id and pedido.consulta.employee_id else None

    values = []
    for v in resultado.parameter_values.all():
        low, high = _dec(v.reference_low), _dec(v.reference_high)
        reference = v.reference_label or (f"{low} – {high}" if low is not None and high is not None
                                          else f"≥ {low}" if low is not None else f"≤ {high}" if high is not None else "")
        values.append({
            "name": t(v.parameter_name),
            "value": t(v.display_value) if v.value_boolean is not None else v.display_value,
            "unit": v.unit or "",
            "reference": reference,
            "flag": t(v.get_flag_display()) if v.flag else "",
            "level": _FLAG_LEVEL.get(v.flag, "none"),
        })

    return {
        "resultado": resultado,
        "paciente": resultado.paciente,
        "exam": item.exame.nome if item else resultado.nome,
        "requester": requester,
        "values": values,
        "validated_by": with_category(resultado, _person_of_user(resultado.validado_por), user=resultado.validado_por) if resultado.validado_por_id else None,
        "signer_role": signer_role(request, resultado, fallback=t("Validated by"), user=resultado.validado_por) if resultado.validado_por_id else t("Validated by"),
        "labels": {key: t(text) for key, text in {
            "title": "Exam result",
            "name": "Patient name", "nid": "Patient NID", "contact": "Contact",
            "exam": "Exam", "requested_by": "Requested by", "collected": "Collected",
            "result_date": "Result", "validated": "Validated", "revision": "Revision",
            "parameter": "Parameter", "value": "Value", "unit": "Unit", "reference": "Reference",
            "flag": "Flag", "result": "Result", "observation": "Observation", "report": "Report",
            "validated_by": "Validated by", "not_validated": "Not validated",
            "amended": "This result replaces an earlier revision.",
        }.items()},
    }
