from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.infrastructure.jwt_service import create_access_token
from app.models import Reservation, Room, User


@pytest.fixture
def reservation_setup(db_session):
    user = User(name="Jorge", email="jorge@example.com", password_hash="hash-teste", role="user")
    room = Room(name="Sala de apresentação", capacity=20, location="Bloco A")
    db_session.add_all([user, room])
    db_session.commit()
    start = datetime.now(timezone.utc) + timedelta(days=1)
    payload = {
        "room_id": room.id,
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
        "reason": "Apresentação do projeto",
    }
    headers = {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}
    return user, room, payload, headers


def test_create_reservation_persists_authenticated_owner(client, db_session, reservation_setup):
    user, room, payload, headers = reservation_setup
    response = client.post("/api/reservations", json=payload, headers=headers)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "room_id", "user_id", "start", "end", "reason"}
    assert (body["user_id"], body["room_id"], body["reason"]) == (
        user.id, room.id, payload["reason"],
    )
    stored = db_session.get(Reservation, body["id"])
    assert stored.user_id == user.id
    assert stored.room_id == room.id
    assert stored.start == datetime.fromisoformat(payload["start"])
    assert stored.end == datetime.fromisoformat(payload["end"])


def test_create_reservation_normalizes_timezone_and_reason(client, db_session, reservation_setup):
    _, _, payload, headers = reservation_setup
    offset = timezone(timedelta(hours=-3))
    expected_start = datetime.fromisoformat(payload["start"])
    payload["start"] = expected_start.astimezone(offset).isoformat()
    payload["end"] = datetime.fromisoformat(payload["end"]).astimezone(offset).isoformat()
    payload["reason"] = "  Reunião  "

    response = client.post("/api/reservations", json=payload, headers=headers)

    assert response.status_code == 201
    body = response.json()
    returned_start = datetime.fromisoformat(body["start"].replace("Z", "+00:00"))
    assert returned_start == expected_start
    assert returned_start.utcoffset() == timedelta(0)
    assert body["reason"] == "Reunião"
    assert db_session.get(Reservation, body["id"]).start.utcoffset() == timedelta(0)


@pytest.mark.parametrize("authorization", [None, "Basic abc", "Bearer invalido"])
def test_create_reservation_requires_valid_token(client, db_session, reservation_setup, authorization):
    _, _, payload, _ = reservation_setup
    headers = {"Authorization": authorization} if authorization is not None else {}
    response = client.post("/api/reservations", json=payload, headers=headers)
    assert response.status_code == 401
    assert response.json()["status"] == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == 0


def test_create_reservation_rejects_unknown_room(client, db_session, reservation_setup):
    _, _, payload, headers = reservation_setup
    payload["room_id"] = 99999
    response = client.post("/api/reservations", json=payload, headers=headers)
    assert response.status_code == 404
    assert response.json() == {"status": 404, "message": "Sala não encontrada."}
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == 0


@pytest.mark.parametrize("case, field", [
    ("past", "start"),
    ("equal_end", "end"),
    ("earlier_end", "end"),
    ("no_timezone", "start"),
    ("blank_reason", "reason"),
    ("invalid_room", "room_id"),
    ("impersonation", "user_id"),
])
def test_create_reservation_uses_existing_validation(
    client, db_session, reservation_setup, case, field,
):
    _, _, payload, headers = reservation_setup
    changes = {
        "past": {"start": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()},
        "equal_end": {"end": payload["start"]},
        "earlier_end": {"end": (datetime.fromisoformat(payload["start"]) - timedelta(minutes=1)).isoformat()},
        "no_timezone": {"start": datetime.fromisoformat(payload["start"]).replace(tzinfo=None).isoformat()},
        "blank_reason": {"reason": "   "},
        "invalid_room": {"room_id": 0},
        "impersonation": {"user_id": 99999},
    }
    payload.update(changes[case])

    response = client.post("/api/reservations", json=payload, headers=headers)

    assert response.status_code == 422
    assert response.json()["status"] == 422
    assert field in [error["field"] for error in response.json()["errors"]]
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == 0


def test_create_reservation_recovers_after_integrity_failure(
    client, db_session, reservation_setup, monkeypatch,
):
    _, _, payload, headers = reservation_setup
    original_commit = db_session.commit
    attempts = 0

    def fail_first_commit():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise IntegrityError("INSERT", {}, Exception("Falha de integridade"))
        original_commit()

    monkeypatch.setattr(db_session, "commit", fail_first_commit)
    response = client.post("/api/reservations", json=payload, headers=headers)
    assert response.status_code == 409
    assert response.json() == {
        "status": 409,
        "message": "Não foi possível cadastrar a reserva. Atualize os dados e tente novamente.",
    }
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == 0
    assert client.post("/api/reservations", json=payload, headers=headers).status_code == 201
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == 1
