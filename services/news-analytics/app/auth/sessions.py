"""Opaque server-side sessions and shared unsafe-request protection."""
import hashlib
import hmac
import secrets
import json
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.problems import Problem
from app.config import Settings
from app.db import get_session
from app.models.access import sessions, users

COOKIE_NAME = "analytics_session"
COOKIE_PATH = "/api/v1"


def hash_token(token: str, settings: Settings) -> str:
    return hmac.new(settings.session_secret.get_secret_value().encode(), token.encode(), hashlib.sha256).hexdigest()


def csrf_token(token: str, settings: Settings) -> str:
    return hash_token("csrf:" + token, settings)


def validate_origin(request: Request):
    if request.headers.get("origin") not in request.app.state.settings.trusted_origins:
        raise Problem(403, "origin_forbidden", "Trusted request origin required")


def validate_csrf(request: Request, stored_hash: str):
    validate_origin(request)
    supplied = request.headers.get("x-csrf-token", "")
    if len(supplied) != 64 or not hmac.compare_digest(hash_token(supplied, request.app.state.settings), stored_hash):
        raise Problem(403, "csrf_failed", "Valid CSRF token required")


def oidc_subject_prefix(settings):
    return "oidc:" + hashlib.sha256(settings.oidc_issuer_url.encode()).hexdigest() + ":"


def session_digest(token, settings):
    if settings.auth_mode == "oidc":
        token = json.dumps(["shared-session", settings.oidc_issuer_url, settings.oidc_client_id, token])
    return hash_token(token, settings)


async def issue_session(session: AsyncSession, user_id: str, settings: Settings, *, method="local"):
    token = secrets.token_urlsafe(32)
    csrf = csrf_token(token, settings)
    expiry = datetime.now(timezone.utc) + timedelta(seconds=settings.session_ttl_seconds)
    await session.execute(delete(sessions).where(sessions.c.expires_at <= datetime.now(timezone.utc)))
    await session.execute(sessions.insert().values(token_hash=session_digest(token, settings), user_id=user_id, auth_method=method,
                                                  csrf_hash=hash_token(csrf, settings), expires_at=expiry))
    return token, csrf


async def current_user(request: Request, session: AsyncSession = Depends(get_session)):
    from app.auth.permissions import Principal
    token = request.cookies.get(COOKIE_NAME, "")
    if not token or len(token) > 128:
        raise Problem(401, "unauthenticated", "Authentication required")
    row = (await session.execute(select(users, sessions.c.csrf_hash, sessions.c.auth_method).join(sessions, sessions.c.user_id == users.c.id)
        .where(sessions.c.token_hash == session_digest(token, request.app.state.settings),
               sessions.c.expires_at > datetime.now(timezone.utc), users.c.disabled.is_(False),
               users.c.bootstrap_pending.is_(False)))).mappings().one_or_none()
    if row is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    settings = request.app.state.settings
    method = row["auth_method"]
    if settings.auth_mode == "local":
        permitted = method == "local"
    else:
        permitted = (method == "oidc" and row["subject"].startswith(oidc_subject_prefix(settings))
                     or method == "emergency" and row["subject"].startswith("local:")
                     and row["role"] == "admin" and row["id"] == settings.oidc_emergency_user_id)
    if not permitted:
        raise Problem(401, "unauthenticated", "Authentication required")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        validate_csrf(request, row["csrf_hash"])
    return Principal(row["id"], row["email"], row["role"])


def set_session_cookie(response, token, settings):
    response.set_cookie(COOKIE_NAME, token, max_age=settings.session_ttl_seconds, httponly=True,
                        secure=settings.session_cookie_secure, samesite="lax", path=COOKIE_PATH)
