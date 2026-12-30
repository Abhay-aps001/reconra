from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import RequestResponseEndpoint

from app.auth import (
    CSRF_COOKIE,
    CSRF_HEADER,
    SESSION_COOKIE,
    csrf_request_matches,
    sessions,
)
from app.routes.auth import router as auth_router
from app.routes.health import router as health_router
from app.routes.imports import router as imports_router
from app.routes.razorpay import router as razorpay_router
from app.routes.reconcile import router as reconcile_router
from app.routes.runs import router as runs_router

app = FastAPI(title="Reconra API")


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


@app.middleware("http")
async def protect_api(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    path = request.url.path
    method = request.method.upper()
    if path == "/api/health" and method == "GET":
        return _no_store(await call_next(request))
    if path == "/api/auth/csrf" and method == "GET":
        return _no_store(await call_next(request))
    if path == "/api/auth/login" and method == "POST":
        csrf_cookie = request.cookies.get(CSRF_COOKIE)
        csrf_header = request.headers.get(CSRF_HEADER)
        if (
            not csrf_request_matches(csrf_cookie, csrf_header)
            or not sessions.has_valid_preauth_csrf(csrf_cookie or "")
        ):
            return JSONResponse(
                status_code=403,
                content={
                    "code": "CSRF_INVALID",
                    "message": "A valid CSRF token is required.",
                    "recoverable": True,
                },
            )
        return _no_store(await call_next(request))
    if path.startswith("/api/"):
        session_token = request.cookies.get(SESSION_COOKIE)
        session = sessions.get_session(session_token)
        if session is None:
            return _no_store(JSONResponse(
                status_code=401,
                content={
                    "code": "AUTH_REQUIRED",
                    "message": "Authentication is required.",
                    "recoverable": True,
                },
            ))
        request.state.auth_session = session
        if method not in {"GET", "HEAD", "OPTIONS"}:
            csrf_cookie = request.cookies.get(CSRF_COOKIE)
            csrf_header = request.headers.get(CSRF_HEADER)
            if (
                not csrf_request_matches(csrf_cookie, csrf_header)
                or not csrf_request_matches(session.csrf_token, csrf_header)
            ):
                return _no_store(JSONResponse(
                    status_code=403,
                    content={
                        "code": "CSRF_INVALID",
                        "message": "A valid CSRF token is required.",
                        "recoverable": True,
                    },
                ))
    response = await call_next(request)
    return _no_store(response) if path.startswith("/api/") else response


app.include_router(auth_router)
app.include_router(health_router)
app.include_router(imports_router)
app.include_router(reconcile_router)
app.include_router(razorpay_router)
app.include_router(runs_router)
