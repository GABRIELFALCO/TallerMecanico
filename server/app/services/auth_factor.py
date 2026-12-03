from datetime import datetime, timedelta, timezone
import hmac

from fastapi import HTTPException

from app.repositories import Repositories
from app.security import hash_otp_code, hash_rate_limit_key, new_otp_code
from app.services.whatsapp import ensure_whatsapp_configured, send_authentication_code
from shared.db.models import User, WhatsAppOtpChallenge

OTP_LIFETIME_SECONDS = 5 * 60
RATE_WINDOW_SECONDS = 15 * 60
LOCKOUT_SECONDS = 15 * 60
MAX_ATTEMPTS = 3


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def normalize_phone(phone: str) -> str:
    digits = "".join(character for character in phone if character.isdigit())
    return f"52{digits}" if len(digits) == 10 else digits


def masked_phone(phone: str) -> str:
    return f"••••••{phone[-4:]}"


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


def start_challenge(repos: Repositories, user: User, phone: str, now: datetime | None = None) -> dict:
    now = now or now_utc()
    ensure_whatsapp_configured()
    normalized_phone = normalize_phone(phone)
    send_key = check_rate_limit(repos, "whatsapp-send", normalized_phone, now)
    send_limit = repos.auth.get_rate_limit(send_key)
    if send_limit and as_utc(send_limit.window_started_at) and as_utc(send_limit.window_started_at) > now - timedelta(seconds=RATE_WINDOW_SECONDS):
        if send_limit.attempts >= MAX_ATTEMPTS:
            raise HTTPException(status_code=429, detail="Ya se enviaron 3 códigos a ese teléfono. Inténtalo en 15 minutos.")
    repos.auth.increment_rate_limit(send_key, now, RATE_WINDOW_SECONDS, MAX_ATTEMPTS + 1, 0)
    code = new_otp_code()
    repos.auth.invalidate_otp_challenges(user.id, now)
    challenge = WhatsAppOtpChallenge(
        user_id=user.id,
        code_hash="",
        expires_at=now + timedelta(seconds=OTP_LIFETIME_SECONDS),
    )
    # Flush assigns the opaque ID before hashing; plaintext is never persisted.
    repos.auth.add_otp_challenge(challenge)
    challenge.code_hash = hash_otp_code(challenge.id, code)
    # Persistir el contador y el desafío antes de llamar a Meta evita que un timeout
    # de red permita repetir envíos ilimitados al revertirse la transacción.
    repos.commit()
    send_authentication_code(normalized_phone, code)
    return {
        "challenge_id": challenge.id,
        "masked_phone": masked_phone(normalized_phone),
        "expires_in": OTP_LIFETIME_SECONDS,
        "requires_phone_enrollment": False,
    }


def verify_challenge(repos: Repositories, challenge: WhatsAppOtpChallenge, code: str, now: datetime) -> User:
    if challenge.used_at is not None or (as_utc(challenge.expires_at) or now) <= now:
        raise HTTPException(status_code=400, detail="El código venció o ya se utilizó. Solicita uno nuevo.")
    if not challenge.user.is_active:
        raise HTTPException(status_code=403, detail="Tu cuenta está desactivada. Contacta al administrador.")
    key = check_rate_limit(repos, "whatsapp-verify", challenge.user_id, now)
    if not hmac.compare_digest(challenge.code_hash, hash_otp_code(challenge.id, code)):
        attempts = add_rate_attempt(repos, "whatsapp-verify", challenge.user_id, now)
        if attempts >= MAX_ATTEMPTS:
            repos.commit()
            raise HTTPException(status_code=429, detail="Código incorrecto. Se bloquearon los intentos durante 15 minutos.")
        repos.commit()
        raise HTTPException(status_code=401, detail=f"El código no es correcto. Te quedan {MAX_ATTEMPTS - attempts} intentos.")
    challenge.used_at = now
    challenge.user.whatsapp_phone_verified_at = challenge.user.whatsapp_phone_verified_at or now
    clear_rate_limit(repos, "whatsapp-verify", challenge.user_id)
    return challenge.user
