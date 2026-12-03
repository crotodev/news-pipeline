"""Typed local-login, session and authenticated identity endpoints."""
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.problems import Problem
from app.auth import oidc
from app.auth.audit import record_audit
from app.auth.local import hash_password, verify_password
from app.auth.permissions import Principal, ROLE_PERMISSIONS, require_permission
from app.auth.sessions import (COOKIE_NAME, COOKIE_PATH, csrf_token, current_user, hash_token,
                               issue_session, session_digest, set_session_cookie, validate_origin)
from app.db import get_session
from app.models.access import sessions, user_preferences, users

router = APIRouter(prefix="/api/v1")


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: SecretStr = Field(min_length=1, max_length=256)
    new_password: SecretStr | None = Field(default=None, min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower()


class UserResponse(BaseModel):
    id: str
    email: str
    role: str


class IdentityResponse(BaseModel):
    request_id: str
    user: UserResponse
    permissions: list[str]
    timezone: str
    theme: str | None = None
    density: str = 'comfortable'
    csrf_token: str


class SessionResponse(BaseModel):
    request_id: str
    csrf_token: str


class LogoutResponse(BaseModel):
    request_id: str
    status: str


@router.post("/auth/login", response_model=SessionResponse)
async def login(body: LoginRequest, request: Request, response: Response,
                session: AsyncSession = Depends(get_session)):
    settings = request.app.state.settings
    validate_origin(request)
    emergency = settings.auth_mode == "oidc"
    if emergency and not settings.oidc_emergency_user_id:
        raise Problem(403, "local_login_unavailable", "Local login is unavailable")
    peer = request.client.host if request.client else "unknown"
    limiter = request.app.state.login_limiter
    # Never retain raw account names or trust user-controlled forwarding headers.
    if not limiter.allow("ip:" + hash_token(peer, settings)) or not limiter.allow("email:" + hash_token(body.email, settings)):
        raise Problem(429, "login_rate_limit", "Login attempt limit reached",
                      headers={"Retry-After": str(settings.login_rate_window_seconds)})
    row = (await session.execute(select(users).where(users.c.email == body.email).with_for_update())).mappings().one_or_none()
    valid = await run_in_threadpool(verify_password, row["password_hash"] if row else None,
                                   body.password.get_secret_value())
    if (not valid or row is None or row["disabled"] or not row["subject"].startswith("local:")
            or emergency and (row["id"] != settings.oidc_emergency_user_id or row["role"] != "admin"
                              or row["bootstrap_pending"])):
        raise Problem(401, "invalid_credentials", "Invalid credentials")
    if row["bootstrap_pending"]:
        if body.new_password is None:
            raise Problem(422, "bootstrap_password_required", "Choose a new password to consume the bootstrap secret")
        if body.new_password.get_secret_value() == body.password.get_secret_value():
            raise Problem(422, "bootstrap_password_required", "Choose a different password to consume the bootstrap secret")
        digest = await run_in_threadpool(hash_password, body.new_password.get_secret_value())
        await session.execute(update(users).where(users.c.id == row["id"]).values(password_hash=digest, bootstrap_pending=False))
        await record_audit(session, actor_id=row["id"], action="auth.bootstrap_consumed", target="user:" + row["id"],
                           request_id=request.state.request_id, after={"bootstrap_pending": False})
    elif body.new_password is not None:
        raise Problem(422, "password_change_unavailable", "Password replacement is only available for bootstrap")
    token, csrf = await issue_session(session, row["id"], settings, method="emergency" if emergency else "local")
    await record_audit(session, actor_id=row["id"], action="auth.emergency_login" if emergency else "auth.login", target="user:" + row["id"],
                       request_id=request.state.request_id)
    await session.commit()
    set_session_cookie(response, token, settings)
    return SessionResponse(request_id=request.state.request_id, csrf_token=csrf)


@router.get("/auth/oidc/start", status_code=303, response_class=Response)
async def start_oidc(request: Request, return_to: str = "/overview", session: AsyncSession = Depends(get_session)):
    return await oidc.start(request, session, return_to)


@router.get("/auth/oidc/callback", status_code=303, response_class=Response)
async def finish_oidc(request: Request, session: AsyncSession = Depends(get_session)):
    return await oidc.callback(request, session)


@router.post("/auth/logout", response_model=LogoutResponse)
async def logout(request: Request, response: Response, principal: Principal = Depends(current_user),
                 session: AsyncSession = Depends(get_session)):
    await session.execute(delete(sessions).where(sessions.c.token_hash == session_digest(request.cookies[COOKIE_NAME], request.app.state.settings)))
    await record_audit(session, actor_id=principal.id, action="auth.logout", target="user:" + principal.id,
                       request_id=request.state.request_id)
    await session.commit()
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, httponly=True,
                           secure=request.app.state.settings.session_cookie_secure, samesite="lax")
    return LogoutResponse(request_id=request.state.request_id, status="ok")


@router.get("/me", response_model=IdentityResponse)
async def me(request: Request, principal: Principal = Depends(require_permission("read")),
             session: AsyncSession = Depends(get_session)):
    prefs = (await session.execute(select(user_preferences.c.timezone, user_preferences.c.theme, user_preferences.c.preferences)
                                   .where(user_preferences.c.user_id == principal.id))).mappings().one_or_none()
    return IdentityResponse(request_id=request.state.request_id,
        user=UserResponse(id=principal.id, email=principal.email, role=principal.role),
        permissions=list(ROLE_PERMISSIONS[principal.role]), timezone=prefs["timezone"] if prefs else "UTC",
        theme=prefs["theme"] if prefs else None, density=prefs["preferences"].get("density", "comfortable") if prefs else "comfortable",
        csrf_token=csrf_token(request.cookies[COOKIE_NAME], request.app.state.settings))
