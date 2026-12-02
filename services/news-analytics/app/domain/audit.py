"""Job audit allowlist: never accept a handler payload, key, or exception text."""
from app.auth.audit import record_audit


async def record_job_audit(session, *, row, action, request_id, actor_id=None, reason=None):
    await record_audit(session, actor_id=actor_id, action='job.' + action,
        target='job:' + row['id'], request_id=request_id, reason=reason or action,
        after={key: row[key] for key in ('kind', 'state', 'epoch', 'attempts', 'cancel_requested')})
