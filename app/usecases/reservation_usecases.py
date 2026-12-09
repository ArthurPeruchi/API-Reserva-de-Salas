from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models import Reservation, User
from app.repositories import reservation_repository
from app.schemas.reservation import ReservationIn
from app.usecases import room_usecases
from app.repositories import reservation_repository
from app.schemas.common import PaginationParams
from app.exceptions import ConflictError, NotFoundError  # NotFoundError é novo aqui


def get_user_reservation(session: Session, reservation_id: int, user_id: int) -> Reservation:
    reservation = reservation_repository.get_by_id_and_user(session, reservation_id, user_id)
    if reservation is None:
        raise NotFoundError("Reserva não encontrada.")
    return reservation

def list_user_reservations(
    session: Session, user_id: int, pagination: PaginationParams
) -> tuple[list[Reservation], int]:
    offset = (pagination.page - 1) * pagination.size
    reservations = reservation_repository.list_by_user(
        session, user_id, offset=offset, limit=pagination.size
    )
    total = reservation_repository.count_by_user(session, user_id)
    return reservations, total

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
