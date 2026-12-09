from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.controllers.dependencies import CurrentUser, DbSession, get_pagination
from app.schemas.common import PaginationParams
from app.schemas.reservation import ReservationIn, ReservationOut, ReservationPage
from app.usecases import reservation_usecases

router = APIRouter(prefix="/api", tags=["Reservas"])


@router.post("/reservations", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def create_reservation(data: ReservationIn, session: DbSession, user: CurrentUser):
    return reservation_usecases.create_reservation(session, data, user.id)


@router.get("/reservations/me", response_model=ReservationPage)
def list_my_reservations(
    session: DbSession,
    user: CurrentUser,
    pagination: Annotated[PaginationParams, Depends(get_pagination)],
):
    items, total = reservation_usecases.list_user_reservations(session, user.id, pagination)
    return {"items": items, "total": total, "page": pagination.page, "size": pagination.size}


@router.get("/reservations/me/{reservation_id}", response_model=ReservationOut)
def get_my_reservation(
    reservation_id: Annotated[int, Path(ge=1)],
    session: DbSession,
    user: CurrentUser,
):
    return reservation_usecases.get_user_reservation(session, reservation_id, user.id)


@router.delete("/reservations/{reservation_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_reservation(reservation_id: int, session: DbSession, user: CurrentUser):
    reservation_usecases.cancel_reservation(session, reservation_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
