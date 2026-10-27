"""Transactional, idempotent operational evidence projections; never acknowledges Kafka."""
from datetime import datetime
import math
from sqlalchemy import select, func, case, cast, Text, ARRAY
from sqlalchemy.dialects.postgresql import insert
from app.models import operations as t


def observed(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def counter(payload, name, default=0):
    value = payload.get(name, default)
    # Additional contract fields remain untrusted; do not coerce floats/bools.
    if type(value) is not int or value < 0 or value > 9223372036854775807:
        raise ValueError("invalid_operational_counter")
    return value


def order_time(value):
    """UTC contract timestamps compare chronologically at all supported precisions."""
    seconds, dot, fraction = value[:-1].partition(".")
    return seconds + "." + (fraction if dot else "").ljust(9, "0") + "Z"


def crawl_counters(payload):
    values = {name: counter(payload, name) for name in (
        "pages_crawled", "articles_emitted", "seed_count", "articles_extracted",
        "delivery_submitted", "delivery_acknowledged", "delivery_failed",
        "delivery_pending", "delivery_unknown") if name in payload}
    for name, allowed in (
        ("request_status_families", {"1xx", "2xx", "3xx", "4xx", "5xx", "other"}),
        ("rejection_reasons", {"dropped", "item_error"})):
        if name in payload:
            nested = payload[name]
            if not isinstance(nested, dict) or set(nested) - allowed:
                raise ValueError("invalid_crawl_counters")
            values[name] = {key: counter(nested, key) for key in nested}
    return values


class OperationsRepository:
    def __init__(self, session):
        self.session = session

    async def project(self, event, receipt_id):
        if not self.session.in_transaction():
            raise RuntimeError("project_requires_transaction")
        kind, payload = event["kind"], event["payload"]
        now = observed(event["observed_at"])
        attempt = counter(payload, "attempt")
        for key in ("source", "error_code", "artifact_hash", "kind"):
            if payload.get(key) is not None and not isinstance(payload[key], str):
                raise ValueError("invalid_event_projection")
        if "rows" in payload:
            counter(payload, "rows")
        values = {k: event[k] for k in ("event_id", "kind", "service", "run_id", "checkpoint_generation", "batch_id", "article_event_id", "severity", "payload")}
        values.update(observed_at=now, receipt_id=receipt_id)
        inserted = await self.session.scalar(insert(t.pipeline_events).values(**values)
            .on_conflict_do_nothing().returning(t.pipeline_events.c.event_id))
        if inserted is None:
            prior = (await self.session.execute(select(t.pipeline_events).where(t.pipeline_events.c.event_id == event["event_id"]))).mappings().one()
            if any(prior[k] != v for k, v in values.items() if k != "receipt_id"):
                raise ValueError("logical_event_conflict")
            return False
        order = [attempt, int(kind.endswith(("completed", "failed"))), order_time(event["observed_at"]), event["event_id"]]
        batch = dict(checkpoint_generation=event["checkpoint_generation"], batch_id=event["batch_id"])
        if kind.startswith("batch."):
            await self._snapshot(t.stream_batches, dict(batch,
                status={"batch.started": "running", "batch.completed": "completed", "batch.failed": "failed"}[kind],
                counters={k: payload[k] for k in ("input_rows", "output_rows") if k in payload},
                timing={"observed_at": event["observed_at"], **({"duration_ms": payload["duration_ms"]} if "duration_ms" in payload else {})},
                projection_order=order), ["checkpoint_generation", "batch_id"], merge_fields=("counters",))
        elif kind == "stream.progress":
            sequence = counter(payload, "sequence")
            # Batch input_rows is authoritative; retain the progress observation separately.
            await self._snapshot(t.stream_batches, dict(batch,
                source_offsets=payload["completed_offsets"],
                counters={"progress_input_rows": payload["input_rows"], "processed_rows_per_second": payload["processed_rows_per_second"]},
                progress_order=[sequence, order_time(event["observed_at"]), event["event_id"]]),
                ["checkpoint_generation", "batch_id"], order_field="progress_order", merge_fields=("counters",))
        elif kind.startswith("sink."):
            await self._snapshot(t.sink_deliveries, dict(batch, sink=payload["sink"], attempt=attempt,
                status="completed" if kind == "sink.completed" else "failed",
                rows=payload.get("rows"), completed_at=now if kind == "sink.completed" else None,
                error_code=payload.get("error_code"), projection_order=order),
                ["checkpoint_generation", "batch_id", "sink", "attempt"])
        elif kind.startswith("crawl.") and event["run_id"]:
            values = dict(run_id=event["run_id"], source=payload.get("source"),
                status="completed" if kind == "crawl.completed" else "failed" if kind == "crawl.failed" else "running",
                counters=crawl_counters(payload),
                last_heartbeat=now, projection_order=[order[1], counter(payload, "sequence"), *order[2:]])
            if kind == "crawl.started": values["started_at"] = now
            if kind in ("crawl.completed", "crawl.failed"): values["finished_at"] = now
            await self._snapshot(t.crawl_runs, values, ["run_id"],
                backfill_fields=("source", "started_at", "finished_at"), merge_fields=("counters",))
        elif kind == "service.heartbeat":
            latency = payload.get("latency_ms")
            if latency is not None and (type(latency) not in (int, float) or not 0 <= latency < float("inf")):
                raise ValueError("invalid_service_latency")
            await self.session.execute(insert(t.service_observations).values(event_id=event["event_id"],
                service=event["service"], observed_at=now, state=payload["status"], latency_ms=latency, details=payload))
        elif kind == "training.completed":
            version = payload["model_version"]
            await self.session.execute(insert(t.model_versions).values(id=version, kind=payload.get("kind") or payload["model_name"],
                artifact_hash=payload.get("artifact_hash"), labels=payload.get("labels", []),
                dataset=payload.get("dataset", {}), metadata={"model_name": payload["model_name"]}).on_conflict_do_nothing())
            await self.session.execute(insert(t.training_runs).values(id=event["run_id"] or event["event_id"],
                model_version_id=version, dataset=payload.get("dataset", {}), parameters=payload.get("parameters", {}),
                metrics=payload.get("metrics", {}), series=payload.get("series", []),
                provenance={"event_id": event["event_id"], "observed_at": event["observed_at"]}).on_conflict_do_nothing())
        return True

    async def crawl_state(self, run_id, *, now, heartbeat_timeout_s):
        """Derive interruption from explicit policy without manufacturing terminal evidence.

        Task14 can expose this state; Task29 owns persisted per-source expectations.
        An unseen run returns None, and a missing heartbeat has unknown freshness.
        """
        if (type(heartbeat_timeout_s) not in (int, float)
                or not math.isfinite(heartbeat_timeout_s) or heartbeat_timeout_s <= 0
                or now.tzinfo is None or now.utcoffset() is None):
            raise ValueError("invalid_crawl_freshness_policy")
        row = (await self.session.execute(select(t.crawl_runs).where(
            t.crawl_runs.c.run_id == run_id))).mappings().one_or_none()
        if row is None:
            return None
        state = dict(row)
        state["observed_status"] = state["status"]
        heartbeat = state["last_heartbeat"]
        expired = heartbeat is not None and (now - heartbeat).total_seconds() > heartbeat_timeout_s
        state["heartbeat_expired"] = expired if heartbeat is not None else None
        if state["status"] not in ("completed", "failed") and expired:
            state["status"] = "interrupted"
        return state

    async def _snapshot(self, table, values, keys, order_field="projection_order", *,
                        merge_fields=(), backfill_fields=()):
        statement = insert(table).values(**values)
        # Compare legacy variable-precision arrays chronologically too, without a
        # migration or rewriting immutable event timestamps. Empty order arrays
        # still sort before the first observation from that event family.
        time_index = 1 if order_field == "progress_order" else 2
        previous_time = table.c[order_field][time_index].astext
        stamp = func.rtrim(previous_time, "Z")
        normalized_time = func.concat(func.split_part(stamp, ".", 1), ".",
            func.rpad(func.split_part(stamp, ".", 2), 9, "0"), "Z")
        previous_order = case((previous_time.is_not(None),
            func.jsonb_set(table.c[order_field], cast([str(time_index)], ARRAY(Text)),
                          func.to_jsonb(normalized_time))), else_=table.c[order_field])
        newer = previous_order < getattr(statement.excluded, order_field)
        updates = {k: getattr(statement.excluded, k) for k in values if k not in keys}
        for name in merge_fields:
            # Independently ordered event families own different JSON fields.
            updates[name] = table.c[name].op("||")(updates[name])
        if backfill_fields:
            # Late start/identity evidence may fill gaps without regressing status.
            updates = {name: func.coalesce(table.c[name], value) if name in backfill_fields
                       else case((newer, value), else_=table.c[name])
                       for name, value in updates.items()}
        await self.session.execute(statement.on_conflict_do_update(
            index_elements=[table.c[k] for k in keys],
            set_={**updates, "updated_at": func.now()},
            where=None if backfill_fields else newer))
