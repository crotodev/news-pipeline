"""Bounded direct aggregates over the canonical filtered article relation.

Every dataset response runs in one repeatable-read snapshot; no cache or rollup
can silently reuse a different grain. Only aggregate rows leave PostgreSQL.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select, func, case, literal, and_, true
from sqlalchemy.dialects.postgresql import JSONB
from app.api.problems import Problem
from app.schemas.analytics import AnalyticsQuery
from app.schemas.queries import ArticleFilters
from app.queries.articles import filtered_rows, dataset_state, set_query_timeout
from app.queries.catalog import LEXICAL_POLICY, STOPWORDS
DIMENSIONS = {'source': 'source', 'category': 'category_label', 'sentiment': 'sentiment_label'}
CLOCKS = {'scraped': 'scraped_at', 'published': 'published_at', 'received': 'received_at'}

def _measure(rows, spec):
    count = func.count()
    eligible = literal(True)
    numerator = count
    inferred = case((rows.c.attempt_outcome.is_not(None), rows.c.attempt_inferred_at), else_=rows.c.inferred_at) if spec.filters.grain == 'receipt' else rows.c.inferred_at
    latency = func.extract('epoch', rows.c.scraped_at - rows.c.published_at if spec.metric == 'publication_delay' else inferred - rows.c.received_at)
    if spec.metric == 'error_proportion':
        numerator = func.count().filter(rows.c.has_error.is_(True))
    elif spec.metric in {'sentiment_proportion', 'category_proportion'}:
        column = rows.c['sentiment_label' if spec.metric == 'sentiment_proportion' else 'category_label']
        eligible = column.is_not(None)
        numerator = func.count().filter(column == spec.label)
    elif spec.metric == 'field_completeness':
        column = rows.c[spec.field]
        present = column.is_not(None)
        if spec.field in {'title', 'author', 'summary', 'source', 'sentiment_label', 'category_label'}:
            present = and_(present, func.length(func.trim(column)) > 0)
        numerator = func.count().filter(present)
    elif spec.metric in {'latency_distribution', 'publication_delay'}:
        eligible = and_(latency.is_not(None), latency >= 0)
    denominator = func.count().filter(eligible)
    columns = [count.label('sample_count'), denominator.label('eligible_count'), numerator.label('numerator')]
    if spec.metric in {'latency_distribution', 'publication_delay'}:
        columns += [func.min(latency).filter(eligible).label('min'), func.percentile_cont(0.5).within_group(latency).filter(eligible).label('p50'), func.percentile_cont(0.95).within_group(latency).filter(eligible).label('p95'), func.max(latency).filter(eligible).label('max')]
    return columns

def _time_bucket(rows, spec):
    """Timezone changes labels only; fixed UTC buckets never overlap under DST."""
    clock = rows.c[CLOCKS[spec.filters.time_basis]]
    return func.date_trunc(spec.bucket, clock, "UTC")


def aggregate_statement(spec: AnalyticsQuery, window):
    rows = filtered_rows(spec.filters, window).subquery('filtered')
    columns = _measure(rows, spec)
    group = None
    if spec.dimension in DIMENSIONS:
        group = rows.c[DIMENSIONS[spec.dimension]]
    elif spec.dimension == 'time':
        group = _time_bucket(rows, spec)
    statement = select(*([group.label('key')] if group is not None else []) + columns).select_from(rows)
    if group is not None:
        statement = statement.group_by(group)
        statement = statement.order_by(group.asc()) if spec.dimension == 'time' else statement.order_by(func.count().desc(), group.asc().nulls_last())
    return statement.limit(401 if spec.dimension == 'time' else spec.top_n + 1)

def _filters(spec, window, extra=()):
    values = spec.filters.model_dump(by_alias=True)
    values.update({'from': window[0], 'to': window[1], 'cohort': [*values['cohort'], *extra]})
    try:
        return ArticleFilters.model_validate(values)
    except ValueError:
        raise Problem(422, 'cohort_limit', 'Exact drilldown exceeds cohort limits') from None

def _point(row, spec, *, key=None, drilldown=None):
    sample, eligible, numerator = (row['sample_count'], row['eligible_count'], row['numerator'])
    state = 'ok'
    value = float(sample)
    if spec.operator == 'proportion':
        value = numerator / eligible if eligible else None
        if not eligible:
            state = 'insufficient_data'
    elif spec.metric in {'latency_distribution', 'publication_delay'}:
        value = float(row['p50']) if row['p50'] is not None else None
        if not eligible:
            state = 'insufficient_data'
    result = dict(key=key, value=value, state=state, sample_count=sample, eligible_count=eligible, numerator=numerator, drilldown=drilldown)
    if spec.metric in {'latency_distribution', 'publication_delay'}:
        result['distribution'] = {k: float(row[k]) if row[k] is not None else None for k in ('min', 'p50', 'p95', 'max')}
    return result

async def _ordinary(session, spec, window):
    grouped = (await session.execute(aggregate_statement(spec, window))).mappings().all()
    points = []
    if spec.dimension == 'none':
        return [_point(grouped[0], spec, drilldown=_filters(spec, window))]
    if spec.dimension == 'time':
        if len(grouped) > 400:
            raise Problem(422, 'bucket_limit', 'Time grouping exceeds 400 buckets')
        for row in grouped:
            start = row['key'].astimezone(timezone.utc)
            end = start + timedelta(hours=1 if spec.bucket == 'hour' else 24)
            bounds = (max(start, window[0]), min(end, window[1]))
            point = _point(
                row, spec, key=start.astimezone(ZoneInfo(spec.timezone)).isoformat(),
                drilldown=_filters(spec, bounds),
            )
            points.append({**point, "bucket_start": start, "bucket_end": end})
        return points
    top = grouped[:spec.top_n]
    field = DIMENSIONS[spec.dimension]
    for row in top:
        key = row['key']
        points.append(_point(row, spec, key=key, drilldown=_filters(spec, window, [dict(kind='labels', field=field, values=[] if key is None else [key], include_null=key is None)])))
    if len(grouped) > spec.top_n:
        extra = dict(kind='labels', field=field, operator='not_in', values=[r['key'] for r in top if r['key'] is not None], include_null=not any((r['key'] is None for r in top)))
        filters = _filters(spec, window, [extra])
        other = spec.model_copy(update={'dimension': 'none', 'filters': filters})
        row = (await session.execute(aggregate_statement(other, window))).mappings().one()
        points.append({**_point(row, spec, key='Other', drilldown=filters), 'is_other': True})
    return points

async def _confidence(session, spec, window):
    """Bin comparisons share exact bounds with drilldowns, avoiding floor rounding."""
    rows = filtered_rows(spec.filters, window).subquery('filtered_confidence')
    kind = 'sentiment' if spec.field == 'sentiment_score' else 'topic'
    version = rows.c.model_version_ids[kind].as_string()
    score = rows.c[spec.field]
    bin_id = case((score.is_(None), -1), *((score < index / spec.bins, index - 1) for index in range(1, spec.bins)), else_=spec.bins - 1)
    statement = select(version.label('version'), bin_id.label('bin'), func.count().label('count')).select_from(rows).group_by(version, bin_id).order_by(version.asc().nulls_last(), bin_id).limit(20 * (spec.bins + 1) + 1)
    result = (await session.execute(statement)).mappings().all()
    versions = sorted({r['version'] for r in result}, key=lambda v: (v is None, v or ''))
    if len(versions) > 20 or len(result) > 20 * (spec.bins + 1):
        raise Problem(422, 'model_cohort_limit', 'Confidence query exceeds 20 model-version cohorts')
    points = []
    for version in versions:
        counts = {r['bin']: r['count'] for r in result if r['version'] == version}
        for index in [*range(spec.bins), *([-1] if -1 in counts else [])]:
            missing = index == -1
            lower, upper = (None, None) if missing else (index / spec.bins, (index + 1) / spec.bins)
            extra = [dict(kind='model_version', model_kind=kind, version=version), dict(kind='confidence', field=spec.field, missing=True) if missing else dict(kind='confidence', field=spec.field, lower=lower, upper=upper, upper_inclusive=index == spec.bins - 1)]
            count = counts.get(index, 0)
            points.append(dict(key='missing' if missing else f'{lower:g}–{upper:g}', value=count, state='ok', sample_count=count, eligible_count=0 if missing else count, numerator=count, model_version_ids={kind: version}, bin_lower=lower, bin_upper=upper, bin_upper_inclusive=not missing and index == spec.bins - 1, drilldown=_filters(spec, window, extra)))
    return points

async def _lexical(session, spec, window, total):
    """Tokenize bounded title prefixes and count each grain row once per term."""
    if total > 10000:
        raise Problem(422, 'lexical_limit', 'Lexical queries allow at most 10000 filtered rows')
    rows = filtered_rows(spec.filters, window).subquery('filtered_lexical')
    clean = func.regexp_replace(func.translate(func.left(rows.c.title, 512), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '[^a-z]', ' ', 'g')
    tokens = func.regexp_split_to_table(clean, ' +').table_valued('term', joins_implicitly=True).render_derived(name='tokens')
    term = tokens.c.term
    statement = select(term.label('key'), func.count(func.distinct(rows.c.id)).label('count')).select_from(rows.join(tokens, true())).where(func.length(term).between(2, 32), term.not_in(STOPWORDS)).group_by(term).order_by(func.count(func.distinct(rows.c.id)).desc(), term.asc()).limit(spec.top_n)
    result = (await session.execute(statement)).mappings().all()
    return [dict(key=r['key'], value=r['count'], state='ok', sample_count=r['count'], eligible_count=total, numerator=r['count'], drilldown=None, drilldown_supported=False) for r in result]

async def _versions(session, spec, windows):
    """Return actual distinct values, never selectors or a representative row."""
    versions = set()
    for _, window in windows:
        rows = filtered_rows(spec.filters, window).subquery('version_rows')
        obj = case((func.jsonb_typeof(rows.c.model_version_ids) == 'object', rows.c.model_version_ids), else_=literal({}, type_=JSONB))
        pairs = func.jsonb_each_text(obj).table_valued('key', 'value')
        statement = select(pairs.c.value).select_from(rows.join(pairs, true())).where(rows.c.model_version_ids.is_not(None), pairs.c.value.is_not(None)).distinct().order_by(pairs.c.value).limit(101)
        values = (await session.execute(statement)).scalars().all()
        versions.update(values)
        if len(values) > 100 or len(versions) > 100:
            raise Problem(422, 'model_version_limit', 'Selected data exceeds 100 model versions; narrow filters')
    return sorted(versions)

async def query_analytics(session, spec, settings, *, shared_snapshot=False):
    """A fresh dataset session keeps metadata and all periods in one snapshot."""
    now = datetime.now(timezone.utc)
    try:
        windows = spec.windows(now)
    except ValueError:
        raise Problem(422, "query_window", "Invalid analytical time window") from None
    if not shared_snapshot:
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    await session.execute(select(func.set_config("transaction_read_only", "on", True)))
    try:
        async with asyncio.timeout(settings.analytics_timeout_ms / 1000):
            statement_timeout = settings.analytics_timeout_ms
            if spec.filters.q:
                statement_timeout = min(statement_timeout, settings.fulltext_timeout_ms)
            await set_query_timeout(session, statement_timeout)
            watermark, observed, coverage, warnings = await dataset_state(session)
            versions = await _versions(session, spec, windows)
            periods, totals = [], []
            for name, window in windows:
                summary_spec = spec.model_copy(update={"dimension": "none"})
                summary = (
                    await session.execute(aggregate_statement(summary_spec, window))
                ).mappings().one()
                total = summary["sample_count"]
                if spec.metric == "confidence_histogram":
                    points = await _confidence(session, spec, window)
                    eligible = sum(p["eligible_count"] for p in points)
                    kind = "sentiment" if spec.field == "sentiment_score" else "topic"
                    unknown = any(p["model_version_ids"][kind] is None for p in points)
                    if unknown and "model_version_unknown" not in warnings:
                        warnings.append("model_version_unknown")
                elif spec.metric == "lexical_terms":
                    points = await _lexical(session, spec, window, total)
                    eligible = total
                else:
                    if spec.dimension == "none":
                        points = [_point(summary, spec, drilldown=_filters(spec, window))]
                    else:
                        points = await _ordinary(session, spec, window)
                    eligible = summary["eligible_count"]
                period_coverage = {
                    **coverage,
                    "window": {"from": window[0], "to": window[1], "time_basis": spec.filters.time_basis},
                }
                state = "ok" if total else "insufficient_history" if name == "prior" else "insufficient_data"
                if total and not eligible:
                    state = "insufficient_data"
                periods.append(dict(
                    period=name, **{"from": window[0]}, to=window[1], state=state,
                    sample_count=total, eligible_count=eligible, points=points,
                    coverage=period_coverage,
                ))
                total_value = None
                if spec.metric not in {"confidence_histogram", "lexical_terms"}:
                    total_value = _point(summary, summary_spec)["value"]
                totals.append(total_value)
            comparison = None
            if len(periods) == 2:
                current, prior = totals
                if periods[1]["sample_count"] == 0:
                    comparison = {"state": "insufficient_history"}
                elif current is None or prior is None:
                    comparison = {"state": "unsupported"}
                else:
                    comparison = dict(
                        state="ok" if prior else "zero_denominator",
                        absolute_change=current - prior,
                        relative_change=(current - prior) / prior if prior else None,
                    )
            return dict(
                spec=spec, as_of=now, observed_at=observed, watermark=watermark,
                watermark_scope="database",
                coverage={
                    **coverage,
                    "window": {
                        "from": windows[0][1][0], "to": windows[0][1][1],
                        "time_basis": spec.filters.time_basis,
                    },
                },
                warnings=warnings, selected_model_versions=versions, periods=periods,
                comparison=comparison,
                lexical_policy=LEXICAL_POLICY if spec.metric == "lexical_terms" else None,
            )
    except TimeoutError:
        raise Problem(503, "analytics_timeout", "Analytical query unavailable; narrow the window") from None
