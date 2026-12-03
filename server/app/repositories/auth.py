from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from shared.db.models import CustomerRegistrationInvitation, Membership, User, UserSession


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
