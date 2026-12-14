"""Fixed, bounded Prometheus queries with independent collector freshness evidence."""
import json
import math
from datetime import datetime, timezone, timedelta
import httpx
from app.collector.exporter import REASONS
from app.schemas.operations import MetricObservation, MetricPoint

METRICS = ("pipeline_partition_low", "pipeline_partition_high", "pipeline_partition_completed", "pipeline_analytics_binding", "pipeline_collector_fresh", "pipeline_collector_observed_timestamp_seconds", "pipeline_spark_backlog", "pipeline_analytics_lag", "pipeline_offset_unavailable", "pipeline_state", "pipeline_evidence_timestamp_seconds", "pipeline_probe_latency_ms", "pipeline_model_loaded", "pipeline_storage_bytes", "pipeline_collector_process_cpu_seconds", "pipeline_collector_process_resident_bytes")
CONTROL_NAMES = {"pipeline_collector_fresh", "pipeline_collector_observed_timestamp_seconds"}
# Vector `or` normally ignores metric names. Controls intentionally share labels,
# so a bare union silently discards the observation clock. Fixed catalog unions
# preserve metric identity and every supported selector label, plus scrape target.
_UNION = " or on(__name__,group_name,cluster_generation,topic,stage,reason,component,state,kind,storage,service,instance,job) "


def _union(*selectors):
    return "(" + _UNION.join(selectors) + ")"


CONTROLS = '{__name__=~"pipeline_collector_fresh|pipeline_collector_observed_timestamp_seconds"}'
CATALOG = {
    "storage_status": _union('pipeline_storage_bytes', 'pipeline_state{component=~"database|checkpoint_free|parquet_free"}', 'pipeline_collector_process_cpu_seconds', 'pipeline_collector_process_resident_bytes', CONTROLS),
    "pipeline_status": '{__name__=~"'+"|".join(METRICS)+'"}',
    "spark_backlog": _union('pipeline_spark_backlog', 'pipeline_offset_unavailable{stage="spark"}', CONTROLS),
    "analytics_lag": _union('pipeline_analytics_lag', 'pipeline_offset_unavailable{stage="analytics"}', CONTROLS),
    "model_latency": _union('pipeline_probe_latency_ms{service="model_api"}', CONTROLS),
}
SERVING_NAMES = ('serving_target_up','serving_target_observed','serving_requests','serving_items',
    'serving_errors','serving_samples','serving_p50_seconds','serving_p95_seconds','serving_p99_seconds')
METRICS += SERVING_NAMES

def named(expression,name):
    return f'label_replace(({expression}), "__name__", "{name}", "", "")'

CATALOG['model_serving'] = ' or '.join([
    named('up{job="model-api"}', 'serving_target_up'),
    named('timestamp(up{job="model-api"})', 'serving_target_observed'),
    named('sum by (model) (increase(news_model_inference_requests_total{job="model-api"}[5m]))','serving_requests'),
    named('sum by (model,outcome) (increase(news_model_inference_items_total{job="model-api"}[5m]))','serving_items'),
    named('sum by (model,scope) (increase(news_model_inference_errors_total{job="model-api"}[5m]))','serving_errors'),
    named('sum by (model) (increase(news_model_inference_duration_seconds_count{job="model-api"}[5m]))','serving_samples'),
    *[named(f'histogram_quantile({q}, sum by (model,le) (rate(news_model_inference_duration_seconds_bucket{{job="model-api"}}[5m])))',f'serving_p{percent}_seconds')
      for q,percent in ((.5,50),(.95,95),(.99,99))]
]).replace(' or ', ' or on(__name__,model,outcome,scope,job,instance) ')

ALERT_QUERIES = {
    "alert_analytics_coverage": _union('pipeline_analytics_binding', 'pipeline_analytics_lag', 'pipeline_offset_unavailable{stage="analytics"}', 'pipeline_evidence_timestamp_seconds{stage=~"analytics|kafka"}'),
    "alert_spark_backlog": _union('pipeline_spark_backlog', 'pipeline_offset_unavailable{stage="spark"}', 'pipeline_evidence_timestamp_seconds{stage="spark"}'),
    "alert_analytics_lag": _union('pipeline_analytics_lag', 'pipeline_offset_unavailable{stage="analytics"}', 'pipeline_evidence_timestamp_seconds{stage="analytics"}'),
    "alert_source_freshness": _union('pipeline_analytics_lag', 'pipeline_offset_unavailable{stage="analytics"}', 'pipeline_state{component="database"}'),
    "alert_model_latency": 'pipeline_probe_latency_ms{service="model_api"}',
    "alert_model_availability": 'pipeline_state{component="model_api"}',
}
CATALOG.update({name: _union(query, CONTROLS) for name, query in ALERT_QUERIES.items()})
TARGETS = {"spark_backlog": "pipeline_spark_backlog", "analytics_lag": "pipeline_analytics_lag", "model_latency": "pipeline_probe_latency_ms"}
STAGES = {"spark_backlog": "spark", "analytics_lag": "analytics"}
LABELS = {"group_name", "cluster_generation", "topic", "stage", "reason", "component", "state", "kind", "storage", "service", "model", "outcome", "scope", "partition"}
ROUNDING_S = .002  # Prometheus rounds instant evaluation timestamps to milliseconds.


def interpret(series, name, *, now, historical):
    """Evaluation timestamps cannot certify that the underlying collector is alive."""
    if name == "model_serving":
        return interpret_serving(series, now=now, historical=historical)
    controls = {}
    for point in series:
        if point.name in CONTROL_NAMES:
            key = (point._scrape_target, point.timestamp, point.name)
            # Repeated controls for an indistinguishable target cannot certify a sample.
            controls[key] = None if key in controls else point.value
    observed_values = [point.value for point in series if point.name == "pipeline_collector_observed_timestamp_seconds" and point.value is not None]
    observed = datetime.fromtimestamp(max(observed_values), timezone.utc) if observed_values else None

    def fresh(point):
        key = (point._scrape_target, point.timestamp)
        value = controls.get((*key, "pipeline_collector_observed_timestamp_seconds"))
        at = datetime.fromtimestamp(value, timezone.utc) if value is not None else None
        point._observed_at = at
        if at is None or controls.get((*key, "pipeline_collector_fresh")) != 1:
            return False
        clock = point.timestamp if historical else now
        return (-ROUNDING_S <= (clock-at).total_seconds() <= 30
                and -ROUNDING_S <= (clock-point.timestamp).total_seconds() <= 30)

    retain_controls = name in ("pipeline_status", "storage_status") or name in ALERT_QUERIES
    output = series if retain_controls else [point for point in series
        if point.name == TARGETS[name] or (point.name == "pipeline_offset_unavailable" and point.labels.get("stage") == STAGES.get(name))]
    any_fresh = any(fresh(point) for point in series if point.name == "pipeline_collector_fresh")
    for point in output:
        if not fresh(point):
            point.value = None
    if not any_fresh:
        return MetricObservation(state="stale", observed_at=observed, reason="collector_stale" if observed else "collector_evidence_unavailable", series=output)
    if not output:
        return MetricObservation(state="empty", observed_at=observed, reason="metrics_absent")
    reasons = [point for point in output if point.name == "pipeline_offset_unavailable" and point.value == 1]
    if not retain_controls:
        for point in output:
            if point.name == TARGETS[name] and any(reason.timestamp == point.timestamp and reason._scrape_target == point._scrape_target and (not point.labels.get("topic") or reason.labels.get("topic") == point.labels["topic"]) for reason in reasons):
                point.value = None
        values = [point for point in output if point.name == TARGETS[name] and point.value is not None]
        if not values:
            return MetricObservation(state="unavailable", observed_at=observed, reason=reasons[0].labels.get("reason", "offsets_unavailable") if reasons else "metric_value_unknown", series=output)
    else:
        values = [point for point in output if point.value is not None]
    state = "insufficient-history" if historical and len({point.timestamp for point in values}) < 2 else "ok"
    return MetricObservation(state=state, observed_at=observed, series=output)


def interpret_serving(series, *, now, historical):
    clocks={(p._scrape_target,p.timestamp):p.value for p in series if p.name=='serving_target_observed'}
    targets=[p for p in series if p.name=='serving_target_up']
    observed=datetime.fromtimestamp(max(clocks.values()),timezone.utc) if clocks and all(v is not None for v in clocks.values()) else None
    if not targets:
        return MetricObservation(state='unavailable', reason='serving_target_missing')
    fresh=all(p.value==1 and clocks.get((p._scrape_target,p.timestamp)) is not None and
        -ROUNDING_S <= ((p.timestamp if historical else now).timestamp()-clocks[(p._scrape_target,p.timestamp)]) <= 30 for p in targets)
    output=[p for p in series if p.name not in ('serving_target_up','serving_target_observed')]
    if not fresh:
        for p in output:p.value=None
        return MetricObservation(state='unavailable',observed_at=observed,reason='serving_target_down_or_stale',series=output)
    counts=[p.value for p in output if p.name=='serving_samples' and p.value is not None]
    if not counts:
        return MetricObservation(state='empty',observed_at=observed,reason='serving_samples_absent',series=output)
    if not any(v>0 for v in counts):
        return MetricObservation(state='empty',observed_at=observed,reason='serving_idle_no_inference_samples',series=output)
    return MetricObservation(state='ok',observed_at=observed,series=output)


async def read_metrics(url, name, *, start=None, end=None, step=30, now=None, client=None):
    now = now or datetime.now(timezone.utc)
    if name not in CATALOG or not 10 <= step <= 3600:
        raise ValueError("invalid_metric_query")
    if (start is None) != (end is None):
        raise ValueError("metric_window_required")
    if start and (start.tzinfo is None or end.tzinfo is None
            or not timedelta(0) < end-start <= timedelta(days=7)
            or (end-start).total_seconds()/step > 1000
            or end > now+timedelta(seconds=30)):
        raise ValueError("metric_window_limit")
    if not url:
        return MetricObservation(state="unavailable", reason="prometheus_unconfigured")

    async def fetch(http):
        params = {"query": CATALOG[name]}
        if start:
            params.update(start=start.timestamp(), end=end.timestamp(), step=step)
        else:
            params["time"] = now.timestamp()
        async with http.stream("GET", str(url).rstrip("/")+"/api/v1/"+("query_range" if start else "query"), params=params, timeout=3) as response:
            response.raise_for_status()
            chunks = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > 2_000_000:
                    raise ValueError("metric_response_limit")
                chunks.append(chunk)
        body = json.loads(b"".join(chunks))
        if body.get("status") != "success":
            raise ValueError("metric_query_failed")
        series = []
        for result in body["data"]["result"]:
            metric = result.get("metric", {})
            metric_name = metric.get("__name__", "")
            if metric_name not in METRICS:
                continue
            labels = {key: str(value)[:255 if key == "group_name" else 128] for key, value in metric.items() if key in LABELS}
            if "reason" in labels and labels["reason"] not in REASONS:
                labels["reason"] = "unknown"
            for timestamp, value in result.get("values", [result["value"]] if "value" in result else []):
                number = float(value)
                point = MetricPoint(name=metric_name, labels=labels, timestamp=datetime.fromtimestamp(float(timestamp), timezone.utc), value=number if math.isfinite(number) else None)
                point._scrape_target = (metric.get("job"), metric.get("instance"))
                series.append(point)
                if len(series) > 10000:
                    raise ValueError("metric_series_limit")
        if not series:
            return MetricObservation(state="empty", reason="metrics_absent")
        return interpret(series, name, now=now, historical=start is not None)

    try:
        if client:
            return await fetch(client)
        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as http:
            return await fetch(http)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
        return MetricObservation(state="disconnected", reason="prometheus_unreachable")
