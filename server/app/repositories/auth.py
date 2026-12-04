from datetime import datetime, timedelta

from sqlalchemy import case, delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, joinedload

from shared.db.models import AuthRateLimit, CustomerRegistrationInvitation, LoginPatternChallenge, Membership, User, UserSession, WhatsAppOtpChallenge


class AuthRepository:
    """Persistencia de usuarios y sesiones; no contiene reglas de autorización."""

    def __init__(self, db: Session):
        self.db = db

    def find_user_by_email(self, email: str) -> User | None:
        return self.db.query(User).filter(User.email == email).first()

    def get_user(self, user_id: str) -> User | None:
        return self.db.get(User, user_id)

    def list_memberships(self, user_id: str) -> list[Membership]:
        return (
            self.db.query(Membership)
            .options(joinedload(Membership.role), joinedload(Membership.workshop))
            .filter(Membership.user_id == user_id, Membership.is_active.is_(True))
            .all()
        )

    def add_user(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    def get_session(self, session_id: str | None) -> UserSession | None:
        return self.db.get(UserSession, session_id) if session_id else None

    def add_session(self, session: UserSession) -> UserSession:
        self.db.add(session)
        self.db.flush()
        return session

    def revoke_session(self, session: UserSession, revoked_at: datetime) -> None:
        session.revoked_at = revoked_at

    def update_password_hash(self, user: User, password_hash: str) -> None:
        user.password_hash = password_hash

    def update_pending_customer_account(self, user: User, full_name: str, email: str, phone: str, password_hash: str | None = None) -> None:
        user.full_name = full_name
        user.email = email
        user.whatsapp_phone = phone
        if password_hash is not None:
            user.password_hash = password_hash
        user.is_verified = True

    def sync_pending_customer_account(self, user: User, full_name: str, email: str, phone: str) -> None:
        user.full_name = full_name
        user.email = email
        user.whatsapp_phone = phone

    def add_pattern_challenge(self, challenge: LoginPatternChallenge) -> LoginPatternChallenge:
        self.db.add(challenge)
        self.db.flush()
        return challenge

    def get_pattern_challenge(self, challenge_id: str) -> LoginPatternChallenge | None:
        return self.db.get(LoginPatternChallenge, challenge_id)

    def consume_pattern_challenge(self, challenge_id: str, purpose: str, now: datetime) -> bool:
        result = self.db.execute(
            update(LoginPatternChallenge)
            .where(
                LoginPatternChallenge.id == challenge_id,
                LoginPatternChallenge.purpose == purpose,
                LoginPatternChallenge.used_at.is_(None),
                LoginPatternChallenge.expires_at > now,
            )
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    def invalidate_pattern_challenges(self, user_id: str, now: datetime) -> None:
        self.db.execute(
            update(LoginPatternChallenge)
            .where(LoginPatternChallenge.user_id == user_id, LoginPatternChallenge.used_at.is_(None))
            .values(used_at=now)
        )

    def revoke_user_sessions(self, user_id: str, now: datetime) -> None:
        self.db.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def add_otp_challenge(self, challenge: WhatsAppOtpChallenge) -> WhatsAppOtpChallenge:
        self.db.add(challenge)
        self.db.flush()
        return challenge

    def get_otp_challenge(self, challenge_id: str) -> WhatsAppOtpChallenge | None:
        return self.db.get(WhatsAppOtpChallenge, challenge_id)

    def invalidate_otp_challenges(self, user_id: str, now: datetime) -> None:
        self.db.execute(
            update(WhatsAppOtpChallenge)
            .where(WhatsAppOtpChallenge.user_id == user_id, WhatsAppOtpChallenge.used_at.is_(None))
            .values(used_at=now)
        )

    def get_rate_limit(self, key_hash: str) -> AuthRateLimit | None:
        return self.db.get(AuthRateLimit, key_hash)

    def increment_rate_limit(
        self, key_hash: str, now: datetime, window_seconds: int, limit: int, lockout_seconds: int
    ) -> AuthRateLimit:
        """Atomically increments a fixed-window counter for supported production databases."""
        table = AuthRateLimit.__table__
        reset_before = now - timedelta(seconds=window_seconds)
        values = {"key_hash": key_hash, "attempts": 1, "window_started_at": now, "blocked_until": None}
        dialect = self.db.get_bind().dialect.name
        insert = sqlite_insert(table) if dialect == "sqlite" else pg_insert(table) if dialect == "postgresql" else None
        if insert is None:
            raise RuntimeError("La base de datos no admite contadores atómicos para autenticación.")
        reset = table.c.window_started_at <= reset_before
        attempts = case((reset, 1), else_=table.c.attempts + 1)
        blocked_until = case(
            (reset, None),
            (table.c.attempts + 1 >= limit, now + timedelta(seconds=lockout_seconds)),
            else_=table.c.blocked_until,
        )
        statement = insert.values(**values).on_conflict_do_update(
            index_elements=[table.c.key_hash],
            set_={
                "attempts": attempts,
                "window_started_at": case((reset, now), else_=table.c.window_started_at),
                "blocked_until": blocked_until,
            },
        )
        self.db.execute(statement)
        self.db.flush()
        self.db.expire_all()
        return self.db.get(AuthRateLimit, key_hash)

    def clear_rate_limit(self, key_hash: str) -> None:
        self.db.execute(delete(AuthRateLimit).where(AuthRateLimit.key_hash == key_hash))

    def add_customer_invitation(self, invitation: CustomerRegistrationInvitation) -> CustomerRegistrationInvitation:
        self.db.add(invitation)
        self.db.flush()
        return invitation

    def invalidate_customer_invitations(self, workshop_id: str, customer_id: str, used_at: datetime) -> None:
        self.db.query(CustomerRegistrationInvitation).filter(
            CustomerRegistrationInvitation.workshop_id == workshop_id,
            CustomerRegistrationInvitation.customer_id == customer_id,
            CustomerRegistrationInvitation.used_at.is_(None),
        ).update({CustomerRegistrationInvitation.used_at: used_at}, synchronize_session=False)

    def get_customer_invitation(self, token_hash: str) -> CustomerRegistrationInvitation | None:
        return (
            self.db.query(CustomerRegistrationInvitation)
            .options(joinedload(CustomerRegistrationInvitation.customer), joinedload(CustomerRegistrationInvitation.workshop))
            .filter(CustomerRegistrationInvitation.token_hash == token_hash)
            .first()
        )

    def consume_customer_invitation(self, invitation_id: str, now: datetime) -> bool:
        result = self.db.execute(
            update(CustomerRegistrationInvitation)
            .where(
                CustomerRegistrationInvitation.id == invitation_id,
                CustomerRegistrationInvitation.used_at.is_(None),
                CustomerRegistrationInvitation.expires_at > now,
            )
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1
