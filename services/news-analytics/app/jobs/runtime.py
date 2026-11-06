"""Shared API/worker handler composition; no alternate queue or lease framework."""
from app.jobs.handlers import HandlerSpec,HandlerRegistry,JobKind,RetryPolicy
from app.jobs.exports import ExportPayload,export_job
from app.jobs.reports import ReportPayload,report_job


def registry(settings,factory,dataset_factory,storage):
    if not settings.artifact_root:return HandlerRegistry()
    async def export(context,payload):return await export_job(context,payload,settings,dataset_factory,storage)
    async def report(context,payload):return await report_job(context,payload,settings,dataset_factory,storage)
    return HandlerRegistry([
        HandlerSpec(JobKind.EXPORT,ExportPayload,export,RetryPolicy.SAFE_REPEAT,3),
        HandlerSpec(JobKind.REPORT,ReportPayload,report,RetryPolicy.SAFE_REPEAT,3)])
