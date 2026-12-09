from fastapi import APIRouter, status

from app.controllers.dependencies import CurrentUser, DbSession
from app.schemas.reservation import ReservationIn, ReservationOut
from app.usecases import reservation_usecases

router = APIRouter(prefix="/api", tags=["Reservas"])


@router.post("/reservations", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def create_reservation(data: ReservationIn, session: DbSession, user: CurrentUser):
    return reservation_usecases.create_reservation(session, data, user.id)
