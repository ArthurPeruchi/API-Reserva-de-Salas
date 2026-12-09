from sqlalchemy import func, select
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