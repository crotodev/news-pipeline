"""Parameterized PostgreSQL article read models with bounded keyset pages."""

import hashlib
from datetime import datetime, timezone
from sqlalchemy import and_, or_, select, func, literal, true, exists, cast, case, Text
from sqlalchemy.dialects.postgresql import JSONB, REGCONFIG
from app.domain.llm_analysis import (
    LLM_FIELD_BYTE_LIMITS, LlmAnalysisDetail, LlmAnalysisEvidence, read_llm_analysis,
)
from app.models import articles as t
from app.schemas.queries import ArticleFilters, ArticlePage
from app.queries.cursors import CursorCodec, InvalidCursor


def _json_array(column):
    return func.coalesce(column, literal([], type_=JSONB))


def article_rows(grain: str, *, body: bool = False):
    """One row per immutable grain ID; no join can multiply a page row.

    Receipt scrape clocks belong to the linked observation; missing clocks stay
    null. Latest/revision grains expose their canonical revision source clock.
    """
    rev = t.article_revisions
    obs = t.article_observations
    result = t.inference_results
    receipt = t.ingest_receipts
    if grain == "latest_article":
        base = (
            t.article_latest.join(rev, t.article_latest.c.revision_id == rev.c.id)
            # The non-null foreign key guarantees one observation. An outer join lets
            # PostgreSQL omit its scan for aggregates that use only revision fields.
            .outerjoin(obs, t.article_latest.c.observation_id == obs.c.event_id)
            .outerjoin(result, t.article_latest.c.result_id == result.c.id)
        )
        key = t.article_latest.c.url_hash
        received = obs.c.received_at
        receipt_id = obs.c.raw_receipt_id
        origin = rev.c.origin
    else:
        if grain == "revision":
            observation = (
                select(obs)
                .where(obs.c.revision_id == rev.c.id)
                .order_by(
                    obs.c.ordering_key[0].as_string().desc(),
                    obs.c.ordering_key[1].as_string().desc(),
                    obs.c.ordering_key[2].as_string().desc(),
                    obs.c.ordering_key[3].as_integer().desc(),
                    obs.c.ordering_key[4].as_integer().desc(),
                    obs.c.ordering_key[5].as_string().desc(),
                    obs.c.event_id.desc(),
                )
                .limit(1)
                .lateral("observation")
            )
            obs = observation
            base = rev.outerjoin(obs, true())
            key = rev.c.id
            received = obs.c.received_at
            receipt_id = obs.c.raw_receipt_id
            origin = rev.c.origin
        elif grain == "receipt":
            base = receipt.outerjoin(rev, receipt.c.revision_id == rev.c.id).outerjoin(
                obs, receipt.c.observation_id == obs.c.event_id
            )
            key = receipt.c.id
            received = receipt.c.received_at
            receipt_id = receipt.c.id
            origin = receipt.c.origin
        else:
            raise ValueError("Unsupported grain")
        chosen = (
            select(result)
            .where(result.c.revision_id == rev.c.id)
            .order_by(
                result.c.result_order[0].as_integer().desc(),
                result.c.result_order[1].as_string().desc(),
                result.c.result_order[2].as_string().desc(),
                result.c.id.desc(),
            )
            .limit(1)
            .lateral("chosen_result")
        )
        # A receipt's enriched attempt refers to its own processing result.
        # Raw/import receipts and revision rows expose the canonical revision result.
        if grain == "receipt":
            attempt = t.inference_attempts
            base = base.outerjoin(attempt, attempt.c.id == receipt.c.id).outerjoin(
                t.quarantine_records, t.quarantine_records.c.receipt_id == receipt.c.id
            )
            chosen = (
                select(result)
                .where(
                    or_(
                        and_(attempt.c.processing_id.is_not(None), result.c.id == attempt.c.processing_id),
                        and_(attempt.c.processing_id.is_(None), result.c.revision_id == rev.c.id),
                    )
                )
                .order_by(
                    result.c.result_order[0].as_integer().desc(),
                    result.c.result_order[1].as_string().desc(),
                    result.c.result_order[2].as_string().desc(),
                    result.c.id.desc(),
                )
                .limit(1)
                .lateral("chosen_result")
            )
        base = base.outerjoin(chosen, true())
        result = chosen
    flags = (
        _json_array(rev.c.provenance["quality_flags"])
        .op("||")(_json_array(obs.c.quality_flags))
        .op("||")(_json_array(result.c.provenance["quality_flags"]))
    )
    has_error = func.coalesce(result.c.errors, literal({}, type_=JSONB)) != literal({}, type_=JSONB)
    transport = literal(None, type_=JSONB)
    provenance = rev.c.provenance
    receipt_status = literal("not_applicable")
    attempt_outcome = literal(None)
    attempt_inferred_at = literal(None)
    result_selection = literal("canonical_revision_result")
    if grain == "receipt":
        quarantine = t.quarantine_records
        flags = flags.op("||")(_json_array(attempt.c.quality_flags))
        flags = flags.op("||")(
            case(
                (quarantine.c.receipt_id.is_not(None), literal(["quarantined_receipt"], type_=JSONB)),
                else_=literal([], type_=JSONB),
            )
        )
        has_error = or_(
            has_error,
            quarantine.c.receipt_id.is_not(None),
            func.coalesce(attempt.c.outcome.in_(["partial", "failed"]), False),
        )
        receipt_status = case(
            (quarantine.c.receipt_id.is_not(None), "quarantined"), (rev.c.id.is_(None), "unresolved"), else_="linked"
        )
        transport = func.jsonb_build_object(
            "cluster_generation",
            receipt.c.cluster_generation,
            "topic",
            receipt.c.topic,
            "partition",
            receipt.c.partition,
            "offset",
            receipt.c.offset,
            "kafka_timestamp",
            receipt.c.kafka_timestamp,
        )
        transport = case((receipt.c.cluster_generation.is_(None), literal(None,type_=JSONB)),else_=transport)
        legacy_evidence = receipt.c.import_provenance['pre_0007_receipt']
        provenance = case((legacy_evidence.is_not(None),
            func.coalesce(provenance, literal({}, type_=JSONB)).op('||')(
                func.jsonb_build_object('pre_0007_receipt', legacy_evidence))), else_=provenance)
        flags = flags.op("||")(case((receipt.c.payload_expired_at.is_not(None),literal(["payload_expired"],type_=JSONB)),else_=literal([],type_=JSONB)))
        attempt_outcome = attempt.c.outcome
        attempt_inferred_at = attempt.c.inferred_at
        result_selection = case(
            (attempt.c.processing_id.is_not(None), "canonical_processing_result"), else_="canonical_revision_result"
        )
        flags = flags.op("||")(
            case((rev.c.id.is_(None), literal(["unresolved_receipt"], type_=JSONB)), else_=literal([], type_=JSONB))
        )
    scraped = obs.c.scraped_at if grain == "receipt" else rev.c.scraped_at
    columns = [
        (literal(grain + ":") + key).label("id"),
        rev.c.id.label("revision_id"),
        rev.c.url_hash,
        obs.c.event_id.label("observation_id"),
        receipt_id.label("receipt_id"),
        result.c.id.label("result_id"),
        rev.c.title,
        rev.c.author,
        rev.c.summary,
        rev.c.url,
        rev.c.source,
        rev.c.published_at,
        scraped.label("scraped_at"),
        received.label("received_at"),
        origin.label("origin"),
        result.c.sentiment_label,
        result.c.sentiment_score,
        result.c.category_label,
        result.c.category_score,
        result.c.model_version_ids,
        result.c.inferred_at.label("inferred_at"),
        has_error.label("has_error"),
        transport.label("transport"),
        receipt_status.label("receipt_status"),
        attempt_outcome.label("attempt_outcome"),
        attempt_inferred_at.label("attempt_inferred_at"),
        result_selection.label("result_selection"),
        flags.label("quality_flags"),
        provenance.label("provenance"),
        result.c.provenance.label("inference_provenance"),
        rev.c.search_vector,
    ]
    if body:
        columns.extend((
            rev.c.text,
            result.c.result_order.label("_result_order"),
            result.c.input_event_id.label("_result_input_event"),
        ))
    statement = select(*columns).select_from(base)
    if grain == "receipt":
        statement = statement.where(receipt.c.origin.in_(["raw", "enriched", "import"]))
    return statement


def filtered_rows(filters: ArticleFilters, window):
    """A reusable SQL relation for charts/jobs; all filter values are bound."""
    rows = article_rows(filters.grain).subquery("articles")
    clock = rows.c[
        {"scraped": "scraped_at", "published": "published_at", "received": "received_at"}[filters.time_basis]
    ]
    predicates = [clock >= window[0], clock < window[1]]
    for field, values in (
        ("source", filters.sources),
        ("category_label", filters.category_labels),
        ("sentiment_label", filters.sentiment_labels),
    ):
        if values:
            predicates.append(rows.c[field].in_(values))
    for field in ("sentiment_score", "category_score"):
        lower, upper = getattr(filters, field + "_min"), getattr(filters, field + "_max")
        if lower is not None:
            predicates.append(rows.c[field] >= lower)
        if upper is not None:
            predicates.append(rows.c[field] <= upper)
    if filters.has_error is not None:
        predicates.append(rows.c.has_error == filters.has_error)
    if filters.quality_flags:
        predicates.append(or_(*(rows.c.quality_flags.contains([flag]) for flag in filters.quality_flags)))
    if filters.model_version_ids:
        versions = func.jsonb_each_text(
            case(
                (func.jsonb_typeof(rows.c.model_version_ids) == "object", rows.c.model_version_ids),
                else_=literal({}, type_=JSONB),
            )
        ).table_valued("key", "value")
        predicates.append(
            exists(select(1).select_from(versions).where(versions.c.value.in_(filters.model_version_ids)))
        )
    for cohort in filters.cohort:
        if cohort.kind == "labels":
            column = rows.c[cohort.field]
            member = column.in_(cohort.values) if cohort.operator == "in" else column.not_in(cohort.values)
            predicates.append(or_(column.is_(None), member) if cohort.include_null else and_(column.is_not(None), member))
        elif cohort.kind == "confidence":
            column = rows.c[cohort.field]
            predicates.append(column.is_(None) if cohort.missing else and_(
                column >= cohort.lower, column <= cohort.upper if cohort.upper_inclusive else column < cohort.upper))
        elif cohort.kind == "quality_rule":
            from app.domain.quality import quality_predicate
            from app.api.problems import Problem
            try:
                predicates.append(quality_predicate(rows, cohort.rule, filters.grain, cohort.version))
            except ValueError:
                raise Problem(422, "quality_grain", "Quality rule is unavailable for the selected grain") from None
        else:
            column = rows.c.model_version_ids[cohort.model_kind].as_string()
            predicates.append(column.is_(None) if cohort.version is None else column == cohort.version)
    if filters.q:
        predicates.append(
            rows.c.search_vector.op("@@")(func.websearch_to_tsquery(cast(literal("simple"), REGCONFIG), filters.q))
        )
    return select(rows).where(*predicates)


async def set_query_timeout(session, milliseconds: int):
    # SET LOCAL via bound set_config; never interpolate a query value into SQL.
    await session.execute(select(func.set_config("statement_timeout", str(milliseconds), True)))


async def dataset_state(session):
    tables = (t.ingest_receipts, t.article_revisions, t.article_latest, t.inference_results, t.consumer_coverage, t.import_manifests)
    state = (
        await session.execute(
            select(
                *(select(func.max(table.c.updated_at)).scalar_subquery().label(table.name) for table in tables),
                cast(func.pg_current_snapshot(), Text).label("snapshot"),
            )
        )
    ).one()
    values = state[:-1]
    # Transaction visibility detects a late commit even when its updated_at is
    # older than another row's maximum. Read-only page transactions consume no
    # transaction IDs. Unrelated database writes can conservatively request refresh.
    watermark = hashlib.sha256(
        (state[-1] + "|" + "|".join(value.isoformat() if value else "" for value in values)).encode()
    ).hexdigest()
    observed = max((value for value in values if value is not None), default=None)
    partitions = (
        (
            await session.execute(
                select(t.consumer_coverage)
                .order_by(
                    t.consumer_coverage.c.group_name,
                    t.consumer_coverage.c.cluster_generation,
                    t.consumer_coverage.c.topic,
                    t.consumer_coverage.c.partition,
                )
                .limit(201)
            )
        )
        .mappings()
        .all()
    )
    statuses = {row["status"] for row in partitions}
    status = (
        "unknown"
        if not partitions
        else "complete" if statuses == {"complete"} and len(partitions) <= 200 else "incomplete"
    )
    coverage = {
        "status": status,
        "partitions": [dict(row) for row in partitions[:200]],
        "truncated": len(partitions) > 200,
        "provenance": "partial",
        "receipt_links": "unresolved_legacy_receipts_may_remain",
    }
    imports = (await session.execute(select(t.import_manifests.c.id,t.import_manifests.c.status,t.import_manifests.c.coverage)
        .order_by(t.import_manifests.c.id).limit(201))).mappings().all()
    expired = (await session.execute(select(func.min(t.ingest_receipts.c.received_at),func.max(t.ingest_receipts.c.received_at))
        .where(t.ingest_receipts.c.payload_expired_at.is_not(None)))).one()
    coverage["imports"] = [dict(row) for row in imports[:200]]
    coverage["imports_truncated"] = len(imports)>200
    coverage["retention"] = {"raw_payload_earliest_expired":expired[0],"raw_payload_latest_expired":expired[1],
        "article_rows":"retained","article_bodies":"retained","aggregate_semantics":"snapshot_counts_only"}
    warnings = ["provenance_incomplete"]
    if expired[0] is not None:warnings.append("raw_payload_expired_replay_unavailable")
    if any(row["status"]!="completed" or row["coverage"].get("partial",True) for row in imports) or len(imports)>200:
        warnings.append("import_coverage_partial")
    if status != "complete":
        warnings.append("coverage_" + status)
    return watermark, observed, coverage, warnings


def _last_predicate(rows, sort, last):
    descending = sort.startswith("-")
    column = rows.c[sort.lstrip("-")]
    value, ident = last
    if value is not None and sort.lstrip("-") in ("scraped_at", "published_at", "received_at"):
        value = datetime.fromisoformat(value)
    id_condition = rows.c.id < ident if descending else rows.c.id > ident
    if value is None:
        return and_(column.is_(None), id_condition)
    comparison = column < value if descending else column > value
    return or_(comparison, column.is_(None), and_(column == value, id_condition))


def public_row(row):
    # Never expose TSVECTOR, unbounded receipt payloads or article bodies in lists.
    value = {key: val for key, val in row.items() if key not in {"search_vector", "inferred_at"}}
    value["quality_flags"] = sorted(set(value["quality_flags"]))
    return value


async def query_articles(
    session,
    filters: ArticleFilters,
    page: ArticlePage,
    codec: CursorCodec,
    settings,
    *,
    scope: tuple[str, str] | None = None,
):
    now = datetime.now(timezone.utc)
    digest = hashlib.sha256((filters.canonical_json() + repr(scope)).encode()).hexdigest()
    state = codec.decode(page.cursor, filter_hash=digest, sort=page.sort) if page.cursor else None
    try:
        window = tuple(datetime.fromisoformat(value) for value in state["window"]) if state else filters.window(now)
    except (ValueError, TypeError):
        raise InvalidCursor("Invalid query window") from None
    await set_query_timeout(session, settings.fulltext_timeout_ms if filters.q else settings.article_timeout_ms)
    watermark, observed, coverage, warnings = await dataset_state(session)
    statement = filtered_rows(filters, window)
    if scope:
        field, value = scope
        statement = statement.where(statement.selected_columns[field] == value)
    rows = statement.subquery("filtered")
    statement = select(rows)
    if state:
        try:
            statement = statement.where(_last_predicate(rows, page.sort, state["last"]))
        except (ValueError, TypeError, OverflowError):
            raise InvalidCursor("Invalid cursor ordering value") from None
    descending = page.sort.startswith("-")
    column = rows.c[page.sort.lstrip("-")]
    statement = statement.order_by(
        (column.desc() if descending else column.asc()).nulls_last(),
        rows.c.id.desc() if descending else rows.c.id.asc(),
    ).limit(page.limit + 1)
    result = (await session.execute(statement)).mappings().all()
    more = len(result) > page.limit
    result = result[: page.limit]
    cursor = None
    if more:
        last = result[-1]
        value = last[page.sort.lstrip("-")]
        cursor = codec.encode(
            filter_hash=digest,
            sort=page.sort,
            last=[value.isoformat() if isinstance(value, datetime) else value, last["id"]],
            watermark=watermark,
            window=[value.isoformat() for value in window],
        )
    refresh = bool(state and state["watermark"] != watermark)
    if refresh:
        warnings.append("dataset_changed")
    coverage["window"] = {"from": window[0], "to": window[1], "time_basis": filters.time_basis}
    return dict(
        items=[public_row(row) for row in result],
        next_cursor=cursor,
        refresh_required=refresh,
        watermark=watermark,
        as_of=now,
        observed_at=observed,
        coverage=coverage,
        warnings=warnings,
        watermark_scope="database",
        count={"type": "unavailable", "value": None},
    )


def _analysis_receipt_id(rows, grain: str):
    receipt, attempt = t.ingest_receipts, t.inference_attempts
    matching = (
        select(receipt.c.id)
        .select_from(receipt.join(attempt, attempt.c.id == receipt.c.id))
        .where(
            attempt.c.processing_id == rows.c.result_id,
            receipt.c.revision_id == rows.c.revision_id,
            receipt.c.origin.in_(["enriched", "import"]),
        )
        .correlate(rows)
    )
    if grain == "receipt":
        return matching.where(receipt.c.id == rows.c.receipt_id).scalar_subquery()

    pin = rows.c.inference_provenance["result_receipt_id"].astext
    # The retained candidate must describe the exact winning payload. Historical
    # rows have no pin, so equivalent but ambiguous receipt identities stay unknown.
    candidates = matching.where(
        attempt.c.result_order == rows.c._result_order,
        receipt.c.payload_hash == rows.c._result_order[2].astext,
        or_(rows.c._result_input_event.is_(None), receipt.c.observation_id == rows.c._result_input_event),
        or_(pin.is_(None), receipt.c.id == pin),
    ).limit(2).subquery("matching_analysis_receipts")
    return select(func.min(candidates.c.id)).having(func.count() == 1).scalar_subquery()


def _with_llm_evidence(statement, grain: str):
    rows = statement.subquery("selected_article")
    receipt = t.ingest_receipts.alias("analysis_evidence")
    columns = [
        receipt.c.id.label("_analysis_receipt_id"),
        receipt.c.origin.label("_analysis_origin"),
        receipt.c.payload_expired_at.label("_analysis_expired_at"),
    ]
    oversized = []
    for name, limit in LLM_FIELD_BYTE_LIMITS.items():
        value = receipt.c.payload_json[name]
        kind = func.jsonb_typeof(value)
        supported = kind == "string"
        if name == "llm_analysis":
            # Historical archive jobs decoded the streamer's JSON string.
            # Read the stored JSON text even for values failing the analysis schema.
            supported = or_(supported, and_(
                receipt.c.origin == "import", kind.in_(["object", "array", "number", "boolean"]),
            ))
        size = func.octet_length(value.astext)
        columns.extend((
            kind.label(f"_{name}_kind"),
            case((and_(supported, size <= limit), value.astext)).label(f"_{name}_value"),
        ))
        oversized.append(and_(supported, size > limit))
    columns.append(or_(*oversized).label("_analysis_oversized"))
    return select(rows, *columns).select_from(
        rows.outerjoin(receipt, receipt.c.id == _analysis_receipt_id(rows, grain))
    )


def _llm_detail(row) -> LlmAnalysisDetail:
    receipt_id = row["_analysis_receipt_id"]
    if receipt_id is None:
        return LlmAnalysisDetail(status="unavailable")
    evidence = LlmAnalysisEvidence(
        receipt_id=receipt_id, origin=row["_analysis_origin"], revision_id=row["revision_id"],
        processing_id=row["result_id"],
    )
    if row["_analysis_expired_at"] is not None:
        return LlmAnalysisDetail(status="expired", evidence=evidence)
    fields = {}
    for field in LLM_FIELD_BYTE_LIMITS:
        kind = row[f"_{field}_kind"]
        if kind is not None:
            value = row[f"_{field}_value"]
            # False is a type mismatch marker for values the bounded SQL read
            # does not forward. Missing and explicit JSON null remain distinct.
            fields[field] = None if kind == "null" else value if value is not None else False
    analysis = read_llm_analysis(fields, oversized=bool(row["_analysis_oversized"]))
    return analysis.model_copy(update={"evidence": evidence})


async def article_detail(session, ident: str, settings, *, body: bool = True):
    try:
        grain, key = ident.split(":", 1)
        if grain not in ("latest_article", "revision", "receipt") or not key or len(key) > 256:
            return None
    except ValueError:
        return None
    await set_query_timeout(session, settings.article_timeout_ms)
    rows = article_rows(grain, body=body).subquery("detail")
    statement = select(rows).where(rows.c.id == ident).limit(1)
    if body:
        statement = _with_llm_evidence(statement, grain)
    result = (await session.execute(statement)).mappings().one_or_none()
    if result is None:
        return None
    item = public_row({key: value for key, value in result.items() if not key.startswith("_")})
    if body:
        item["llm_analysis"] = _llm_detail(result)
    return item
