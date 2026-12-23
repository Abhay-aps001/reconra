from __future__ import annotations

import pytest
from collections.abc import Generator
from fastapi.testclient import TestClient

from app.auth import hash_password, sessions
from app.main import app

TEST_USERNAME = "test-operator"
TEST_PASSWORD = "test-only-password"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)


@pytest.fixture(autouse=True)
def configure_test_auth(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AUTH_USERNAME", TEST_USERNAME)
    monkeypatch.setenv("AUTH_PASSWORD_HASH", TEST_PASSWORD_HASH)
    monkeypatch.setenv("ENVIRONMENT", "test")
    sessions.clear()
    yield
    sessions.clear()


@pytest.fixture
def authenticated_client() -> Generator[TestClient, None, None]:
    with TestClient(app) as client:
        csrf_response = client.get("/api/auth/csrf")
        assert csrf_response.status_code == 200
        csrf_token = csrf_response.json()["csrf_token"]
        login_response = client.post(
            "/api/auth/login",
            json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert login_response.status_code == 200
        client.headers.update({"X-CSRF-Token": login_response.json()["csrf_token"]})
        yield client
