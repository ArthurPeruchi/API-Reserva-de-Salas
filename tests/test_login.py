from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.infrastructure.config import get_settings
from app.infrastructure.database import Base, create_database_engine, get_db
from app.main import create_app
from app.models import User
from app.usecases import auth_usercases
from app.infrastructure.jwt_service import create_access_token, decode_access_token 

LOGIN_URL = "/api/auth/login"
ME_URL = "/api/auth/me"
REGISTER_URL = "/api/register"

EMAIL = "jorge@example.com"
PASSWORD = "senha-teste"
INVALID_CREDENTIALS = {"status": 401, "message": "E-mail ou senha inválidos."}

JWT_SECRET = "segredo-de-teste-com-mais-de-32-bytes!!"
OTHER_SECRET = "outro-segredo-de-teste-com-32-bytes+++"


def _clear_settings_cache():
    cache_clear = getattr(get_settings, "cache_clear", None)
    if cache_clear is not None:
        cache_clear()


@pytest.fixture(autouse=True)
def jwt_settings(monkeypatch):
    """Garante um JWT_SECRET válido e um tempo de expiração conhecido nos testes."""
    monkeypatch.setenv("JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "30")
    _clear_settings_cache()
    yield
    monkeypatch.undo()
    _clear_settings_cache()


@pytest.fixture
def login_client():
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


def create_user(engine, *, email=EMAIL, password=PASSWORD, role="user", name="Jorge") -> int:
    with Session(engine) as session:
        user = User(
            name=name, email=email, password_hash=hash_password(password), role=role
        )
        session.add(user)
        session.commit()
        return user.id


def login(client, email=EMAIL, password=PASSWORD):
    return client.post(LOGIN_URL, json={"email": email, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def make_token(
    *,
    sub="1",
    role="user",
    secret=JWT_SECRET,
    algorithm="HS256",
    expires_in=timedelta(minutes=5),
    omit=(),
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "role": role,
        "iat": now - timedelta(hours=1),
        "exp": now + expires_in,
    }
    for claim in omit:
        payload.pop(claim)
    return jwt.encode(payload, secret, algorithm=algorithm)


# ---------------------------------------------------------------- login


def test_login_returns_bearer_token(login_client):
    client, engine = login_client
    user_id = create_user(engine)

    response = login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == get_settings().jwt_expire_minutes * 60
    payload = decode_access_token(body["access_token"])
    assert (payload.user_id, payload.role) == (user_id, "user")
    assert payload.expires_at > datetime.now(timezone.utc)
    assert "password" not in response.text and "hash" not in response.text


def test_login_after_register(login_client):
    client, _ = login_client
    register = client.post(REGISTER_URL, json={
        "name": "Jorge", "email": EMAIL, "password": PASSWORD,
    })
    assert register.status_code == 201

    response = login(client)

    assert response.status_code == 200
    assert decode_access_token(response.json()["access_token"]).user_id == register.json()["id"]


@pytest.mark.parametrize("typed_email", ["JORGE@example.com", "jorge@EXAMPLE.COM"])
def test_login_ignores_email_case(login_client, typed_email):
    client, engine = login_client
    create_user(engine)

    assert login(client, email=typed_email).status_code == 200


def test_login_works_for_admin_and_token_carries_role(login_client):
    client, engine = login_client
    create_user(engine, role="admin")

    response = login(client)

    assert response.status_code == 200
    assert decode_access_token(response.json()["access_token"]).role == "admin"


def test_wrong_password_returns_unauthorized(login_client):
    client, engine = login_client
    create_user(engine)

    response = login(client, password="senha-errada")

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_unknown_email_returns_same_response_as_wrong_password(login_client):
    client, engine = login_client
    create_user(engine)

    wrong_password = login(client, password="senha-errada")
    unknown_email = login(client, email="ninguem@example.com")

    assert unknown_email.status_code == wrong_password.status_code == 401
    assert unknown_email.json() == wrong_password.json() == INVALID_CREDENTIALS


def test_unknown_email_still_verifies_a_password(login_client, monkeypatch):
    """O bcrypt roda mesmo sem usuário, para o tempo de resposta não revelar e-mails."""
    client, _ = login_client
    original = auth_usercases.verify_password
    calls = []

    def spy(password, password_hash):
        calls.append(password_hash)
        return original(password, password_hash)

    monkeypatch.setattr(auth_usercases, "verify_password", spy)

    response = login(client, email="ninguem@example.com")

    assert response.status_code == 401
    assert len(calls) == 1


@pytest.mark.parametrize("password", ["a" * 73, "é" * 37])
def test_password_over_bcrypt_limit_is_unauthorized(login_client, password):
    client, engine = login_client
    create_user(engine)

    response = login(client, password=password)

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS


@pytest.mark.parametrize("payload, field", [
    ({"password": PASSWORD}, "email"),
    ({"email": EMAIL}, "password"),
    ({"email": "invalido", "password": PASSWORD}, "email"),
    ({"email": EMAIL, "password": ""}, "password"),
    ({"email": EMAIL, "password": "a" * 129}, "password"),
])
def test_invalid_login_payload_returns_validation_error(login_client, payload, field):
    client, engine = login_client
    create_user(engine)

    response = client.post(LOGIN_URL, json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["status"] == 422
    assert field in [error["field"] for error in body["errors"]]
    assert all("input" not in error for error in body["errors"])


def test_malformed_json_returns_bad_request(login_client):
    client, _ = login_client

    response = client.post(
        LOGIN_URL, content="{invalido", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 400
    assert response.json() == {"status": 400, "message": "JSON malformado."}


# ----------------------------------------------------------- /auth/me


def test_me_returns_public_fields_only(login_client):
    client, engine = login_client
    user_id = create_user(engine)
    token = login(client).json()["access_token"]

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 200
    assert response.json() == {
        "id": user_id, "name": "Jorge", "email": EMAIL, "role": "user",
    }


def test_me_without_token_returns_unauthorized(login_client):
    client, _ = login_client

    response = client.get(ME_URL)

    assert response.status_code == 401
    assert response.json() == {"status": 401, "message": "Não autenticado."}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_with_non_bearer_scheme_returns_unauthorized(login_client):
    client, _ = login_client

    response = client.get(ME_URL, headers={"Authorization": "Basic abc123"})

    assert response.status_code == 401
    assert response.json()["message"] == "Não autenticado."


@pytest.mark.parametrize("token", ["abc", "aaa.bbb.ccc"])
def test_me_with_malformed_token_returns_unauthorized(login_client, token):
    client, _ = login_client

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json() == {"status": 401, "message": "Token inválido."}


@pytest.mark.parametrize("token_kwargs", [
    {"secret": OTHER_SECRET},
    {"sub": "abc"},
    {"sub": "0"},
    {"role": "superuser"},
    {"omit": ("exp",)},
    {"algorithm": "none", "secret": None},
], ids=["secret-errado", "sub-nao-numerico", "sub-zero", "role-invalido", "sem-exp", "alg-none"])
def test_me_rejects_invalid_tokens(login_client, token_kwargs):
    client, engine = login_client
    create_user(engine)

    response = client.get(ME_URL, headers=bearer(make_token(**token_kwargs)))

    assert response.status_code == 401
    assert response.json() == {"status": 401, "message": "Token inválido."}


def test_me_rejects_tampered_signature(login_client):
    client, engine = login_client
    create_user(engine)
    token = login(client).json()["access_token"]
    header, payload, signature = token.split(".")

    response = client.get(ME_URL, headers=bearer(f"{header}.{payload}.{'A' * len(signature)}"))

    assert response.status_code == 401
    assert response.json()["message"] == "Token inválido."


def test_me_rejects_expired_token(login_client):
    client, engine = login_client
    user_id = create_user(engine)
    token = make_token(sub=str(user_id), expires_in=timedelta(minutes=-5))

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json() == {"status": 401, "message": "Token expirado."}


def test_me_rejects_token_of_deleted_user(login_client):
    client, engine = login_client
    user_id = create_user(engine)
    token = login(client).json()["access_token"]
    with Session(engine) as session:
        session.delete(session.get(User, user_id))
        session.commit()

    response = client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert response.json() == {"status": 401, "message": "Token inválido."}


def test_me_rejects_token_of_nonexistent_user(login_client):
    client, _ = login_client

    response = client.get(ME_URL, headers=bearer(create_access_token(999, "user")))

    assert response.status_code == 401


# ------------------------------------------------------------- role


def test_role_claim_in_token_is_not_trusted(login_client):
    """Um token que diz 'admin' para um usuário comum no banco não eleva o role."""
    client, engine = login_client
    user_id = create_user(engine, role="user")
    forged_role_token = create_access_token(user_id, "admin")

    response = client.get(ME_URL, headers=bearer(forged_role_token))

    assert response.status_code == 200
    assert response.json()["role"] == "user"


def test_role_change_in_database_applies_to_existing_token(login_client):
    client, engine = login_client
    user_id = create_user(engine, role="user")
    token = login(client).json()["access_token"]
    assert client.get(ME_URL, headers=bearer(token)).json()["role"] == "user"

    with Session(engine) as session:
        session.get(User, user_id).role = "admin"
        session.commit()

    assert client.get(ME_URL, headers=bearer(token)).json()["role"] == "admin"