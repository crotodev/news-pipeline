"""Transactional, idempotent operational evidence projections; never acknowledges Kafka."""
from datetime import datetime
from sqlalchemy import select, func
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
        order = [attempt, int(kind.endswith(("completed", "failed"))), event["observed_at"], event["event_id"]]
        batch = dict(checkpoint_generation=event["checkpoint_generation"], batch_id=event["batch_id"])
        if kind.startswith("batch."):
            await self._snapshot(t.stream_batches, dict(batch,
                status={"batch.started": "running", "batch.completed": "completed", "batch.failed": "failed"}[kind],
                counters={k: payload[k] for k in ("input_rows", "output_rows") if k in payload},
                timing={"observed_at": event["observed_at"], **({"duration_ms": payload["duration_ms"]} if "duration_ms" in payload else {})},
                projection_order=order), ["checkpoint_generation", "batch_id"])
        elif kind == "stream.progress":
            sequence = counter(payload, "sequence")
            await self._snapshot(t.stream_batches, dict(batch,
                source_offsets=payload["completed_offsets"],
                counters={"input_rows": payload["input_rows"], "processed_rows_per_second": payload["processed_rows_per_second"]},
                progress_order=[sequence, event["observed_at"], event["event_id"]]),
                ["checkpoint_generation", "batch_id"], order_field="progress_order")
        elif kind.startswith("sink."):
            await self._snapshot(t.sink_deliveries, dict(batch, sink=payload["sink"], attempt=attempt,
                status="completed" if kind == "sink.completed" else "failed",
                rows=payload.get("rows"), completed_at=now if kind == "sink.completed" else None,
                error_code=payload.get("error_code"), projection_order=order),
                ["checkpoint_generation", "batch_id", "sink", "attempt"])
        elif kind.startswith("crawl.") and event["run_id"]:
            values = dict(run_id=event["run_id"], source=payload.get("source"),
                status="completed" if kind == "crawl.completed" else "failed" if kind == "crawl.failed" else "running",
                counters={k: payload[k] for k in ("pages_crawled", "articles_emitted", "seed_count") if k in payload},
                last_heartbeat=now, projection_order=[order[1], counter(payload, "sequence"), *order[2:]])
            if kind == "crawl.started": values["started_at"] = now
            if kind in ("crawl.completed", "crawl.failed"): values["finished_at"] = now
            await self._snapshot(t.crawl_runs, values, ["run_id"])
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

    async def _snapshot(self, table, values, keys, order_field="projection_order"):
        statement = insert(table).values(**values)
        await self.session.execute(statement.on_conflict_do_update(index_elements=[table.c[k] for k in keys],
            set_={**{k: getattr(statement.excluded, k) for k in values if k not in keys}, "updated_at": func.now()},
            where=table.c[order_field] < getattr(statement.excluded, order_field)))
