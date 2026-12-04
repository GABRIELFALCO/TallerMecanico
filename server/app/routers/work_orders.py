import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError

from app.dependencies import current_user, require_csrf, require_roles
from app.repositories import Repositories, get_repositories
from app.schemas import (
    MechanicAccountInput,
    WorkOrderAttachmentInput,
    WorkOrderCreateInput,
    WorkOrderDiagnosisInput,
    WorkOrderUpdateInput,
    decode_work_order_attachment,
)
from app.security import hash_password
from shared.db.models import Membership, User, WorkOrder, WorkOrderAttachment, WorkOrderPart

router = APIRouter(prefix="/workshops/{workshop_id}/work-orders", tags=["Órdenes de trabajo"])


def _attachment_view(item: WorkOrderAttachment) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "file_name": item.file_name,
        "content_type": item.content_type,
        "created_at": item.created_at.isoformat(),
    }


def _view(order: WorkOrder, repos: Repositories) -> dict:
    parts = repos.work_orders.list_parts(order.id)
    attachments = repos.work_orders.list_attachments(order.id)
    subtotal_cents = sum(part.quantity * part.unit_price_cents for part in parts)
    tax_cents = int((Decimal(subtotal_cents) * Decimal("0.16")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    try:
        customer = json.loads(order.customer_snapshot)
        vehicle = json.loads(order.vehicle_snapshot)
    except (TypeError, json.JSONDecodeError):
        customer, vehicle = {}, {}
    mechanic = repos.auth.get_user(order.assigned_mechanic_id)
    return {
        "id": order.id,
        "folio": f"OT-{order.folio_number:06d}",
        "folio_number": order.folio_number,
        "workshop_id": order.workshop_id,
        "customer_id": order.customer_id,
        "vehicle_id": order.vehicle_id,
        "customer": customer,
        "vehicle": vehicle,
        "assigned_mechanic_id": order.assigned_mechanic_id,
        "mechanic": {"full_name": mechanic.full_name, "email": mechanic.email} if mechanic else None,
        "intake_at": order.intake_at.isoformat(),
        "estimated_exit_at": order.estimated_exit_at.isoformat(),
        "mileage": order.mileage,
        "fuel_level": order.fuel_level,
        "symptoms": order.symptoms,
        "diagnosis": order.diagnosis,
        "status": order.status,
        "parts": [
            {"id": part.id, "name": part.name, "quantity": part.quantity, "unit_price": part.unit_price_cents / 100,
             "line_total": part.unit_price_cents * part.quantity / 100}
            for part in parts
        ],
        "subtotal": subtotal_cents / 100,
        "tax_rate": 0.16,
        "tax": tax_cents / 100,
        "total": (subtotal_cents + tax_cents) / 100,
        "attachments": [_attachment_view(item) for item in attachments],
        "created_at": order.created_at.isoformat(),
        "canceled_at": order.canceled_at.isoformat() if order.canceled_at else None,
    }


def _require_visible_order(order_id: str, workshop_id: str, membership: Membership, repos: Repositories) -> WorkOrder:
    order = repos.work_orders.get_by_id(workshop_id, order_id)
    if not order or (membership.role.code == "mechanic" and order.assigned_mechanic_id != membership.user_id):
        raise HTTPException(status_code=404, detail="No encontramos una orden asignada a tu cuenta en este taller.")
    return order


@router.post("/mechanics", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_csrf)])
def create_mechanic_account(
    workshop_id: str,
    payload: MechanicAccountInput,
    membership: Membership = Depends(require_roles("admin")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    if repos.auth.find_user_by_email(payload.email):
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo. Asígnala desde Administración de roles.")
    mechanic_role = repos.roles.get_by_code("mechanic")
    if not mechanic_role:
        raise HTTPException(status_code=500, detail="El rol de mecánico no está disponible. Reinicia el backend.")
    user = repos.auth.add_user(User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        is_active=True,
        is_verified=True,
    ))
    repos.workshops.add_membership(Membership(user_id=user.id, workshop_id=workshop_id, role_id=mechanic_role.id, is_active=True))
    repos.commit()
    return {"user_id": user.id, "full_name": user.full_name, "email": user.email, "role": "mechanic", "message": "Cuenta de mecánico creada y vinculada al taller. Comparte la contraseña inicial por un canal seguro; al iniciar sesión deberá completar la verificación de acceso configurada."}


@router.get("")
def list_work_orders(
    workshop_id: str,
    membership: Membership = Depends(require_roles("admin", "reception", "mechanic")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    mechanic_id = membership.user_id if membership.role.code == "mechanic" else None
    return [_view(order, repos) for order in repos.work_orders.list_by_workshop(workshop_id, mechanic_id)]


@router.get("/mechanics")
def list_mechanics(
    workshop_id: str,
    membership: Membership = Depends(require_roles("admin", "reception")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    return [{"id": item.user.id, "full_name": item.user.full_name, "email": item.user.email} for item in repos.work_orders.list_mechanics(workshop_id)]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_csrf)])
def create_work_order(
    workshop_id: str,
    payload: WorkOrderCreateInput,
    membership: Membership = Depends(require_roles("admin", "reception")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    if payload.estimated_exit_at <= payload.intake_at:
        raise HTTPException(status_code=422, detail="La salida estimada debe ser posterior a la recepción.")
    customer = repos.customers.get_by_id(workshop_id, payload.customer_id)
    vehicle = repos.vehicles.get_by_id(workshop_id, payload.vehicle_id)
    if not customer or not customer.is_active:
        raise HTTPException(status_code=404, detail="Selecciona un cliente activo del taller.")
    if not vehicle or not vehicle.is_active or vehicle.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="El vehículo debe estar activo y vinculado al cliente seleccionado.")
    if not repos.work_orders.get_mechanic_membership(workshop_id, payload.assigned_mechanic_id):
        raise HTTPException(status_code=422, detail="Asigna la orden a un mecánico activo de este taller.")
    if repos.work_orders.has_non_canceled_for_day(workshop_id, customer.id, vehicle.id, payload.intake_at.date()):
        raise HTTPException(status_code=409, detail="Este vehículo ya tiene una orden vigente de este cliente en la fecha indicada. Cancela la anterior para registrar otro ingreso.")

    customer_snapshot = {"name": customer.name, "phone": customer.phone, "email": customer.email}
    vehicle_snapshot = {
        "brand": vehicle.brand, "model": vehicle.model, "year": vehicle.year, "version": vehicle.version,
        "color": vehicle.color, "vin": vehicle.vin, "serial_number": vehicle.system_vin, "plate": vehicle.plate,
    }
    folio_number = repos.work_orders.next_folio(workshop_id)
    order = repos.work_orders.add(WorkOrder(
        workshop_id=workshop_id,
        folio_number=folio_number,
        customer_id=customer.id,
        vehicle_id=vehicle.id,
        assigned_mechanic_id=payload.assigned_mechanic_id,
        intake_at=payload.intake_at,
        intake_day=payload.intake_at.date(),
        estimated_exit_at=payload.estimated_exit_at,
        mileage=payload.mileage,
        fuel_level=payload.fuel_level,
        symptoms=payload.symptoms,
        status="active",
        customer_snapshot=json.dumps(customer_snapshot, ensure_ascii=False),
        vehicle_snapshot=json.dumps(vehicle_snapshot, ensure_ascii=False),
    ))
    for index, data_url in enumerate(payload.photo_data_urls, start=1):
        image_data, content_type = decode_work_order_attachment(data_url)
        if content_type == "application/pdf":
            raise HTTPException(status_code=422, detail="La evidencia de recepción debe ser una imagen.")
        repos.work_orders.add_attachment(WorkOrderAttachment(
            work_order_id=order.id, kind="evidence", file_name=f"evidencia-{index}", content_type=content_type,
            data=image_data, created_by_user_id=membership.user_id,
        ))
    try:
        repos.commit()
    except IntegrityError as exc:
        repos.rollback()
        raise HTTPException(status_code=409, detail="Ya existe una orden vigente para este vehículo en esa fecha. Revisa las órdenes del día.") from exc
    return {**_view(order, repos), "message": "Orden de trabajo registrada correctamente."}


@router.get("/{work_order_id}")
def get_work_order(
    workshop_id: str,
    work_order_id: str,
    membership: Membership = Depends(require_roles("admin", "reception", "mechanic")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    order = _require_visible_order(work_order_id, workshop_id, membership, repos)
    return _view(order, repos)


@router.patch("/{work_order_id}", dependencies=[Depends(require_csrf)])
def update_work_order(
    workshop_id: str,
    work_order_id: str,
    payload: WorkOrderUpdateInput,
    membership: Membership = Depends(require_roles("admin", "reception")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    order = repos.work_orders.get_by_id(workshop_id, work_order_id)
    if not order:
        raise HTTPException(status_code=404, detail="No encontramos esta orden de trabajo.")
    if order.status != "active":
        raise HTTPException(status_code=409, detail="Solo se pueden corregir datos de recepción de órdenes activas.")
    customer = repos.customers.get_by_id(workshop_id, payload.customer_id)
    vehicle = repos.vehicles.get_by_id(workshop_id, payload.vehicle_id)
    if not customer or not customer.is_active:
        raise HTTPException(status_code=404, detail="Selecciona un cliente activo del taller.")
    if not vehicle or not vehicle.is_active or vehicle.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="El vehículo debe estar activo y vinculado al cliente seleccionado.")
    if payload.estimated_exit_at <= payload.intake_at:
        raise HTTPException(status_code=422, detail="La salida estimada debe ser posterior a la recepción.")
    if not repos.work_orders.get_mechanic_membership(workshop_id, payload.assigned_mechanic_id):
        raise HTTPException(status_code=422, detail="Asigna la orden a un mecánico activo de este taller.")
    if repos.work_orders.has_non_canceled_for_day(workshop_id, customer.id, vehicle.id, payload.intake_at.date(), exclude_id=order.id):
        raise HTTPException(status_code=409, detail="Ya existe otra orden vigente del mismo vehículo para esa fecha.")
    customer_snapshot = {"name": customer.name, "phone": customer.phone, "email": customer.email}
    vehicle_snapshot = {"brand": vehicle.brand, "model": vehicle.model, "year": vehicle.year, "version": vehicle.version,
                        "color": vehicle.color, "vin": vehicle.vin, "serial_number": vehicle.system_vin, "plate": vehicle.plate}
    repos.work_orders.update_intake(order, customer_id=customer.id, vehicle_id=vehicle.id,
                                    customer_snapshot=json.dumps(customer_snapshot, ensure_ascii=False),
                                    vehicle_snapshot=json.dumps(vehicle_snapshot, ensure_ascii=False),
                                    assigned_mechanic_id=payload.assigned_mechanic_id, intake_at=payload.intake_at,
                                    estimated_exit_at=payload.estimated_exit_at, mileage=payload.mileage,
                                    fuel_level=payload.fuel_level, symptoms=payload.symptoms)
    try:
        repos.commit()
    except IntegrityError as exc:
        repos.rollback()
        raise HTTPException(status_code=409, detail="Ya existe otra orden vigente para este vehículo en esa fecha.") from exc
    return {**_view(order, repos), "message": "Datos de recepción actualizados correctamente."}


@router.post("/{work_order_id}/evidence", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_csrf)])
def add_work_order_evidence(
    workshop_id: str,
    work_order_id: str,
    payload: WorkOrderAttachmentInput,
    membership: Membership = Depends(require_roles("admin", "reception")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    order = repos.work_orders.get_by_id(workshop_id, work_order_id)
    if not order:
        raise HTTPException(status_code=404, detail="No encontramos esta orden de trabajo.")
    if order.status == "canceled":
        raise HTTPException(status_code=409, detail="No se puede agregar evidencia a una orden cancelada.")
    data, content_type = decode_work_order_attachment(payload.data_url)
    if content_type == "application/pdf":
        raise HTTPException(status_code=422, detail="La evidencia del vehículo debe ser una imagen.")
    if len([item for item in repos.work_orders.list_attachments(order.id) if item.kind == "evidence"]) >= 10:
        raise HTTPException(status_code=409, detail="La orden ya tiene el máximo de 10 fotografías de evidencia.")
    attachment = repos.work_orders.add_attachment(WorkOrderAttachment(
        work_order_id=order.id, kind="evidence", file_name=payload.file_name, content_type=content_type,
        data=data, created_by_user_id=membership.user_id,
    ))
    repos.commit()
    return {**_attachment_view(attachment), "message": "Evidencia agregada a la orden."}


@router.post("/{work_order_id}/diagnosis", dependencies=[Depends(require_csrf)])
def add_work_order_diagnosis(
    workshop_id: str,
    work_order_id: str,
    payload: WorkOrderDiagnosisInput,
    membership: Membership = Depends(require_roles("mechanic")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    order = repos.work_orders.get_by_id(workshop_id, work_order_id)
    if not order or order.assigned_mechanic_id != membership.user_id:
        raise HTTPException(status_code=404, detail="No encontramos una orden asignada a tu cuenta.")
    if order.status != "active":
        raise HTTPException(status_code=409, detail="Solo puedes completar el diagnóstico de una orden activa.")
    parts = [WorkOrderPart(
        work_order_id=order.id,
        name=part.name,
        quantity=part.quantity,
        unit_price_cents=int((part.unit_price * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
    ) for part in payload.parts]
    repos.work_orders.replace_parts(order.id, parts)
    repos.work_orders.set_diagnosis(order, payload.diagnosis)
    repos.commit()
    return {**_view(order, repos), "message": "Diagnóstico registrado y orden completada."}


@router.post("/{work_order_id}/signed-copy", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_csrf)])
def upload_signed_work_order(
    workshop_id: str,
    work_order_id: str,
    payload: WorkOrderAttachmentInput,
    membership: Membership = Depends(require_roles("admin", "reception")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    order = repos.work_orders.get_by_id(workshop_id, work_order_id)
    if not order:
        raise HTTPException(status_code=404, detail="No encontramos esta orden de trabajo.")
    if order.status != "completed":
        raise HTTPException(status_code=409, detail="El documento firmado se adjunta después de completar el diagnóstico.")
    data, content_type = decode_work_order_attachment(payload.data_url)
    if content_type not in {"application/pdf", "image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=422, detail="Adjunta el escaneo firmado como PDF o imagen.")
    attachment = repos.work_orders.add_attachment(WorkOrderAttachment(
        work_order_id=order.id, kind="signed", file_name=payload.file_name, content_type=content_type,
        data=data, created_by_user_id=membership.user_id,
    ))
    repos.commit()
    return {**_attachment_view(attachment), "message": "Documento firmado agregado al historial de la orden."}


@router.post("/{work_order_id}/cancel", dependencies=[Depends(require_csrf)])
def cancel_work_order(
    workshop_id: str,
    work_order_id: str,
    user: User = Depends(current_user),
    membership: Membership = Depends(require_roles("admin")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=403, detail="El taller indicado no corresponde a tu sesión autorizada.")
    order = repos.work_orders.get_by_id(workshop_id, work_order_id)
    if not order:
        raise HTTPException(status_code=404, detail="No encontramos esta orden de trabajo.")
    if order.status == "canceled":
        raise HTTPException(status_code=409, detail="Esta orden ya está cancelada.")
    repos.work_orders.cancel(order, user.id, datetime.now(timezone.utc))
    repos.commit()
    return {"id": order.id, "status": order.status, "message": "Orden cancelada. El vehículo puede registrarse nuevamente."}


@router.get("/{work_order_id}/attachments/{attachment_id}")
def get_work_order_attachment(
    workshop_id: str,
    work_order_id: str,
    attachment_id: str,
    membership: Membership = Depends(require_roles("admin", "reception", "mechanic")),
    repos: Repositories = Depends(get_repositories),
):
    if membership.workshop_id != workshop_id:
        raise HTTPException(status_code=404, detail="No encontramos el archivo solicitado.")
    order = _require_visible_order(work_order_id, workshop_id, membership, repos)
    attachment = repos.work_orders.get_attachment(order.id, attachment_id)
    if not attachment:
        raise HTTPException(status_code=404, detail="No encontramos el archivo solicitado.")
    return Response(content=attachment.data, media_type=attachment.content_type, headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'inline; filename="{attachment.file_name.replace(chr(34), "")}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })
