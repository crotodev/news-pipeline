"""Bounded, allowlisted observations for the deterministic alert state machine."""

import asyncio
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import cast, func, select

from app.alerts.state import CADENCE_SECONDS, Reading, State, transition
from app.api.problems import Problem
from app.models.access import source_settings
from app.models.articles import article_observations, article_revisions, ingest_receipts
from app.models.operations import pipeline_events
from app.queries.aggregates import query_analytics
from app.queries.articles import set_query_timeout
from app.queries.catalog import catalog
from app.queries.prometheus import read_metrics
from app.schemas.alerts import AnalyticsSignal, Evaluation, Evidence, SourceSchedule

OPERATIONAL = {
    "spark_backlog": ("Completed Spark input offsets behind the raw topic end", "records", "spark"),
    "analytics_lag": ("Durable analytics consumer offsets behind all configured topic ends", "records", "analytics"),
    "model_latency": ("Model API health probe latency", "milliseconds", "model_api"),
    "model_availability": ("Model API health probe outcome", "availability", "model_api"),
    "source_freshness": ("Age of the latest observed original delivery or new acknowledged delivery", "seconds", "sources"),
}


def analytics_metrics():
    return [metric for metric in catalog()["metrics"] if metric["operator"] in {"count", "proportion"}]


def expected_at(schedule, now):
    if schedule.paused:
        return False
    if not schedule.intervals:
        return True
    local = now.astimezone(ZoneInfo(schedule.timezone))
    minute = local.hour * 60 + local.minute
    return any(interval.weekday == local.weekday() and interval.start_minute <= minute < interval.end_minute
               for interval in schedule.intervals)


async def source_schedule(session, source):
    row = (await session.execute(select(source_settings).where(source_settings.c.source_id == source))).mappings().one_or_none()
    if row is None:
        return SourceSchedule(), None
    return SourceSchedule.model_validate(row["expected_schedule"]), row["freshness_threshold"]


async def validate_source(session, settings, source):
    if source not in settings.collector_sources and not await session.scalar(
        select(source_settings.c.source_id).where(source_settings.c.source_id == source)
    ):
        raise Problem(422, "alert_source", "Select a configured source")
    try:
        await source_schedule(session, source)
    except ValueError:
        raise Problem(422, "alert_source_schedule", "The source expectation is invalid") from None


async def analytics_current_coverage(settings, requested_end):
    """Qualify a completed boundary before opening the aggregate DB snapshot.

    Zero lag is certified by the bounded collector for every broker partition,
    with durable offsets bound to its configured group, generation and topic IDs.
    Persisted initial-highwater coverage alone says nothing about current input.
    """
    clock = max(requested_end, datetime.now(UTC))
    try:
        async with asyncio.timeout(4):
            result = await read_metrics(settings.prometheus_url, "alert_analytics_coverage", now=clock)
    except TimeoutError:
        return requested_end, None, "prometheus_timeout"
    points = result.series
    collector = metric_time(points, "pipeline_collector_observed_timestamp_seconds") or result.observed_at
    if (metric_point(points, "pipeline_collector_fresh") != 1 or collector is None
            or not -.002 <= (clock - collector).total_seconds() <= min(CADENCE_SECONDS, settings.collector_freshness_seconds)):
        return requested_end, collector, result.reason or ("collector_stale" if collector else "collector_evidence_unavailable")
    bindings = [point for point in points if point.name == "pipeline_analytics_binding"]
    if (len(bindings) != 1 or bindings[0].value != 1
            or bindings[0].labels.get("group_name") != settings.consumer_group
            or bindings[0].labels.get("cluster_generation") != settings.cluster_generation):
        return requested_end, collector, "analytics_binding_mismatch"
    times = [metric_time(points, "pipeline_evidence_timestamp_seconds", stage=stage) for stage in ("analytics", "kafka")]
    if any(at is None or not -.002 <= (collector - at).total_seconds() <= settings.collector_freshness_seconds
           or not -.002 <= (clock - at).total_seconds() <= settings.collector_freshness_seconds for at in times):
        return requested_end, collector, "offset_evidence_stale"
    end = min(requested_end, *times)
    lag, reason = offsets(points, "analytics", (settings.raw_topic, settings.enriched_topic))
    if reason:
        return end, collector, reason
    return end, collector, "analytics_consumer_lag" if lag != 0 else None


async def analytics_evidence(settings, dataset_factory, spec, now, start):
    end, collector, current_reason = await analytics_current_coverage(settings, now)
    start = end - timedelta(seconds=spec.window_seconds)
    signal = spec.signal
    query = signal.query(signal.filters.model_copy(update={"from_": start, "to": end}))
    definition = next(metric for metric in analytics_metrics() if metric["id"] == signal.metric)
    context = dict(definition=definition["denominator"], unit=definition["unit"],
                   window_from=start, window_to=end, query=query, collector_observed_at=collector)
    async with dataset_factory() as session:
        try:
            result = await query_analytics(session, query, settings)
        except Problem as error:
            if error.code not in {"analytics_timeout", "model_version_limit"}:
                raise
            return Evidence(**context, coverage="unknown", reason=error.code)
    period = result["periods"][0]
    partitions = period["coverage"]["partitions"]
    topics = {settings.raw_topic, settings.enriched_topic}
    relevant = [row for row in partitions if row["topic"] in topics and row["group_name"] == settings.consumer_group
                and row["cluster_generation"] == settings.cluster_generation]
    coverage = "unknown" if not relevant else "incomplete"
    if (not period["coverage"]["truncated"] and {row["topic"] for row in relevant} == topics
            and all(row["status"] == "complete" for row in relevant)):
        coverage = "complete"
    if current_reason:
        coverage = "unknown"
    eligible = period["eligible_count"]
    value = period["points"][0]["value"] if coverage == "complete" else None
    reason = current_reason
    if reason is None:
        reason = ("coverage_" + coverage if coverage != "complete" else "insufficient_samples"
                  if value is None or eligible < spec.minimum_samples else None)
    return Evidence(**context, coverage=coverage, reason=reason, value=value, sample_count=period["sample_count"],
                    eligible_count=eligible, observed_at=result["observed_at"], watermark=result["watermark"],
                    selected_model_versions=result["selected_model_versions"], dataset_coverage=period["coverage"])


def metric_point(points, name, **labels):
    selected = [p.value for p in points if p.name == name and p.value is not None
                and all(p.labels.get(k) == v for k, v in labels.items())]
    return selected[0] if len(selected) == 1 else None


def metric_time(points, name, **labels):
    value = metric_point(points, name, **labels)
    try:
        return None if value is None else datetime.fromtimestamp(value, UTC)
    except (OverflowError, ValueError, OSError):
        return None


def offsets(points, stage, topics):
    reasons = {p.labels.get("reason", "offsets_unavailable") for p in points
               if p.name == "pipeline_offset_unavailable" and p.value == 1
               and p.labels.get("stage") == stage and p.labels.get("topic") in topics}
    if reasons:
        return None, sorted(reasons)[0]
    name = "pipeline_spark_backlog" if stage == "spark" else "pipeline_analytics_lag"
    values = [metric_point(points, name, topic=topic) for topic in topics]
    if any(value is None or value < 0 for value in values):
        return None, "offsets_unavailable"
    return sum(values), None


def samples_by_time(observation, now):
    groups = defaultdict(list)
    for point in observation.series:
        groups[point.timestamp].append(point)
    result = {}
    for stamp, points in sorted(groups.items()):
        if abs((now - stamp).total_seconds()) <= .002:
            stamp = now
        collector = metric_time(points, "pipeline_collector_observed_timestamp_seconds")
        if metric_point(points, "pipeline_collector_fresh") == 1 and collector is not None:
            if -.002 <= (stamp - collector).total_seconds() <= CADENCE_SECONDS:
                result[stamp] = (collector, points)
    return result


async def deliveries(settings, session, source, start, end):
    """Return source observations, including the last point before the window."""
    receipt = ingest_receipts
    revision = article_revisions
    obs = article_observations
    raw_stamp = receipt.c.kafka_timestamp
    raw = select(raw_stamp.label("at"), func.greatest(raw_stamp, receipt.c.received_at).label("available_at")).select_from(
        revision.join(obs, obs.c.revision_id == revision.c.id).join(receipt, receipt.c.id == obs.c.raw_receipt_id)
    ).where(revision.c.source == source, obs.c.replay_id.is_(None), receipt.c.origin == "raw",
            receipt.c.topic == settings.raw_topic, receipt.c.cluster_generation == settings.cluster_generation,
            raw_stamp <= end, receipt.c.received_at <= end)
    event = pipeline_events
    counter = event.c.payload["delivery_acknowledged"].astext
    # Repeated progress or terminal counts cannot refresh the same delivery.
    ack = (select(func.min(event.c.observed_at).label("at"),
                  func.min(func.greatest(event.c.observed_at, receipt.c.received_at)).label("available_at"))
           .join(receipt, receipt.c.id == event.c.receipt_id)
           .where(event.c.kind.in_(("crawl.progress", "crawl.completed", "crawl.failed")),
                  event.c.run_id.is_not(None), event.c.payload["source"].astext == source,
                  counter.op("~")(r"^[1-9][0-9]{0,19}$"), event.c.observed_at <= end,
                  receipt.c.origin == "event", receipt.c.topic == settings.events_topic,
                  receipt.c.cluster_generation == settings.cluster_generation, receipt.c.received_at <= end)
           .group_by(event.c.run_id, counter))
    union = raw.union_all(ack).subquery()
    prior = select(func.max(union.c.at).label("at"), cast(None, receipt.c.received_at.type).label("available_at")).where(
        union.c.available_at <= start)
    recent = select(union.c.at, union.c.available_at).where(union.c.available_at > start).distinct()
    rows = (await session.execute(prior.union_all(recent).limit(10001))).all()
    if len(rows) > 10000:
        return None
    return sorted((available or start, at) for at, available in rows if at is not None)


def operational_point(settings, signal, points, collector, last_delivery):
    metric = signal.metric
    if metric == "model_availability":
        states = [p.labels.get("state") for p in points if p.name == "pipeline_state" and p.value == 1
                  and p.labels.get("component") == "model_api"]
        value = {"healthy": 1.0, "degraded": 0.0}.get(states[0]) if len(states) == 1 else None
        return value, collector if value is not None else None, "model_probe_unknown" if value is None else None
    if metric == "model_latency":
        value = metric_point(points, "pipeline_probe_latency_ms", service="model_api")
        return value, collector if value is not None else None, "model_probe_unknown" if value is None else None
    if metric in {"spark_backlog", "analytics_lag"}:
        stage = "spark" if metric == "spark_backlog" else "analytics"
        topics = [settings.raw_topic] if stage == "spark" else [settings.raw_topic, settings.enriched_topic, settings.events_topic]
        value, reason = offsets(points, stage, topics)
        at = metric_time(points, "pipeline_evidence_timestamp_seconds", stage=stage)
        if reason:
            return None, at, reason
        if at is None or not -.002 <= (collector - at).total_seconds() <= settings.collector_freshness_seconds:
            return None, at, "offset_evidence_stale"
        return value, at, None
    lag, reason = offsets(points, "analytics", [settings.raw_topic, settings.events_topic])
    db = metric_point(points, "pipeline_state", component="database", state="healthy")
    if lag != 0 or db != 1:
        return None, last_delivery, reason or "source_coverage_incomplete"
    if last_delivery is None:
        return None, None, "source_delivery_unobserved"
    return (collector - last_delivery).total_seconds(), last_delivery, None


async def operational_evidence(settings, dataset_factory, spec, now, start):
    signal = spec.signal
    definition, unit, stage = OPERATIONAL[signal.metric]
    evidence = Evidence(definition=definition, unit=unit, stage=stage, window_from=start, window_to=now,
                        coverage="unknown", source_id=signal.source)
    delivery = []
    if signal.source is not None:
        async with dataset_factory() as session:
            await set_query_timeout(session, settings.analytics_timeout_ms)
            try:
                schedule, threshold = await source_schedule(session, signal.source)
            except ValueError:
                return evidence.model_copy(update={"reason": "source_schedule_invalid"})
            evidence.expected_schedule = schedule
            evidence.source_freshness_threshold_seconds = threshold
            if not expected_at(schedule, now):
                return evidence.model_copy(update={"reason": "expected_idle"})
            delivery = await deliveries(settings, session, signal.source, start - timedelta(seconds=30), now)
        if delivery is None:
            return evidence.model_copy(update={"reason": "source_evidence_limit"})
    # Historical samples qualify minimum samples but never replace a missing
    # current observation.
    sample_start = now - timedelta(seconds=spec.window_seconds // CADENCE_SECONDS * CADENCE_SECONDS)
    try:
        async with asyncio.timeout(4):
            result = await read_metrics(settings.prometheus_url, "alert_" + signal.metric, start=sample_start,
                                        end=now, step=CADENCE_SECONDS, now=now)
    except TimeoutError:
        return evidence.model_copy(update={"reason": "prometheus_timeout"})
    samples = samples_by_time(result, now)
    collectors = set()
    latest = (None, None, result.reason or "collector_evidence_unavailable")
    delivery_index = 0
    last_delivery = None
    for stamp, (collector, points) in samples.items():
        while delivery_index < len(delivery) and delivery[delivery_index][0] <= collector:
            at = delivery[delivery_index][1]
            last_delivery = max(last_delivery, at) if last_delivery else at
            delivery_index += 1
        if evidence.expected_schedule and not expected_at(evidence.expected_schedule, collector):
            continue
        current = operational_point(settings, signal, points, collector, last_delivery)
        if current[0] is not None:
            collectors.add(collector)
        if stamp == now:
            latest = current
            evidence.collector_observed_at = collector
    value, at, reason = latest
    if reason is None and len(collectors) < spec.minimum_samples:
        reason = "insufficient_samples"
    return evidence.model_copy(update={
        "value": value, "sample_count": len(collectors), "eligible_count": len(collectors),
        "observed_at": at, "collector_observed_at": evidence.collector_observed_at or result.observed_at,
        "coverage": "observed" if value is not None else "unknown", "reason": reason,
    })


async def observe(settings, dataset_factory, spec, *, now):
    start = now - timedelta(seconds=spec.window_seconds)
    if isinstance(spec.signal, AnalyticsSignal):
        return await analytics_evidence(settings, dataset_factory, spec, now, start)
    return await operational_evidence(settings, dataset_factory, spec, now, start)


def evaluate(prior, spec, evidence, now, *, version=None):
    previous = State(prior.state, prior.since, prior.cause, prior.evaluated_at) if prior else State()
    if (prior and evidence.reason is None and evidence.collector_observed_at is not None
            and evidence.collector_observed_at == prior.evidence.collector_observed_at):
        evidence = evidence.model_copy(update={"reason": "collector_observation_unchanged"})
    # Expected idle is visible while an open incident keeps its original episode.
    if previous.status == "suppressed" and previous.cause is not None:
        previous = State("firing", previous.since, previous.cause, previous.evaluated_at)
    decision = transition(previous, spec, Reading(evidence.value, evidence.eligible_count, evidence.reason), now)
    state = decision.state
    return Evaluation(state="suppressed" if evidence.reason == "expected_idle" else state.status,
                      evaluated_at=now, since=state.since, cause=state.cause,
                      rule_version=version, evidence=evidence), decision.event
