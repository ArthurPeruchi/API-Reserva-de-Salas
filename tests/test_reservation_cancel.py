from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.infrastructure.jwt_service import create_access_token
from app.models import Reservation, Room, User


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


def _count_reservations(db_session) -> int:
    return db_session.scalar(select(func.count()).select_from(Reservation))


@pytest.fixture
def cancel_setup(db_session):
    owner = User(name="Jorge", email="jorge@example.com", password_hash="hash-teste", role="user")
    other = User(name="Ana", email="ana@example.com", password_hash="hash-teste", role="user")
    admin = User(name="Admin", email="admin@example.com", password_hash="hash-teste", role="admin")
    room = Room(name="Sala de apresentação", capacity=20, location="Bloco A")
    db_session.add_all([owner, other, admin, room])
    db_session.commit()

    start = datetime.now(timezone.utc) + timedelta(days=1)
    reservation = Reservation(
        room_id=room.id,
        user_id=owner.id,
        start=start,
        end=start + timedelta(hours=1),
        reason="Apresentação do projeto",
    )
    db_session.add(reservation)
    db_session.commit()
    return owner, other, admin, room, reservation


def test_create_then_cancel_reservation_through_routes(client, db_session, cancel_setup):
    owner, _, _, room, _ = cancel_setup
    start = datetime.now(timezone.utc) + timedelta(days=2)
    payload = {
        "room_id": room.id,
        "start": start.isoformat(),
        "end": (start + timedelta(days=7)).isoformat(),
        "reason": "Reserva criada para ser cancelada",
    }

    created = client.post("/api/reservations", json=payload, headers=_headers(owner))
    assert created.status_code == 201
    reservation_id = created.json()["id"]
    assert db_session.get(Reservation, reservation_id) is not None

    response = client.delete(f"/api/reservations/{reservation_id}", headers=_headers(owner))

    assert response.status_code == 204
    assert response.content == b""
    db_session.expire_all()
    assert db_session.get(Reservation, reservation_id) is None


def test_admin_cancels_any_reservation(client, db_session, cancel_setup):
    _, _, admin, _, reservation = cancel_setup

    response = client.delete(f"/api/reservations/{reservation.id}", headers=_headers(admin))

    assert response.status_code == 204
    assert _count_reservations(db_session) == 0


def test_user_cannot_cancel_reservation_of_another_user(client, db_session, cancel_setup):
    _, other, _, _, reservation = cancel_setup

    response = client.delete(f"/api/reservations/{reservation.id}", headers=_headers(other))

    assert response.status_code == 403
    assert response.json() == {
        "status": 403,
        "message": "Você só pode cancelar suas próprias reservas.",
    }
    assert _count_reservations(db_session) == 1


def test_cancel_unknown_reservation_returns_404(client, db_session, cancel_setup):
    owner, _, _, _, _ = cancel_setup

    response = client.delete("/api/reservations/99999", headers=_headers(owner))

    assert response.status_code == 404
    assert response.json() == {"status": 404, "message": "Reserva não encontrada."}
    assert _count_reservations(db_session) == 1


def test_cancel_twice_returns_404(client, db_session, cancel_setup):
    owner, _, _, _, reservation = cancel_setup
    url = f"/api/reservations/{reservation.id}"

    assert client.delete(url, headers=_headers(owner)).status_code == 204
    assert client.delete(url, headers=_headers(owner)).status_code == 404


@pytest.mark.parametrize("start_offset", [timedelta(hours=-2), timedelta(minutes=-1)])
def test_cannot_cancel_reservation_that_already_started(
    client, db_session, cancel_setup, start_offset,
):
    owner, _, _, _, reservation = cancel_setup
    reservation.start = datetime.now(timezone.utc) + start_offset
    reservation.end = datetime.now(timezone.utc) + timedelta(hours=1)
    db_session.commit()

    response = client.delete(f"/api/reservations/{reservation.id}", headers=_headers(owner))

    assert response.status_code == 409
    assert response.json() == {
        "status": 409,
        "message": "Não é possível cancelar uma reserva que já começou.",
    }
    assert _count_reservations(db_session) == 1

@pytest.mark.parametrize("start_offset, end_offset", [
    (timedelta(minutes=-30), timedelta(minutes=30)),
    (timedelta(hours=-3), timedelta(hours=-2)),
])
def test_admin_cancels_reservation_that_already_started(
    client, db_session, cancel_setup, start_offset, end_offset,
):
    _, _, admin, _, reservation = cancel_setup
    now = datetime.now(timezone.utc)
    reservation.start = now + start_offset
    reservation.end = now + end_offset
    db_session.commit()

    response = client.delete(f"/api/reservations/{reservation.id}", headers=_headers(admin))

    assert response.status_code == 204
    assert _count_reservations(db_session) == 0


def test_room_can_be_deleted_after_admin_cancels_finished_reservation(
    client, db_session, cancel_setup,
):
    _, _, admin, room, reservation = cancel_setup
    now = datetime.now(timezone.utc)
    reservation.start = now - timedelta(hours=3)
    reservation.end = now - timedelta(hours=2)
    db_session.commit()
    room_url = f"/api/rooms/{room.id}"

    blocked = client.delete(room_url, headers=_headers(admin))
    assert blocked.status_code == 409
    assert blocked.json() == {"status": 409, "message": "A sala possui reservas."}

    cancelled = client.delete(f"/api/reservations/{reservation.id}", headers=_headers(admin))
    assert cancelled.status_code == 204

    assert client.delete(room_url, headers=_headers(admin)).status_code == 204


@pytest.mark.parametrize("authorization", [None, "Basic abc", "Bearer invalido"])
def test_cancel_requires_valid_token(client, db_session, cancel_setup, authorization):
    _, _, _, _, reservation = cancel_setup
    headers = {"Authorization": authorization} if authorization is not None else {}

    response = client.delete(f"/api/reservations/{reservation.id}", headers=headers)

    assert response.status_code == 401
    assert response.json()["status"] == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert _count_reservations(db_session) == 1


def test_cancel_rejects_non_numeric_id(client, db_session, cancel_setup):
    owner, _, _, _, _ = cancel_setup

    response = client.delete("/api/reservations/abc", headers=_headers(owner))

    assert response.status_code == 422
    assert "reservation_id" in [error["field"] for error in response.json()["errors"]]
