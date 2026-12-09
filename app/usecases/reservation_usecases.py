from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import ConflictError
from app.models import Reservation
from app.repositories import reservation_repository
from app.schemas.reservation import ReservationIn
from app.usecases import room_usecases

RESERVATION_CONFLICT = "A sala já possui uma reserva nesse intervalo."


def create_reservation(session: Session, data: ReservationIn, user_id: int) -> Reservation:
    room_usecases.get_room(session, data.room_id)

    try:
        reservation = reservation_repository.create_if_available(
            session, user_id=user_id, **data.model_dump(),
        )
        if reservation is None:
            session.rollback()
            raise ConflictError(RESERVATION_CONFLICT)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ConflictError(
            "Não foi possível cadastrar a reserva. Atualize os dados e tente novamente."
        ) from None

    session.refresh(reservation)
    return reservation
