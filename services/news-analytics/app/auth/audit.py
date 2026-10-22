"""Redacted audit writes participate in their caller's mutation transaction."""
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.access import audit_events

_SENSITIVE = ("password", "secret", "token", "authorization", "cookie", "credential", "api_key")


def redact(value):
    if isinstance(value, dict):
        return {str(k): "[REDACTED]" if any(s in str(k).lower() for s in _SENSITIVE) else redact(v)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


async def record_audit(session: AsyncSession, *, actor_id: str | None, action: str, target: str,
                       request_id: str, reason: str | None = None, before=None, after=None):
    await session.execute(audit_events.insert().values(id=uuid4().hex, actor_id=actor_id,
        action=action, target=target, reason=reason, request_id=request_id,
        before_redacted=redact(before), after_redacted=redact(after)))
