"""Browser-bound OIDC authorization-code flow for a single configured issuer."""
import asyncio
import base64
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus, urlencode, urlsplit
from uuid import uuid4

import httpx
from authlib.oauth2.rfc7636.challenge import create_s256_code_challenge
from authlib.oidc.core import CodeIDToken
from fastapi.responses import RedirectResponse
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import RSAKey
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.api.problems import Problem
from app.auth.audit import record_audit
from app.auth.permissions import ROLE_PERMISSIONS
from app.auth.sessions import oidc_subject_prefix, hash_token, issue_session, set_session_cookie
from app.models.access import oidc_flows, sessions, users

FLOW_COOKIE = "__Host-analytics_oidc"
FLOW_TTL = 300
LANDINGS = {"/", "/overview"}
ROLES = tuple(ROLE_PERMISSIONS)


def unavailable():
    return Problem(503, "oidc_provider_unavailable", "Identity provider unavailable")


def invalid():
    return Problem(401, "oidc_invalid", "Sign-in could not be verified")


def provider_settings(request):
    settings = request.app.state.settings
    if settings.auth_mode != "oidc":
        raise Problem(404, "oidc_disabled", "Provider sign-in is unavailable")
    return settings


async def fetch_json(client, method, url, **kwargs):
    # Uncompressed streaming bounds both bytes read and bytes passed to the parser.
    try:
        async with client.stream(method, url, headers={"Accept-Encoding": "identity"}, **kwargs) as response:
            if response.status_code != 200 or response.headers.get("content-encoding", "identity") != "identity":
                raise unavailable()
            body = bytearray()
            async for chunk in response.aiter_raw(chunk_size=8192):
                if len(body) + len(chunk) > 65536:
                    raise unavailable()
                body.extend(chunk)
            result = json.loads(body)
            if not isinstance(result, dict):
                raise unavailable()
            return result
    except (httpx.HTTPError, ValueError, RecursionError):
        raise unavailable() from None


def provider_client(request):
    return httpx.AsyncClient(transport=getattr(request.app.state, "oidc_transport", None),
                             trust_env=False, follow_redirects=False, timeout=4)


async def discovery(client, issuer):
    document = await fetch_json(client, "GET", issuer.rstrip("/") + "/.well-known/openid-configuration")
    algorithms = document.get("id_token_signing_alg_values_supported")
    if document.get("issuer") != issuer or not isinstance(algorithms, list) or "RS256" not in algorithms:
        raise unavailable()
    for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        endpoint = document.get(name)
        if not isinstance(endpoint, str) or not re.fullmatch(r"[!-~]{1,2048}", endpoint) or "\\" in endpoint:
            raise unavailable()
        try:
            parsed = urlsplit(endpoint)
            if (parsed.scheme != "https" or parsed.netloc != urlsplit(issuer).netloc or not parsed.path
                    or parsed.username is not None or parsed.query or parsed.fragment):
                raise unavailable()
        except ValueError:
            raise unavailable() from None
    return document


def flow_secret(settings, purpose, browser, state):
    return hash_token(json.dumps([settings.oidc_issuer_url, settings.oidc_client_id, settings.oidc_redirect_uri,
                                  purpose, browser, state]), settings)


async def start(request, session, return_to):
    settings = provider_settings(request)
    if return_to not in LANDINGS:
        raise Problem(422, "oidc_return", "Invalid sign-in destination")
    peer = request.client.host if request.client else "unknown"
    if not request.app.state.login_limiter.allow("oidc:" + hash_token(peer, settings)):
        raise Problem(429, "login_rate_limit", "Login attempt limit reached")
    try:
        async with asyncio.timeout(6), provider_client(request) as client:
            metadata = await discovery(client, settings.oidc_issuer_url)
    except TimeoutError:
        raise unavailable() from None
    state, browser = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    await session.execute(select(func.pg_advisory_xact_lock(703209030)))
    await session.execute(delete(oidc_flows).where(oidc_flows.c.expires_at <= now))
    if await session.scalar(select(func.count()).select_from(oidc_flows)) >= 4096:
        raise Problem(429, "oidc_capacity", "Sign-in capacity reached")
    await session.execute(oidc_flows.insert().values(state_hash=hash_token(state, settings),
        browser_hash=hash_token(browser, settings), return_to=return_to, expires_at=now + timedelta(seconds=FLOW_TTL)))
    await session.commit()
    params = {"client_id": settings.oidc_client_id, "redirect_uri": settings.oidc_redirect_uri,
              "response_type": "code", "scope": "openid email", "state": state,
              "nonce": flow_secret(settings, "nonce", browser, state), "code_challenge_method": "S256",
              "code_challenge": create_s256_code_challenge(flow_secret(settings, "pkce", browser, state))}
    response = RedirectResponse(metadata["authorization_endpoint"] + "?" + urlencode(params), status_code=303)
    response.set_cookie(FLOW_COOKIE, browser, max_age=FLOW_TTL, path="/", secure=True, httponly=True, samesite="lax")
    return response


def verify_id_token(token, jwks, settings, nonce):
    try:
        compact = token["id_token"]
        if not isinstance(compact, str) or len(compact) > 16384 or compact.count(".") != 2:
            raise invalid()
        header = json.loads(base64.urlsafe_b64decode(compact.split(".")[0] + "==="))
        if (not isinstance(header, dict) or set(header) - {"alg", "typ", "kid"}
                or header.get("alg") != "RS256" or not isinstance(header.get("kid"), str)):
            raise invalid()
        keys = jwks.get("keys")
        if not isinstance(keys, list) or not 1 <= len(keys) <= 32:
            raise unavailable()
        candidates = [k for k in keys if isinstance(k, dict) and k.get("kid") == header["kid"]
                      and k.get("kty") == "RSA" and k.get("use", "sig") == "sig" and k.get("alg", "RS256") == "RS256"]
        if len(candidates) != 1:
            raise invalid()
        key = candidates[0]
        if not 340 <= len(key["n"]) <= 684 or len(key["e"]) > 8 or "d" in key:
            raise invalid()
        modulus = int.from_bytes(base64.urlsafe_b64decode(key["n"] + "==="), "big")
        if not 2048 <= modulus.bit_length() <= 4096:
            raise invalid()
        signed = jwt.decode(compact, RSAKey.import_key(key), algorithms=["RS256"])
        options = {"iss": {"value": settings.oidc_issuer_url}, "aud": {"value": settings.oidc_client_id}}
        claims = CodeIDToken(signed.claims, signed.header, options,
                             {"nonce": nonce, "client_id": settings.oidc_client_id,
                              "access_token": token.get("access_token")})
        if claims.get("aud") not in (settings.oidc_client_id, [settings.oidc_client_id]):
            raise invalid()  # No additional audiences are configured as trusted.
        if any(type(claims.get(k)) is not int for k in ("exp", "iat")) or (
                "nbf" in claims and type(claims["nbf"]) is not int):
            raise invalid()
        claims.validate()
        if not isinstance(claims["sub"], str) or not re.fullmatch(r"[!-~]{1,255}", claims["sub"]):
            raise invalid()
        groups = claims.get("groups", [])
        if not isinstance(groups, list) or len(groups) > 256 or any(not isinstance(g, str) or len(g) > 128 for g in groups):
            raise invalid()
        return claims
    except (JoseError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise invalid() from None


async def reconcile(session, settings, claims, request_id):
    subject = oidc_subject_prefix(settings) + hashlib.sha256(claims["sub"].encode()).hexdigest()
    mapped = max((settings.oidc_group_roles.get(g, "viewer") for g in claims.get("groups", [])),
                 key=ROLES.index, default="viewer")
    # Serialize with account administration, including first-time provisioning and email conflict checks.
    await session.execute(select(func.pg_advisory_xact_lock(703209005)))
    row = (await session.execute(select(users).where(users.c.subject == subject).with_for_update())).mappings().one_or_none()
    if row is None:
        email = claims.get("email")
        email = email.lower() if isinstance(email, str) else None
        if (claims.get("email_verified") is not True or not isinstance(email, str) or len(email) > 320
                or not re.fullmatch(r"[^@\s\x00-\x1f]+@[^@\s\x00-\x1f]+", email)):
            raise invalid()
        ident = uuid4().hex
        created = await session.scalar(insert(users).values(id=ident, subject=subject, email=email,
            role=mapped, oidc_mapped_role=mapped).on_conflict_do_nothing().returning(users.c.id))
        if created is None:
            raise Problem(403, "oidc_account_unavailable", "Provider account unavailable")
        await record_audit(session, actor_id=ident, action="auth.oidc_provision", target="user:" + ident,
                           request_id=request_id, after={"role": mapped})
        return ident
    if row["disabled"]:
        raise Problem(403, "oidc_account_unavailable", "Provider account unavailable")
    role = min(mapped, row["oidc_role_cap"] or "admin", key=ROLES.index)
    if mapped != row["oidc_mapped_role"] or role != row["role"]:
        await session.execute(update(users).where(users.c.id == row["id"]).values(role=role, oidc_mapped_role=mapped))
    if role != row["role"]:
        await session.execute(delete(sessions).where(sessions.c.user_id == row["id"]))
        await record_audit(session, actor_id=row["id"], action="auth.oidc_role", target="user:" + row["id"],
                           request_id=request_id, before={"role": row["role"]}, after={"role": role})
    return row["id"]


async def callback(request, session):
    settings = provider_settings(request)
    if len(request.scope["query_string"]) > 8192:
        raise invalid()
    params = request.query_params
    state = params.get("state", "")
    browser = request.cookies.get(FLOW_COOKIE, "")
    if (not re.fullmatch(r"[A-Za-z0-9_-]{43}", state) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", browser)
            or len(params.getlist("state")) != 1):
        raise invalid()
    landing = await session.scalar(delete(oidc_flows).where(oidc_flows.c.state_hash == hash_token(state, settings),
        oidc_flows.c.browser_hash == hash_token(browser, settings), oidc_flows.c.expires_at > func.now()
        ).returning(oidc_flows.c.return_to))
    await session.commit()  # Consume before contacting the provider, including failures and concurrent callbacks.
    code = params.get("code", "")
    if (landing not in LANDINGS or len(params.getlist("code")) != 1 or "error" in params
            or not re.fullmatch(r"[!-~]{1,2048}", code)
            or params.getlist("iss") not in ([], [settings.oidc_issuer_url])):
        raise invalid()
    try:
        async with asyncio.timeout(10), provider_client(request) as client:
            metadata = await discovery(client, settings.oidc_issuer_url)
            auth = httpx.BasicAuth(quote_plus(settings.oidc_client_id), quote_plus(settings.oidc_client_secret.get_secret_value()))
            token = await fetch_json(client, "POST", metadata["token_endpoint"], auth=auth, data={
                "grant_type": "authorization_code", "code": code, "redirect_uri": settings.oidc_redirect_uri,
                "code_verifier": flow_secret(settings, "pkce", browser, state)})
            jwks = await fetch_json(client, "GET", metadata["jwks_uri"])
    except TimeoutError:
        raise unavailable() from None
    claims = verify_id_token(token, jwks, settings, flow_secret(settings, "nonce", browser, state))
    ident = await reconcile(session, settings, claims, request.state.request_id)
    opaque, _ = await issue_session(session, ident, settings, method="oidc")
    await record_audit(session, actor_id=ident, action="auth.oidc_login", target="user:" + ident,
                       request_id=request.state.request_id)
    await session.commit()
    response = RedirectResponse(landing, status_code=303)
    response.delete_cookie(FLOW_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    set_session_cookie(response, opaque, settings)
    return response
