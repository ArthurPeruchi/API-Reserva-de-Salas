from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.infrastructure.database import Base, create_database_engine, get_db
from app.infrastructure.jwt_service import create_access_token
from app.main import create_app
from app.models import Reservation, Room, User

CONFLICT_BODY = {"status": 409, "message": "A sala já possui uma reserva nesse intervalo."}


def bearer(user_id, role="user"):
    return {"Authorization": f"Bearer {create_access_token(user_id, role)}"}


def payload(room_id, start, end):
    return {
        "room_id": room_id, "start": start.isoformat(),
        "end": end.isoformat(), "reason": "Reunião de teste",
    }


@pytest.fixture
def booked_room(db_session):
    user = User(name="Davi", email="davi@example.com", password_hash="nao-usado", role="user")
    room = Room(name="Sala de conflitos", capacity=20, location="Bloco A")
    start = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
        hour=14, minute=0, second=0, microsecond=0,
    )
    reservation = Reservation(
        user=user, room=room, start=start, end=start + timedelta(hours=1), reason="Existente",
    )
    db_session.add(reservation)
    db_session.commit()
    return {"user_id": user.id, "room_id": room.id, "id": reservation.id, "start": start}


@pytest.mark.parametrize("start_seconds,end_seconds", [
    (0, 3600), (-1800, 1800), (1800, 5400), (900, 2700),
], ids=["igual", "sobrepoe-inicio", "sobrepoe-fim", "contida"])
def test_overlapping_reservation_is_rejected_without_changing_existing(
    client, db_session, booked_room, start_seconds, end_seconds,
):
    base = booked_room["start"]
    response = client.post("/api/reservations", headers=bearer(booked_room["user_id"]), json=payload(
        booked_room["room_id"], base + timedelta(seconds=start_seconds), base + timedelta(seconds=end_seconds),
    ))
    assert response.status_code == 409
    assert response.json() == CONFLICT_BODY
    reservations = db_session.scalars(select(Reservation)).all()
    assert len(reservations) == 1
    existing = reservations[0]
    assert (existing.id, existing.user_id, existing.room_id, existing.start, existing.end, existing.reason) == (
        booked_room["id"], booked_room["user_id"], booked_room["room_id"],
        base, base + timedelta(hours=1), "Existente",
    )


def test_adjacent_reservation_is_allowed(client, db_session, booked_room):
    base = booked_room["start"]
    start, end = base + timedelta(hours=1), base + timedelta(hours=2)
    response = client.post("/api/reservations", headers=bearer(booked_room["user_id"]), json=payload(
        booked_room["room_id"], start, end,
    ))
    assert response.status_code == 201
    assert len(db_session.scalars(select(Reservation)).all()) == 2
    saved = db_session.get(Reservation, response.json()["id"])
    assert (saved.start, saved.end) == (start, end)


def test_same_interval_is_allowed_in_another_room(client, db_session, booked_room):
    other_room = Room(name="Outra sala", capacity=10, location="Bloco B")
    db_session.add(other_room)
    db_session.commit()
    start = booked_room["start"]
    response = client.post("/api/reservations", headers=bearer(booked_room["user_id"]), json=payload(
        other_room.id, start, start + timedelta(hours=1),
    ))
    assert response.status_code == 201
    assert response.json()["room_id"] == other_room.id
    assert len(db_session.scalars(select(Reservation)).all()) == 2


def test_other_user_cannot_bypass_conflict(client, db_session, booked_room):
    other_user = User(name="Outro", email="outro@example.com", password_hash="nao-usado", role="user")
    db_session.add(other_user)
    db_session.commit()
    start = booked_room["start"]
    response = client.post("/api/reservations", headers=bearer(other_user.id), json=payload(
        booked_room["room_id"], start, start + timedelta(hours=1),
    ))
    assert response.status_code == 409
    assert response.json() == CONFLICT_BODY
    assert len(db_session.scalars(select(Reservation)).all()) == 1


def test_same_instant_with_another_timezone_conflicts(client, db_session, booked_room):
    start = booked_room["start"].astimezone(timezone(timedelta(hours=-3)))
    response = client.post("/api/reservations", headers=bearer(booked_room["user_id"]), json=payload(
        booked_room["room_id"], start, start + timedelta(hours=1),
    ))
    assert response.status_code == 409
    assert response.json() == CONFLICT_BODY
    assert len(db_session.scalars(select(Reservation)).all()) == 1


def test_valid_request_succeeds_after_conflict(client, db_session, booked_room):
    start = booked_room["start"]
    headers = bearer(booked_room["user_id"])
    assert client.post("/api/reservations", headers=headers, json=payload(
        booked_room["room_id"], start, start + timedelta(hours=1),
    )).status_code == 409
    assert client.post("/api/reservations", headers=headers, json=payload(
        booked_room["room_id"], start + timedelta(hours=1), start + timedelta(hours=2),
    )).status_code == 201
    assert len(db_session.scalars(select(Reservation)).all()) == 2


def test_simultaneous_requests_cannot_book_the_same_interval(tmp_path):
    # Conexões independentes e banco em arquivo: StaticPool em memória não prova concorrência.
    engine = create_database_engine(f"sqlite:///{tmp_path / 'concurrent.db'}")
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA journal_mode=DELETE").scalar() == "delete"
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            user = User(name="Davi", email="davi@example.com", password_hash="nao-usado", role="user")
            other = User(name="Outro", email="outro@example.com", password_hash="nao-usado", role="user")
            room = Room(name="Sala concorrente", capacity=10, location="Bloco A")
            session.add_all([user, other, room])
            session.commit()
            user_ids, room_id = [user.id, other.id], room.id

        rendezvous = Barrier(2)

        @event.listens_for(engine, "before_cursor_execute")
        def synchronize_inserts(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("INSERT INTO RESERVATIONS"):
                rendezvous.wait(timeout=10)

        app = create_app()

        def independent_session():
            with Session(engine) as session:
                yield session

        app.dependency_overrides[get_db] = independent_session
        start = datetime.now(timezone.utc) + timedelta(days=2)
        request_data = payload(room_id, start, start + timedelta(hours=1))
        headers = [bearer(user_id) for user_id in user_ids]
        with TestClient(app) as client:
            with ThreadPoolExecutor(max_workers=2) as executor:
                responses = list(executor.map(
                    lambda header: client.post("/api/reservations", headers=header, json=request_data),
                    headers,
                ))
        assert sorted(response.status_code for response in responses) == [201, 409]
        assert next(response for response in responses if response.status_code == 409).json() == CONFLICT_BODY
        winner = next(response.json() for response in responses if response.status_code == 201)
        with Session(engine) as session:
            reservations = session.scalars(select(Reservation)).all()
            assert len(reservations) == 1
            assert (reservations[0].id, reservations[0].user_id) == (winner["id"], winner["user_id"])
            assert (reservations[0].start, reservations[0].end) == (start, start + timedelta(hours=1))
    finally:
        engine.dispose()
