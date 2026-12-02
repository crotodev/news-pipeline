"""Role permissions and repository-level object ownership are independent gates."""
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends
from app.db import get_session
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.problems import Problem
from app.auth.sessions import current_user

Permission = Literal["read", "analyze", "operate", "admin"]
ROLE_PERMISSIONS = {"viewer": ("read",), "analyst": ("read", "analyze"),
                    "operator": ("read", "analyze", "operate"), "admin": ("read", "analyze", "operate", "admin")}


@dataclass(frozen=True)
class Principal:
    id: str
    email: str
    role: str


def enforce_permission(principal: Principal, permission: Permission):
    if permission not in ROLE_PERMISSIONS.get(principal.role, ()):
        raise Problem(403, "permission_denied", "Permission denied")


def require_permission(permission: Permission):
    async def dependency(principal: Principal = Depends(current_user)) -> Principal:
        enforce_permission(principal, permission)
        return principal
    return dependency


def released_actor(permission):
    """Release the authentication transaction before a handler acquires an owned session."""
    async def dependency(actor=Depends(require_permission(permission)), session: AsyncSession=Depends(get_session)):
        await session.rollback()
        return actor
    return dependency


def ownership_clause(table, principal: Principal, *, write: bool = False):
    own = table.c.owner_id == principal.id
    if not write and "visibility" in table.c:
        return or_(own, table.c.visibility == "shared")
    return own


async def fetch_owned(session: AsyncSession, table, object_id: str, principal: Principal,
                      *, permission: Permission = "read", write: bool = False):
    enforce_permission(principal, permission)
    # Fail closed if a write caller omitted the stronger role gate.
    if write:
        enforce_permission(principal, "analyze")
    row = (await session.execute(select(table).where(table.c.id == object_id,
        ownership_clause(table, principal, write=write)))).mappings().one_or_none()
    if row is None:
        raise Problem(404, "resource_not_found", "Resource not found")
    return row
