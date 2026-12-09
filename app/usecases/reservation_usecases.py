from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import ConflictError
from app.models import Reservation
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


def create_reservation(session: Session, data: ReservationIn, user_id: int) -> Reservation:
    room_usecases.get_room(session, data.room_id)

    reservation = Reservation(user_id=user_id, **data.model_dump())
    session.add(reservation)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ConflictError(
            "Não foi possível cadastrar a reserva. Atualize os dados e tente novamente."
        ) from None

    session.refresh(reservation)
    return reservation
