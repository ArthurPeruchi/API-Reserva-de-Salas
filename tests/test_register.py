import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.infrastructure.database import Base, create_database_engine, get_db
from app.main import create_app
from app.models import User
from app.repositories import user_repository


@pytest.fixture
def registration_client():
    engine = create_database_engine("sqlite://")
    Base.metadata.create_all(engine)

    def override_db():
        with Session(engine) as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_register_stores_hash_and_returns_public_fields(registration_client):
    client, engine = registration_client
    response = client.post("/api/register", json={
        "name": "  Jorge  ", "email": "JORGE@example.com", "password": "senha-teste",
    })

    assert response.status_code == 201
    assert response.json() == {
        "id": 1, "name": "Jorge", "email": "jorge@example.com", "role": "user",
    }
    with Session(engine) as session:
        user = session.get(User, 1)
        assert user.password_hash != "senha-teste"
        assert verify_password("senha-teste", user.password_hash)


def test_duplicate_email_returns_conflict(registration_client):
    client, engine = registration_client
    payload = {"name": "Jorge", "email": "jorge@example.com", "password": "senha"}
    assert client.post("/api/register", json=payload).status_code == 201
    payload["email"] = "JORGE@example.com"
    response = client.post("/api/register", json=payload)
    assert response.status_code == 409
    assert response.json() == {"status": 409, "message": "Este e-mail já está cadastrado."}
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(User)) == 1


def test_registration_preserves_existing_admin_with_mixed_case_email(registration_client):
    client, engine = registration_client
    with Session(engine) as session:
        session.add(User(
            name="Admin existente", email="ADMIN@example.com",
            password_hash="hash-preservado", role="admin",
        ))
        session.commit()
    response = client.post("/api/register", json={
        "name": "Novo usuário", "email": "admin@example.com", "password": "senha",
    })
    assert response.status_code == 409
    with Session(engine) as session:
        user = session.scalars(select(User)).one()
        assert (user.name, user.role, user.password_hash) == (
            "Admin existente", "admin", "hash-preservado",
        )


@pytest.mark.parametrize("changes, field", [
    ({"name": "   "}, "name"),
    ({"name": "A" * 151}, "name"),
    ({"email": "invalido"}, "email"),
    ({"password": ""}, "password"),
    ({"password": "a" * 73}, "password"),
    ({"password": "é" * 37}, "password"),
    ({"role": "admin"}, "role"),
])
def test_invalid_registration_is_not_persisted(registration_client, changes, field):
    client, engine = registration_client
    payload = {"name": "Jorge", "email": "jorge@example.com", "password": "senha"}
    payload.update(changes)
    response = client.post("/api/register", json=payload)
    assert response.status_code == 422
    assert response.json()["status"] == 422
    assert field in [error["field"] for error in response.json()["errors"]]
    assert "input" not in response.json()["errors"][0]
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(User)) == 0


def test_unique_constraint_handles_competing_registration(registration_client, monkeypatch):
    client, engine = registration_client
    payload = {"name": "Jorge", "email": "jorge@example.com", "password": "senha"}
    assert client.post("/api/register", json=payload).status_code == 201
    original_lookup = user_repository.get_by_email
    calls = 0

    def miss_first_lookup(session, email):
        nonlocal calls
        calls += 1
        if calls == 1:
            return None
        return original_lookup(session, email)

    monkeypatch.setattr(user_repository, "get_by_email", miss_first_lookup)
    assert client.post("/api/register", json=payload).status_code == 409
    payload["email"] = "outro@example.com"
    assert client.post("/api/register", json=payload).status_code == 201
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(User)) == 2
