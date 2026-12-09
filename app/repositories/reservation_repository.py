from datetime import datetime

from sqlalchemy import func, insert, literal, select
from sqlalchemy.orm import Session

from app.models import Reservation


def list_by_user(
    session: Session, user_id: int, *, offset: int, limit: int
) -> list[Reservation]:
    stmt = (
        select(Reservation)
        .where(Reservation.user_id == user_id)
        .order_by(Reservation.start.desc(), Reservation.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(session.scalars(stmt))


def get_by_id_and_user(
    session: Session, reservation_id: int, user_id: int
) -> Reservation | None:
    stmt = select(Reservation).where(
        Reservation.id == reservation_id,
        Reservation.user_id == user_id,
    )
    return session.scalar(stmt)


def count_by_user(session: Session, user_id: int) -> int:
    stmt = select(func.count(Reservation.id)).where(Reservation.user_id == user_id)
    return session.scalar(stmt) or 0


def create_if_available(
    session: Session, *, room_id: int, user_id: int,
    start: datetime, end: datetime, reason: str,
) -> Reservation | None:
    overlapping = select(Reservation.id).where(
        Reservation.room_id == room_id,
        Reservation.start < end,
        Reservation.end > start,
    ).exists()
    values = {
        "room_id": room_id,
        "user_id": user_id,
        "start": start,
        "end": end,
        "reason": reason,
    }
    columns = Reservation.__table__.c
    candidate = select(*(
        literal(value, type_=columns[name].type) for name, value in values.items()
    )).where(~overlapping)
    statement = insert(Reservation).from_select(list(values), candidate).returning(Reservation)
    return session.scalar(statement)


def get_reservation(session: Session, reservation_id: int) -> Reservation | None:
    return session.get(Reservation, reservation_id)
