"""Shared API and worker handler composition."""

from app.alerts.delivery import DeliveryPayload, run_delivery
from app.jobs.alerts import EvaluationPayload, run_evaluation
from app.jobs.exports import ExportPayload, export_job
from app.jobs.handlers import HandlerSpec, HandlerRegistry, JobKind, RetryPolicy
from app.jobs.reports import ReportPayload, report_job


def registry(settings, factory, dataset_factory, storage):
    async def evaluate(context, payload):
        return await run_evaluation(context, payload, settings, factory, dataset_factory)

    async def deliver(context, payload):
        return await run_delivery(context, payload, settings, factory)

    async def export(context, payload):
        return await export_job(context, payload, settings, dataset_factory, storage)

    async def report(context, payload):
        return await report_job(context, payload, settings, dataset_factory, storage)

    from app.jobs.replay import replay_handler
    specs = [
        replay_handler(settings, factory),
        HandlerSpec(JobKind.ALERT_EVALUATION, EvaluationPayload, evaluate, RetryPolicy.SAFE_REPEAT, 3),
        HandlerSpec(JobKind.ALERT_DELIVERY, DeliveryPayload, deliver, RetryPolicy.OPERATOR_ONLY, 1),
    ]
    if settings.import_catalog:
        from app.jobs.imports import import_handler
        specs.append(import_handler(settings))
    if settings.retention_policy.raw_payload_days or settings.retention_policy.artifacts:
        from app.jobs.retention import retention_handler
        specs.append(retention_handler(settings, storage))
    if settings.artifact_root:
        specs.extend([
            HandlerSpec(JobKind.EXPORT, ExportPayload, export, RetryPolicy.SAFE_REPEAT, 3),
            HandlerSpec(JobKind.REPORT, ReportPayload, report, RetryPolicy.SAFE_REPEAT, 3),
        ])
    if settings.crawl_workers:
        from app.jobs.crawls import crawl_handler
        specs.append(crawl_handler({spider for worker in settings.crawl_workers.values() for spider in worker.spiders}))
    return HandlerRegistry(specs)
