"""Typed, secret-free API problems and per-request correlation."""
from ipaddress import ip_address
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.routing import get_route_path


class ProblemBody(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    request_id: str
    errors: list[dict[str, str]] | None = None
    stale: bool | None = None


class Problem(Exception):
    def __init__(self, status: int, code: str, detail: str, *, headers=None):
        self.status, self.code, self.detail, self.headers = status, code, detail, headers


def problem_response(request, status, code, detail, *, errors=None, headers=None, stale=None):
    titles = {401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 422: "Unprocessable Content",
              429: "Too Many Requests", 503: "Service Unavailable", 500: "Internal Server Error"}
    body = ProblemBody(type=f"urn:news-analytics:problem:{code}", title=titles.get(status, "Request Failed"),
                       status=status, detail=detail, request_id=request.state.request_id, errors=errors, stale=stale)
    return JSONResponse(status_code=status, content=body.model_dump(exclude_none=True),
                        headers=headers, media_type="application/problem+json")


def install_problems(app: FastAPI):
    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = uuid4().hex
        path = get_route_path(request.scope)
        settings = request.app.state.settings
        if settings.auth_mode == "oidc" and path not in {"/health", "/ready"}:
            # Run Uvicorn with --no-proxy-headers so client is the direct transport peer.
            try:
                proxy = request.client is not None and ip_address(request.client.host) in settings.trusted_proxy_ips
            except ValueError:
                proxy = False
            secure = request.scope["scheme"] == "https"
            if proxy:
                secure = request.headers.getlist("x-forwarded-proto") == ["https"]
            if not secure:
                response = problem_response(request, 403, "https_required", "HTTPS is required")
                response.headers.update({"X-Request-ID": request.state.request_id, "Cache-Control": "no-store"})
                return response
        try:
            response = await call_next(request)
        except Exception:
            # Do not let credential-bearing internal exceptions reach a server trace.
            response = problem_response(request, 500, "internal_error", "Request failed")
        response.headers["X-Request-ID"] = request.state.request_id
        if path.startswith(("/api/", "/internal/")):
            response.headers["Cache-Control"] = "no-store"
        if path == "/api/v1/me" and response.status_code in (200, 401):
            mode = settings.auth_mode
            if mode == "oidc" and settings.oidc_emergency_user_id:
                mode = "oidc-emergency"
            response.headers["X-Analytics-Sign-In"] = mode
        if path.startswith("/api/v1/auth/oidc/"):
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(Problem)
    async def handle_problem(request, error):
        return problem_response(request, error.status, error.code, error.detail, headers=error.headers,
                                stale=True if error.status == 503 and get_route_path(request.scope).startswith("/api/v1/analytics") else None)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request, error):
        # Never serialize Pydantic's input/context, which may contain passwords.
        errors = [{"field": ".".join(str(p) for p in e["loc"]), "code": e["type"]} for e in error.errors()]
        return problem_response(request, 422, "validation", "Request validation failed", errors=errors)

    @app.exception_handler(SQLAlchemyError)
    async def handle_database(request, error):
        return problem_response(request, 503, "dependency_unavailable", "Database unavailable",
                                stale=True if get_route_path(request.scope).startswith(("/api/v1/articles", "/api/v1/analytics")) else None)

    @app.exception_handler(HTTPException)
    async def handle_http(request, error):
        return problem_response(request, error.status_code, "http_error", "Request could not be completed")
