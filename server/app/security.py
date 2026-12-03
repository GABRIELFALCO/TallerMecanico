import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.config import get_settings

hasher = PasswordHasher()  # argon2-cffi defaults to Argon2id
settings = get_settings()


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return hasher.check_needs_rehash(password_hash)


def create_session_token(user_id: str, session_id: str) -> tuple[str, datetime]:
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.session_hours)
    payload = {"sub": user_id, "sid": session_id, "exp": expires_at, "type": "session"}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm), expires_at


def decode_session_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def new_session_id() -> str:
    return str(uuid.uuid4())


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def new_customer_registration_token() -> str:
    return secrets.token_urlsafe(32)


def hash_customer_registration_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(challenge_id: str, code: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"otp:{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def hash_rate_limit_key(scope: str, value: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"rate:{scope}:{value}".encode(), hashlib.sha256).hexdigest()


def csrf_matches(cookie_token: str | None, header_token: str | None) -> bool:
    if not cookie_token or not header_token:
        return False
    return secrets.compare_digest(cookie_token, header_token)


def fingerprint_csrf(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
