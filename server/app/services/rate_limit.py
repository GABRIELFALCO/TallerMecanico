from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.repositories import Repositories
from app.security import hash_rate_limit_key

RATE_WINDOW_SECONDS = 15 * 60
LOCKOUT_SECONDS = 15 * 60
MAX_ATTEMPTS = 3


def as_utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def normalize_phone(phone: str) -> str:
    digits = "".join(character for character in phone if character.isdigit())
    return f"52{digits}" if len(digits) == 10 else digits


def check_rate_limit(repos: Repositories, scope: str, subject: str, now: datetime) -> str:
    key = hash_rate_limit_key(scope, subject)
    limit = repos.auth.get_rate_limit(key)
    blocked_until = as_utc(limit.blocked_until) if limit else None
    if blocked_until and blocked_until > now:
        raise HTTPException(status_code=429, detail="Se alcanzó el límite de intentos. Inténtalo de nuevo en 15 minutos.")
    return key


def add_rate_attempt(repos: Repositories, scope: str, subject: str, now: datetime) -> int:
    row = repos.auth.increment_rate_limit(
        hash_rate_limit_key(scope, subject), now, RATE_WINDOW_SECONDS, MAX_ATTEMPTS, LOCKOUT_SECONDS
    )
    return row.attempts


def clear_rate_limit(repos: Repositories, scope: str, subject: str) -> None:
    repos.auth.clear_rate_limit(hash_rate_limit_key(scope, subject))
