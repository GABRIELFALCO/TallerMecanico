from datetime import date

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from shared.db.models import WorkOrder, WorkOrderAttachment, WorkOrderCounter, WorkOrderPart


class WorkOrderRepository:
    """Persistencia de órdenes y sus adjuntos, separada de las rutas."""

    def __init__(self, db: Session):
        self.db = db

    def next_folio(self, workshop_id: str) -> int:
        dialect = self.db.get_bind().dialect.name
        values = {"workshop_id": workshop_id, "last_value": 1}
        if dialect == "sqlite":
            statement = sqlite_insert(WorkOrderCounter).values(**values).on_conflict_do_update(
                index_elements=["workshop_id"],
                set_={"last_value": WorkOrderCounter.last_value + 1},
            ).returning(WorkOrderCounter.last_value)
        elif dialect == "postgresql":
            statement = pg_insert(WorkOrderCounter).values(**values).on_conflict_do_update(
                index_elements=["workshop_id"],
                set_={"last_value": WorkOrderCounter.last_value + 1},
            ).returning(WorkOrderCounter.last_value)
        else:
            counter = self.db.get(WorkOrderCounter, workshop_id)
            if counter is None:
                counter = WorkOrderCounter(workshop_id=workshop_id, last_value=0)
                self.db.add(counter)
                self.db.flush()
            counter.last_value += 1
            self.db.flush()
            return counter.last_value
        return int(self.db.execute(statement).scalar_one())

    def has_non_canceled_for_day(self, workshop_id: str, customer_id: str, vehicle_id: str, intake_day: date, exclude_id: str | None = None) -> bool:
        query = self.db.query(WorkOrder.id).filter(
            WorkOrder.workshop_id == workshop_id,
            WorkOrder.customer_id == customer_id,
            WorkOrder.vehicle_id == vehicle_id,
            WorkOrder.intake_day == intake_day,
            WorkOrder.status != "canceled",
        )
        if exclude_id:
            query = query.filter(WorkOrder.id != exclude_id)
        return query.first() is not None

    def list_by_workshop(self, workshop_id: str, assigned_mechanic_id: str | None = None) -> list[WorkOrder]:
        query = self.db.query(WorkOrder).filter(WorkOrder.workshop_id == workshop_id)
        if assigned_mechanic_id:
            query = query.filter(WorkOrder.assigned_mechanic_id == assigned_mechanic_id)
        return query.order_by(WorkOrder.intake_at.desc(), WorkOrder.folio_number.desc()).all()

    def get_by_id(self, workshop_id: str, work_order_id: str) -> WorkOrder | None:
        return self.db.query(WorkOrder).filter(
            WorkOrder.workshop_id == workshop_id,
            WorkOrder.id == work_order_id,
        ).first()

    def get_mechanic_membership(self, workshop_id: str, user_id: str):
        from shared.db.models import Membership, Role
        return self.db.query(Membership).join(Role).filter(
            Membership.workshop_id == workshop_id,
            Membership.user_id == user_id,
            Membership.is_active.is_(True),
            Role.code == "mechanic",
        ).first()

    def list_mechanics(self, workshop_id: str):
        from shared.db.models import Membership, Role, User
        return self.db.query(Membership).join(Role).join(User).filter(
            Membership.workshop_id == workshop_id,
            Membership.is_active.is_(True),
            User.is_active.is_(True),
            Role.code == "mechanic",
        ).order_by(User.full_name).all()

    def add(self, work_order: WorkOrder) -> WorkOrder:
        self.db.add(work_order)
        self.db.flush()
        return work_order

    def update_intake(self, work_order: WorkOrder, *, customer_id: str, vehicle_id: str, customer_snapshot: str, vehicle_snapshot: str, assigned_mechanic_id: str, intake_at, estimated_exit_at, mileage: int, fuel_level: str, symptoms: str) -> None:
        work_order.customer_id = customer_id
        work_order.vehicle_id = vehicle_id
        work_order.customer_snapshot = customer_snapshot
        work_order.vehicle_snapshot = vehicle_snapshot
        work_order.assigned_mechanic_id = assigned_mechanic_id
        work_order.intake_at = intake_at
        work_order.intake_day = intake_at.date()
        work_order.estimated_exit_at = estimated_exit_at
        work_order.mileage = mileage
        work_order.fuel_level = fuel_level
        work_order.symptoms = symptoms
        self.db.flush()

    def add_attachment(self, attachment: WorkOrderAttachment) -> WorkOrderAttachment:
        self.db.add(attachment)
        self.db.flush()
        return attachment

    def list_attachments(self, work_order_id: str) -> list[WorkOrderAttachment]:
        return self.db.query(WorkOrderAttachment).filter(
            WorkOrderAttachment.work_order_id == work_order_id,
        ).order_by(WorkOrderAttachment.created_at, WorkOrderAttachment.id).all()

    def get_attachment(self, work_order_id: str, attachment_id: str) -> WorkOrderAttachment | None:
        return self.db.query(WorkOrderAttachment).filter(
            WorkOrderAttachment.work_order_id == work_order_id,
            WorkOrderAttachment.id == attachment_id,
        ).first()

    def list_parts(self, work_order_id: str) -> list[WorkOrderPart]:
        return self.db.query(WorkOrderPart).filter(
            WorkOrderPart.work_order_id == work_order_id,
        ).order_by(WorkOrderPart.id).all()

    def replace_parts(self, work_order_id: str, parts: list[WorkOrderPart]) -> None:
        self.db.query(WorkOrderPart).filter(WorkOrderPart.work_order_id == work_order_id).delete(synchronize_session=False)
        self.db.add_all(parts)
        self.db.flush()

    def set_diagnosis(self, work_order: WorkOrder, diagnosis: str) -> None:
        work_order.diagnosis = diagnosis
        work_order.status = "completed"
        self.db.flush()

    def cancel(self, work_order: WorkOrder, user_id: str, canceled_at) -> None:
        work_order.status = "canceled"
        work_order.canceled_by_user_id = user_id
        work_order.canceled_at = canceled_at
        self.db.flush()
