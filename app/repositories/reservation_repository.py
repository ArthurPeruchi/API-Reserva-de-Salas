from sqlalchemy.orm import Session

from app.models import Reservation


def get_reservation(session: Session, reservation_id: int) -> Reservation | None:
    return session.get(Reservation, reservation_id)
