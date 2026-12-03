from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.dependencies import current_user, require_admin_user, require_csrf
from app.repositories import Repositories, get_repositories
from app.schemas import AdminAuthUnlockInput, CustomerAccountRegisterInput, LoginInput, LoginStartView, MeView, MembershipView, RegisterInput, ResendWhatsAppInput, VerifyWhatsAppInput, WhatsAppEnrollmentInput
from app.security import create_session_token, hash_customer_registration_token, hash_password, needs_rehash, new_csrf_token, new_session_id, verify_password
from app.services.auth_factor import add_rate_attempt, check_rate_limit, clear_rate_limit, normalize_phone, start_challenge, verify_challenge, now_utc
from shared.db.models import User, UserSession, Workshop, Membership

router = APIRouter(prefix="/auth", tags=["Autenticación"])
settings = get_settings()


def me_view(user: User, repos: Repositories) -> MeView:
    memberships = repos.auth.list_memberships(user.id)
    return MeView(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        is_verified=user.is_verified,
        memberships=[
            MembershipView(
                workshop_id=item.workshop.id,
                workshop_name=item.workshop.name,
                workshop_active=item.workshop.is_active,
                role=item.role.code,
            )
            for item in memberships
        ],
    )


def set_session_cookies(response: Response, user: User, repos: Repositories, user_agent: str | None) -> None:
    session_id = new_session_id()
    token, expires_at = create_session_token(user.id, session_id)
    repos.auth.add_session(UserSession(id=session_id, user_id=user.id, expires_at=expires_at, user_agent=(user_agent or "")[:255]))
    repos.commit()
    max_age = settings.session_hours * 60 * 60
    response.set_cookie("session_token", token, max_age=max_age, httponly=True, secure=settings.cookie_secure, samesite="lax")
    response.set_cookie("csrf_token", new_csrf_token(), max_age=max_age, httponly=False, secure=settings.cookie_secure, samesite="lax")


@router.get("/csrf")
def csrf(response: Response):
    """Entrega un token antifalsificación antes de operaciones que modifican datos."""
    response.set_cookie("csrf_token", new_csrf_token(), max_age=3600, httponly=False, secure=settings.cookie_secure, samesite="lax")
    return {"message": "Protección de solicitud preparada."}


@router.post("/register", response_model=LoginStartView, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_csrf)])
def register(payload: RegisterInput, response: Response, request: Request, repos: Repositories = Depends(get_repositories)):
    email = str(payload.email).lower()
    if repos.auth.find_user_by_email(email):
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con este correo. Inicia sesión o usa otro correo.")
    workshop_name = " ".join(payload.workshop_name.split())
    duplicate_name = repos.workshops.find_by_name(workshop_name)
    duplicate_tax_id = repos.workshops.find_by_tax_id(payload.workshop_tax_id)
    if duplicate_name and duplicate_tax_id:
        raise HTTPException(status_code=409, detail="Ya existe un taller con ese nombre y RFC. Usa datos fiscales diferentes.")
    if duplicate_name:
        raise HTTPException(status_code=409, detail="Ya existe un taller con ese nombre. Elige otro nombre comercial.")
    if duplicate_tax_id:
        raise HTTPException(status_code=409, detail="Ya existe un taller con ese RFC. Verifica el RFC o inicia sesión con la cuenta existente.")
    admin_role = repos.roles.get_by_code("admin")
    if not admin_role:
        raise HTTPException(status_code=500, detail="No se configuraron los roles iniciales del sistema.")
    user = User(full_name=payload.full_name.strip(), email=email, password_hash=hash_password(payload.password), is_verified=True, whatsapp_phone=payload.phone)
    workshop = Workshop(
        name=workshop_name,
        tax_id=payload.workshop_tax_id,
        state=payload.workshop_state,
        municipality=payload.workshop_municipality,
        locality=payload.workshop_locality,
        colony=payload.workshop_colony,
        postal_code=payload.workshop_postal_code,
        is_active=True,
    )
    try:
        repos.auth.add_user(user)
        repos.workshops.add(workshop)
        repos.workshops.add_membership(Membership(user_id=user.id, workshop_id=workshop.id, role_id=admin_role.id, is_active=True))
        challenge = start_challenge(repos, user, payload.phone)
        repos.commit()
    except IntegrityError:
        repos.rollback()
        raise HTTPException(status_code=409, detail="No se pudo crear la cuenta porque el correo o los datos del taller ya están registrados.")
    return challenge


@router.post("/register-customer", response_model=LoginStartView, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_csrf)])
def register_customer_account(
    payload: CustomerAccountRegisterInput,
    response: Response,
    request: Request,
    repos: Repositories = Depends(get_repositories),
):
    """Crea acceso de cliente para un registro activo ya existente en un taller."""
    email = str(payload.email).lower()
    invalid_invitation = HTTPException(
        status_code=400,
        detail="El código de invitación no es válido o venció. Solicita uno nuevo al taller.",
    )
    invitation = repos.auth.get_customer_invitation(hash_customer_registration_token(payload.invitation_code))
    if not invitation or invitation.used_at is not None:
        raise invalid_invitation
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    customer = invitation.customer
    workshop = invitation.workshop
    if (
        expires_at <= now
        or not workshop.is_active
        or not customer.is_active
        or customer.workshop_id != invitation.workshop_id
        or customer.email is None
        or customer.email.strip().lower() != email
        or customer.name.casefold() != payload.full_name.casefold()
        or repos.auth.find_user_by_email(email)
    ):
        raise invalid_invitation

    customer_role = repos.roles.get_by_code("customer")
    if not customer_role:
        raise HTTPException(status_code=500, detail="No se configuró el rol Cliente del sistema.")

    phone = normalize_phone(customer.phone)
    user = User(full_name=customer.name, email=email, password_hash=hash_password(payload.password), is_verified=True, whatsapp_phone=phone)
    try:
        if not repos.auth.consume_customer_invitation(invitation.id, now):
            repos.rollback()
            raise invalid_invitation
        repos.auth.add_user(user)
        repos.workshops.add_membership(Membership(user_id=user.id, workshop_id=workshop.id, role_id=customer_role.id, is_active=True))
        challenge = start_challenge(repos, user, phone, now)
        repos.commit()
    except IntegrityError:
        repos.rollback()
        raise invalid_invitation

    return challenge


@router.post("/login", response_model=LoginStartView, dependencies=[Depends(require_csrf)])
def login(payload: LoginInput, response: Response, request: Request, repos: Repositories = Depends(get_repositories)):
    now = now_utc()
    rate_key = check_rate_limit(repos, "password", str(payload.email).lower(), now)
    user = repos.auth.find_user_by_email(str(payload.email).lower())
    # Se responde el mismo mensaje tanto si el correo como la contraseña fallan.
    if not user or not verify_password(payload.password, user.password_hash):
        attempts = add_rate_attempt(repos, "password", str(payload.email).lower(), now)
        repos.commit()
        if attempts >= 3:
            raise HTTPException(status_code=429, detail="Correo o contraseña incorrectos. Se bloquearon los intentos durante 15 minutos.")
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tu cuenta está desactivada. Contacta al administrador.")
    repos.auth.clear_rate_limit(rate_key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    if not user.whatsapp_phone or not user.whatsapp_phone_verified_at:
        repos.commit()
        return {"requires_phone_enrollment": True}
    challenge = start_challenge(repos, user, user.whatsapp_phone, now)
    repos.commit()
    return challenge


@router.post("/whatsapp/enroll", response_model=LoginStartView, dependencies=[Depends(require_csrf)])
def enroll_whatsapp(payload: WhatsAppEnrollmentInput, repos: Repositories = Depends(get_repositories)):
    """Verifica las credenciales existentes y envía el primer factor WhatsApp sin abrir sesión."""
    now = now_utc()
    email = str(payload.email).lower()
    rate_key = check_rate_limit(repos, "password", email, now)
    user = repos.auth.find_user_by_email(email)
    if not user or not verify_password(payload.password, user.password_hash):
        attempts = add_rate_attempt(repos, "password", email, now)
        repos.commit()
        if attempts >= 3:
            raise HTTPException(status_code=429, detail="Correo o contraseña incorrectos. Se bloquearon los intentos durante 15 minutos.")
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tu cuenta está desactivada. Contacta al administrador.")
    if user.whatsapp_phone_verified_at:
        raise HTTPException(status_code=409, detail="Tu segundo factor ya está configurado. Inicia sesión para recibir un código.")
    repos.auth.clear_rate_limit(rate_key)
    user.whatsapp_phone = normalize_phone(payload.phone)
    try:
        challenge = start_challenge(repos, user, user.whatsapp_phone, now)
        repos.commit()
    except IntegrityError:
        repos.rollback()
        raise HTTPException(status_code=409, detail="Ese teléfono ya está asociado con otra cuenta.")
    return challenge


@router.post("/whatsapp/resend", response_model=LoginStartView, dependencies=[Depends(require_csrf)])
def resend_whatsapp_code(payload: ResendWhatsAppInput, repos: Repositories = Depends(get_repositories)):
    challenge = repos.auth.get_otp_challenge(payload.challenge_id)
    if not challenge or challenge.used_at or not challenge.user.whatsapp_phone:
        raise HTTPException(status_code=400, detail="No se puede reenviar este código. Inicia sesión nuevamente.")
    if not challenge.user.is_active:
        raise HTTPException(status_code=403, detail="Tu cuenta está desactivada. Contacta al administrador.")
    try:
        result = start_challenge(repos, challenge.user, challenge.user.whatsapp_phone)
        repos.commit()
        return result
    except IntegrityError:
        repos.rollback()
        raise HTTPException(status_code=409, detail="No se pudo reenviar el código. Inténtalo de nuevo.")


@router.post("/whatsapp/verify", response_model=MeView, dependencies=[Depends(require_csrf)])
def verify_whatsapp_code(payload: VerifyWhatsAppInput, response: Response, request: Request, repos: Repositories = Depends(get_repositories)):
    challenge = repos.auth.get_otp_challenge(payload.challenge_id)
    if not challenge:
        raise HTTPException(status_code=400, detail="El código venció o ya se utilizó. Solicita uno nuevo.")
    user = verify_challenge(repos, challenge, payload.code, now_utc())
    set_session_cookies(response, user, repos, request.headers.get("user-agent"))
    return me_view(user, repos)


@router.post("/admin/unlock", dependencies=[Depends(require_csrf)])
def admin_unlock_auth(payload: AdminAuthUnlockInput, _: User = Depends(require_admin_user), repos: Repositories = Depends(get_repositories)):
    """Permite a un administrador de taller retirar el bloqueo temporal de una cuenta."""
    user = repos.auth.find_user_by_email(payload.email)
    if not user:
        return {"message": "Si la cuenta existe, se retiró su bloqueo temporal."}
    clear_rate_limit(repos, "password", user.email)
    clear_rate_limit(repos, "whatsapp-verify", user.id)
    if user.whatsapp_phone:
        clear_rate_limit(repos, "whatsapp-send", user.whatsapp_phone)
    if payload.reset_whatsapp:
        user.whatsapp_phone = None
        user.whatsapp_phone_verified_at = None
    repos.commit()
    message = "Se retiró el bloqueo temporal de autenticación de la cuenta."
    if payload.reset_whatsapp:
        message += " En el siguiente inicio deberá registrar y verificar un nuevo teléfono."
    return {"message": message}


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(response: Response, user: User = Depends(current_user), repos: Repositories = Depends(get_repositories), request: Request = None):
    token = request.cookies.get("session_token") if request else None
    if token:
        try:
            from app.security import decode_session_token
            session = repos.auth.get_session(decode_session_token(token).get("sid"))
            if session and session.user_id == user.id:
                repos.auth.revoke_session(session, datetime.now(timezone.utc))
                repos.commit()
        except Exception:
            pass
    response.delete_cookie("session_token")
    response.delete_cookie("csrf_token")
    return {"message": "Sesión cerrada correctamente."}


@router.get("/me", response_model=MeView)
def me(user: User = Depends(current_user), repos: Repositories = Depends(get_repositories)):
    return me_view(user, repos)
