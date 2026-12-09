from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.infrastructure.jwt_service import create_access_token
from app.models import Reservation, Room, User
from app.schemas.common import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE

LIST_URL = "/api/reservations/me"
RESERVATION_FIELDS = {"id", "room_id", "user_id", "start", "end", "reason"}
NOT_FOUND = {"status": 404, "message": "Reserva não encontrada."}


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


@pytest.fixture
def other_user(db_session):
    user = User(name="Maria", email="maria@example.com", password_hash="hash-teste", role="user")
    db_session.add(user)
    db_session.commit()
    return user


def auth_headers(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


def add_reservation(db_session, user, room, *, start, hours=1, reason="Reunião") -> Reservation:
    reservation = Reservation(
        user_id=user.id,
        room_id=room.id,
        start=start,
        end=start + timedelta(hours=hours),
        reason=reason,
    )
    db_session.add(reservation)
    db_session.commit()
    return reservation


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def base_start() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=1)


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


# ------------------------------------------------ listagem reservas usuarios


def test_list_returns_only_own_reservations(client, db_session, reservation_setup, other_user):
    user, room, _, headers = reservation_setup
    start = base_start()
    own_ids = {
        add_reservation(db_session, user, room, start=start).id,
        add_reservation(db_session, user, room, start=start + timedelta(days=1)).id,
    }
    add_reservation(db_session, other_user, room, start=start + timedelta(days=2))

    response = client.get(LIST_URL, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"items", "total", "page", "size"}
    assert body["total"] == 2
    assert {item["id"] for item in body["items"]} == own_ids
    assert all(item["user_id"] == user.id for item in body["items"])
    assert all(set(item) == RESERVATION_FIELDS for item in body["items"])


def test_list_ignores_user_id_in_query_string(client, db_session, reservation_setup, other_user):
    user, room, _, headers = reservation_setup
    own = add_reservation(db_session, user, room, start=base_start())
    add_reservation(db_session, other_user, room, start=base_start())

    response = client.get(LIST_URL, params={"user_id": other_user.id}, headers=headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [own.id]


def test_list_is_empty_for_user_without_reservations(
    client, db_session, reservation_setup, other_user,
):
    _, room, _, headers = reservation_setup
    add_reservation(db_session, other_user, room, start=base_start())

    response = client.get(LIST_URL, headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "items": [], "total": 0, "page": 1, "size": DEFAULT_PAGE_SIZE,
    }


def test_list_orders_most_recent_start_first(client, db_session, reservation_setup):
    user, room, _, headers = reservation_setup
    start = base_start()
    middle = add_reservation(db_session, user, room, start=start + timedelta(days=2))
    oldest = add_reservation(db_session, user, room, start=start + timedelta(days=1))
    newest = add_reservation(db_session, user, room, start=start + timedelta(days=3))

    response = client.get(LIST_URL, headers=headers)

    assert [item["id"] for item in response.json()["items"]] == [
        newest.id, middle.id, oldest.id,
    ]


def test_list_breaks_ties_by_newest_id(client, db_session, reservation_setup):
    user, room, _, headers = reservation_setup
    start = base_start()
    first = add_reservation(db_session, user, room, start=start)
    second = add_reservation(db_session, user, room, start=start)

    response = client.get(LIST_URL, headers=headers)

    assert [item["id"] for item in response.json()["items"]] == [second.id, first.id]


def test_list_paginates_without_repeating_or_skipping(client, db_session, reservation_setup):
    user, room, _, headers = reservation_setup
    start = base_start()
    ids = [
        add_reservation(db_session, user, room, start=start + timedelta(days=day)).id
        for day in range(5)
    ]
    expected_order = list(reversed(ids))

    first_page = client.get(LIST_URL, params={"page": 1, "size": 2}, headers=headers).json()
    assert (first_page["total"], first_page["page"], first_page["size"]) == (5, 1, 2)
    assert len(first_page["items"]) == 2

    collected = []
    for page in (1, 2, 3):
        response = client.get(LIST_URL, params={"page": page, "size": 2}, headers=headers)
        assert response.status_code == 200
        assert response.json()["total"] == 5
        collected += [item["id"] for item in response.json()["items"]]

    assert collected == expected_order


def test_list_page_beyond_the_end_is_empty(client, db_session, reservation_setup):
    user, room, _, headers = reservation_setup
    add_reservation(db_session, user, room, start=base_start())

    response = client.get(LIST_URL, params={"page": 99}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 1, "page": 99, "size": DEFAULT_PAGE_SIZE}


@pytest.mark.parametrize("params, field", [
    ({"page": 0}, "page"),
    ({"page": -1}, "page"),
    ({"page": "abc"}, "page"),
    ({"size": 0}, "size"),
    ({"size": MAX_PAGE_SIZE + 1}, "size"),
])
def test_list_rejects_invalid_pagination(client, reservation_setup, params, field):
    _, _, _, headers = reservation_setup

    response = client.get(LIST_URL, params=params, headers=headers)

    assert response.status_code == 422
    assert response.json()["status"] == 422
    assert field in [error["field"] for error in response.json()["errors"]]


@pytest.mark.parametrize("authorization", [None, "Basic abc", "Bearer invalido"])
def test_list_requires_valid_token(client, reservation_setup, authorization):
    headers = {"Authorization": authorization} if authorization is not None else {}

    response = client.get(LIST_URL, headers=headers)

    assert response.status_code == 401
    assert response.json()["status"] == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_created_reservation_appears_in_list_and_detail(client, reservation_setup):
    user, room, payload, headers = reservation_setup
    created = client.post("/api/reservations", json=payload, headers=headers).json()

    listed = client.get(LIST_URL, headers=headers).json()
    detail = client.get(f"{LIST_URL}/{created['id']}", headers=headers)

    assert listed["total"] == 1
    assert listed["items"] == [created]
    assert detail.status_code == 200
    assert detail.json() == created


# ------------------------------------------------- busca de reserva por id


def test_get_reservation_returns_own_reservation(client, db_session, reservation_setup):
    user, room, _, headers = reservation_setup
    start = base_start()
    reservation = add_reservation(
        db_session, user, room, start=start, hours=2, reason="Planejamento",
    )

    response = client.get(f"{LIST_URL}/{reservation.id}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == RESERVATION_FIELDS
    assert (body["id"], body["room_id"], body["user_id"], body["reason"]) == (
        reservation.id, room.id, user.id, "Planejamento",
    )
    assert parse_dt(body["start"]) == start
    assert parse_dt(body["end"]) == start + timedelta(hours=2)


def test_get_reservation_of_other_user_returns_not_found(
    client, db_session, reservation_setup, other_user,
):
    _, room, _, headers = reservation_setup
    foreign = add_reservation(db_session, other_user, room, start=base_start())

    response = client.get(f"{LIST_URL}/{foreign.id}", headers=headers)

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_get_unknown_reservation_returns_same_not_found(client, reservation_setup):
    _, _, _, headers = reservation_setup

    response = client.get(f"{LIST_URL}/99999", headers=headers)

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_get_reservation_is_not_open_to_admin_on_this_route(
    client, db_session, reservation_setup,
):
    user, room, _, _ = reservation_setup
    reservation = add_reservation(db_session, user, room, start=base_start())
    admin = User(name="Admin", email="admin@example.com", password_hash="hash-teste", role="admin")
    db_session.add(admin)
    db_session.commit()

    response = client.get(f"{LIST_URL}/{reservation.id}", headers=auth_headers(admin))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


@pytest.mark.parametrize("reservation_id", ["0", "-1", "abc"])
def test_get_reservation_rejects_invalid_id(client, reservation_setup, reservation_id):
    _, _, _, headers = reservation_setup

    response = client.get(f"{LIST_URL}/{reservation_id}", headers=headers)

    assert response.status_code == 422
    assert response.json()["status"] == 422
    assert "reservation_id" in [error["field"] for error in response.json()["errors"]]


@pytest.mark.parametrize("authorization", [None, "Basic abc", "Bearer invalido"])
def test_get_reservation_requires_valid_token(
    client, db_session, reservation_setup, authorization,
):
    user, room, _, _ = reservation_setup
    reservation = add_reservation(db_session, user, room, start=base_start())
    headers = {"Authorization": authorization} if authorization is not None else {}

    response = client.get(f"{LIST_URL}/{reservation.id}", headers=headers)

    assert response.status_code == 401
    assert response.json()["status"] == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"