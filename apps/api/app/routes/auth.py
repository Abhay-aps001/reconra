from time import time

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import (
    CSRF_COOKIE,
    PREAUTH_CSRF_TTL_SECONDS,
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    configured_credentials,
    credentials_match,
    secure_cookies,
    sessions,
)

router = APIRouter(prefix="/api/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=1, max_length=1024)


def _set_csrf_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        key=CSRF_COOKIE,
        value=token,
        max_age=max_age,
        path="/api",
        secure=secure_cookies(),
        httponly=True,
        samesite="lax",
    )


@router.get("/csrf")
def csrf_token(request: Request, response: Response) -> dict[str, str]:
    session = sessions.get_session(request.cookies.get(SESSION_COOKIE))
    if session is not None:
        token = session.csrf_token
        max_age = max(0, int(session.expires_at - time()))
    else:
        token = sessions.issue_preauth_csrf()
        max_age = PREAUTH_CSRF_TTL_SECONDS
    _set_csrf_cookie(response, token, max_age)
    return {"csrf_token": token}


@router.post("/login")
def login(body: LoginRequest) -> JSONResponse:
    if configured_credentials() is None:
        return JSONResponse(
            status_code=503,
            content={
                "code": "AUTH_NOT_CONFIGURED",
                "message": "Authentication is not configured on the server.",
                "recoverable": False,
            },
        )
    if not credentials_match(body.username, body.password):
        return JSONResponse(
            status_code=401,
            content={
                "code": "INVALID_CREDENTIALS",
                "message": "The username or password is incorrect.",
                "recoverable": True,
            },
        )

    token, session = sessions.create_session()
    response = JSONResponse(
        content={"authenticated": True, "csrf_token": session.csrf_token}
    )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        path="/api",
        secure=secure_cookies(),
        httponly=True,
        samesite="lax",
    )
    _set_csrf_cookie(response, session.csrf_token, SESSION_TTL_SECONDS)
    return response


@router.get("/session")
def current_session(request: Request) -> dict[str, object]:
    session = getattr(request.state, "auth_session")
    return {"authenticated": True, "csrf_token": session.csrf_token}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> Response:
    sessions.revoke_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/api",
        secure=secure_cookies(),
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE,
        path="/api",
        secure=secure_cookies(),
        httponly=True,
        samesite="lax",
    )
    response.status_code = 204
    return response
