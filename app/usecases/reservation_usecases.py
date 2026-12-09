from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import Reservation, User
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


def cancel_reservation(session: Session, reservation_id: int, user: User) -> None:
    reservation = reservation_repository.get_reservation(session, reservation_id)
    if reservation is None:
        raise NotFoundError("Reserva não encontrada.")

    if reservation.user_id != user.id and user.role != "admin":
        raise ForbiddenError("Você só pode cancelar suas próprias reservas.")

    if reservation.start <= datetime.now(timezone.utc):
        raise ConflictError("Não é possível cancelar uma reserva que já começou.")

    session.delete(reservation)
    session.commit()
