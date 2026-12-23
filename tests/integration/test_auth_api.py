from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.auth import CSRF_COOKIE, SESSION_COOKIE
from app.main import app

TEST_PASSWORD = "test-only-password"
TEST_USERNAME = "test-operator"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/import/inspect"),
        ("POST", "/api/import/import-1/validate"),
        ("POST", "/api/import/import-1/reconcile"),
        ("POST", "/api/reconcile/demo"),
        ("POST", "/api/reconcile"),
        ("POST", "/api/razorpay/sync"),
        ("POST", "/api/runs/run-1/exceptions/exception-1/approve"),
        ("POST", "/api/runs/run-1/exceptions/exception-1/reject"),
        ("GET", "/api/runs/run-1"),
        ("GET", "/api/runs/run-1/artifacts/audit_log.json"),
    ],
)
def test_protected_endpoints_reject_unauthenticated_requests(method: str, path: str) -> None:
    response = TestClient(app).request(method, path)

    assert response.status_code == 401
    assert response.json()["code"] == "AUTH_REQUIRED"


def test_health_remains_public() -> None:
    response = TestClient(app).get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_rejects_invalid_credentials_without_creating_a_session() -> None:
    client = TestClient(app)
    csrf_token = client.get("/api/auth/csrf").json()["csrf_token"]

    response = client.post(
        "/api/auth/login",
        json={"username": TEST_USERNAME, "password": "wrong-password"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_CREDENTIALS"
    assert SESSION_COOKIE not in client.cookies


def test_login_sets_secure_session_cookie_and_rotates_csrf_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    client = TestClient(app, base_url="https://testserver")
    initial_csrf = client.get("/api/auth/csrf").json()["csrf_token"]

    response = client.post(
        "/api/auth/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": initial_csrf},
    )

    assert response.status_code == 200
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(cookie for cookie in cookies if cookie.startswith(SESSION_COOKIE))
    csrf_cookie = next(cookie for cookie in cookies if cookie.startswith(CSRF_COOKIE))
    assert "httponly" in session_cookie.lower()
    assert "secure" in session_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()
    assert "httponly" in csrf_cookie.lower()
    assert response.json()["csrf_token"] != initial_csrf
    assert client.get("/api/auth/session").status_code == 200


def test_login_requires_csrf_token() -> None:
    response = TestClient(app).post(
        "/api/auth/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_INVALID"


def test_authenticated_mutations_require_a_valid_csrf_token(
    authenticated_client: TestClient,
) -> None:
    missing = TestClient(app)
    missing.cookies.update(authenticated_client.cookies)
    response = missing.post("/api/reconcile/demo")
    invalid = authenticated_client.post(
        "/api/reconcile/demo",
        headers={"X-CSRF-Token": "invalid-token"},
    )

    assert response.status_code == 403
    assert invalid.status_code == 403
    assert response.json()["code"] == "CSRF_INVALID"
    assert invalid.json()["code"] == "CSRF_INVALID"


def test_logout_invalidates_session(authenticated_client: TestClient) -> None:
    logout = authenticated_client.post("/api/auth/logout")

    assert logout.status_code == 204
    assert authenticated_client.get("/api/auth/session").status_code == 401
    assert authenticated_client.post("/api/reconcile/demo").status_code == 401


def test_login_fails_closed_when_authentication_is_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUTH_USERNAME")
    monkeypatch.delenv("AUTH_PASSWORD_HASH")
    client = TestClient(app)
    csrf_token = client.get("/api/auth/csrf").json()["csrf_token"]

    response = client.post(
        "/api/auth/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 503
    assert response.json()["code"] == "AUTH_NOT_CONFIGURED"
