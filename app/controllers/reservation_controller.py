from fastapi import APIRouter, Response, status

from app.controllers.dependencies import CurrentUser, DbSession
from app.schemas.reservation import ReservationIn, ReservationOut
from app.usecases import reservation_usecases

router = APIRouter(prefix="/api", tags=["Reservas"])


@router.post("/reservations", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def create_reservation(data: ReservationIn, session: DbSession, user: CurrentUser):
    return reservation_usecases.create_reservation(session, data, user.id)


@router.delete("/reservations/{reservation_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_reservation(reservation_id: int, session: DbSession, user: CurrentUser):
    reservation_usecases.cancel_reservation(session, reservation_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
