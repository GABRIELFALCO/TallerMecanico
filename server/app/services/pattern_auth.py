from datetime import datetime, timedelta, timezone
import hashlib
import hmac

from fastapi import HTTPException

from app.config import get_settings
from app.repositories import Repositories
from app.security import hash_password, verify_password
from app.services.rate_limit import add_rate_attempt, check_rate_limit, clear_rate_limit
from shared.db.models import LoginPatternChallenge, User

PATTERN_CHALLENGE_SECONDS = 5 * 60
PATTERN_ATTEMPTS = 3


def _pattern_hash(pattern: str) -> str:
    """Pepper the low-entropy pattern before Argon2 so a DB dump alone is insufficient."""
    secret = get_settings().jwt_secret.encode()
    peppered = hmac.new(secret, f"login-pattern:{pattern}".encode(), hashlib.sha256).hexdigest()
    return hash_password(peppered)


def _verify_pattern(pattern: str, encoded: str) -> bool:
    secret = get_settings().jwt_secret.encode()
    peppered = hmac.new(secret, f"login-pattern:{pattern}".encode(), hashlib.sha256).hexdigest()
    return verify_password(peppered, encoded)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def begin_pattern_challenge(repos: Repositories, user: User, now: datetime | None = None) -> dict:
    now = now or now_utc()
    purpose = "verify" if user.pattern_hash else "enroll"
    scope = "pattern-verify" if purpose == "verify" else "pattern-enroll"
    check_rate_limit(repos, scope, user.id, now)
    repos.auth.invalidate_pattern_challenges(user.id, now)
    challenge = LoginPatternChallenge(
        user_id=user.id,
        purpose=purpose,
        expires_at=now + timedelta(seconds=PATTERN_CHALLENGE_SECONDS),
    )
    repos.auth.add_pattern_challenge(challenge)
    return {
        "challenge_id": challenge.id,
        "expires_in": PATTERN_CHALLENGE_SECONDS,
        "requires_pattern_enrollment": purpose == "enroll",
        "requires_pattern": purpose == "verify",
    }


def _get_valid_challenge(repos: Repositories, challenge_id: str, purpose: str, now: datetime) -> LoginPatternChallenge:
    challenge = repos.auth.get_pattern_challenge(challenge_id)
    expires_at = challenge.expires_at if challenge else None
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        not challenge
        or challenge.purpose != purpose
        or challenge.used_at is not None
        or not expires_at
        or expires_at <= now
    ):
        raise HTTPException(status_code=400, detail="La solicitud venció o ya se utilizó. Inicia sesión de nuevo.")
    if not challenge.user.is_active:
        raise HTTPException(status_code=403, detail="Tu cuenta está desactivada. Contacta al administrador.")
    return challenge


def _record_failure(repos: Repositories, user: User, scope: str, now: datetime) -> None:
    attempts = add_rate_attempt(repos, scope, user.id, now)
    repos.commit()
    if attempts >= PATTERN_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Patrón incorrecto. Se bloquearon los intentos durante 15 minutos.")
    raise HTTPException(status_code=401, detail="El patrón no coincide.")


def enroll_pattern(repos: Repositories, challenge_id: str, pattern: str, confirmation: str, now: datetime | None = None) -> User:
    now = now or now_utc()
    challenge = _get_valid_challenge(repos, challenge_id, "enroll", now)
    user = challenge.user
    if user.pattern_hash:
        raise HTTPException(status_code=409, detail="Esta cuenta ya tiene un patrón. Inicia sesión para verificarlo.")
    check_rate_limit(repos, "pattern-enroll", user.id, now)
    if not hmac.compare_digest(pattern, confirmation):
        _record_failure(repos, user, "pattern-enroll", now)
    if not repos.auth.consume_pattern_challenge(challenge.id, "enroll", now):
        raise HTTPException(status_code=400, detail="La solicitud venció o ya se utilizó. Inicia sesión de nuevo.")
    user.pattern_hash = _pattern_hash(pattern)
    repos.auth.invalidate_pattern_challenges(user.id, now)
    clear_rate_limit(repos, "pattern-enroll", user.id)
    return user


def verify_pattern(repos: Repositories, challenge_id: str, pattern: str, now: datetime | None = None) -> User:
    now = now or now_utc()
    challenge = _get_valid_challenge(repos, challenge_id, "verify", now)
    user = challenge.user
    if not user.pattern_hash:
        raise HTTPException(status_code=409, detail="Esta cuenta todavía no tiene un patrón configurado. Inicia sesión para registrarlo.")
    check_rate_limit(repos, "pattern-verify", user.id, now)
    if not _verify_pattern(pattern, user.pattern_hash):
        _record_failure(repos, user, "pattern-verify", now)
    if not repos.auth.consume_pattern_challenge(challenge.id, "verify", now):
        raise HTTPException(status_code=400, detail="La solicitud venció o ya se utilizó. Inicia sesión de nuevo.")
    clear_rate_limit(repos, "pattern-verify", user.id)
    return user
