from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from threading import RLock
from time import time

SESSION_COOKIE = "reconra_session"
CSRF_COOKIE = "reconra_csrf"
CSRF_HEADER = "X-CSRF-Token"
SESSION_TTL_SECONDS = 8 * 60 * 60
PREAUTH_CSRF_TTL_SECONDS = 10 * 60
PASSWORD_HASH_ITERATIONS = 600_000


@dataclass(frozen=True)
class AuthSession:
    csrf_token: str
    expires_at: float


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, AuthSession] = {}
        self._preauth_csrf_tokens: dict[str, float] = {}
        self._lock = RLock()

    @staticmethod
    def _key(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create_session(self) -> tuple[str, AuthSession]:
        token = secrets.token_urlsafe(32)
        session = AuthSession(
            csrf_token=secrets.token_urlsafe(32),
            expires_at=time() + SESSION_TTL_SECONDS,
        )
        with self._lock:
            self._sessions[self._key(token)] = session
        return token, session

    def get_session(self, token: str | None) -> AuthSession | None:
        if not token:
            return None
        key = self._key(token)
        with self._lock:
            session = self._sessions.get(key)
            if session is None:
                return None
            if session.expires_at <= time():
                del self._sessions[key]
                return None
            return session

    def revoke_session(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._sessions.pop(self._key(token), None)

    def issue_preauth_csrf(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._discard_expired_preauth_tokens()
            self._preauth_csrf_tokens[self._key(token)] = time() + PREAUTH_CSRF_TTL_SECONDS
        return token

    def has_valid_preauth_csrf(self, token: str) -> bool:
        key = self._key(token)
        with self._lock:
            self._discard_expired_preauth_tokens()
            expires_at = self._preauth_csrf_tokens.get(key)
            return expires_at is not None and expires_at > time()

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._preauth_csrf_tokens.clear()

    def _discard_expired_preauth_tokens(self) -> None:
        now = time()
        expired = [
            key for key, expires_at in self._preauth_csrf_tokens.items() if expires_at <= now
        ]
        for key in expired:
            del self._preauth_csrf_tokens[key]


sessions = SessionStore()


def _decode_base64url(value: str) -> bytes:
    return base64.b64decode(
        value + "=" * (-len(value) % 4),
        altchars=b"-_",
        validate=True,
    )


def hash_password(password: str, salt: bytes | None = None) -> str:
    password_salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        password_salt,
        PASSWORD_HASH_ITERATIONS,
    )
    encoded_salt = base64.urlsafe_b64encode(password_salt).decode("ascii").rstrip("=")
    encoded_digest = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${encoded_salt}${encoded_digest}"


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, digest_text = encoded_hash.split("$", maxsplit=3)
        iterations = int(iterations_text)
        salt = _decode_base64url(salt_text)
        expected = _decode_base64url(digest_text)
    except (ValueError, binascii.Error):
        return False
    if (
        algorithm != "pbkdf2_sha256"
        or not 600_000 <= iterations <= 2_000_000
        or len(salt) < 16
        or len(expected) != hashlib.sha256().digest_size
    ):
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def configured_credentials() -> tuple[str, str] | None:
    username = os.getenv("AUTH_USERNAME")
    password_hash = os.getenv("AUTH_PASSWORD_HASH")
    if not username or not password_hash:
        return None
    return username, password_hash


def credentials_match(username: str, password: str) -> bool | None:
    configured = configured_credentials()
    if configured is None:
        return None
    expected_username, password_hash = configured
    username_matches = hmac.compare_digest(
        username.encode("utf-8"),
        expected_username.encode("utf-8"),
    )
    password_matches = verify_password(password, password_hash)
    return username_matches and password_matches


def secure_cookies() -> bool:
    return os.getenv("ENVIRONMENT", "development").lower() not in {
        "development",
        "local",
        "test",
    }


def csrf_request_matches(cookie_token: str | None, header_token: str | None) -> bool:
    return bool(
        cookie_token
        and header_token
        and hmac.compare_digest(
            cookie_token.encode("utf-8"),
            header_token.encode("utf-8"),
        )
    )
