from datetime import datetime

from sqlalchemy import insert, literal, select
from sqlalchemy.orm import Session

from app.models import Reservation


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
