from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.infrastructure import jwt_service
from app.infrastructure.config import Settings
from app.infrastructure.jwt_service import (
    ALGORITHM,
    InvalidTokenError,
    JWTConfigError,
    create_access_token,
    decode_access_token,
)

SECRET = "segredo-de-teste-com-mais-de-32-bytes!"


@pytest.fixture(autouse=True)
def settings(monkeypatch) -> Settings:
    test_settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        jwt_secret=SECRET,
        jwt_expire_minutes=30,
    )
    monkeypatch.setattr(jwt_service, "get_settings", lambda: test_settings)
    return test_settings


def make_token(**overrides) -> str:
    """Monta um token à mão, para simular tokens que o serviço não geraria."""
    now = datetime.now(timezone.utc)
    payload = {"sub": "1", "role": "admin", "iat": now, "exp": now + timedelta(minutes=5)}
    payload.update(overrides)
    payload = {key: value for key, value in payload.items() if value is not None}
    return jwt.encode(payload, SECRET, algorithm=ALGORITHM)


def test_token_round_trip():
    before = datetime.now(timezone.utc).replace(microsecond=0)
    token = create_access_token(7, "admin")
    payload = decode_access_token(token)

    assert payload.user_id == 7
    assert payload.role == "admin"
    expected = before + timedelta(minutes=30)
    assert expected <= payload.expires_at <= expected + timedelta(seconds=5)


def test_token_contains_only_expected_claims():
    token = create_access_token(3, "user")
    claims = jwt.decode(token, SECRET, algorithms=[ALGORITHM])

    assert set(claims) == {"sub", "role", "iat", "exp"}
    assert claims["sub"] == "3"
    assert jwt.get_unverified_header(token)["alg"] == "HS256"


def test_expired_token_is_rejected():
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    token = make_token(iat=past, exp=past + timedelta(minutes=5))

    with pytest.raises(InvalidTokenError, match="Token expirado."):
        decode_access_token(token)


def test_token_signed_with_other_secret_is_rejected():
    now = datetime.now(timezone.utc)
    payload = {"sub": "1", "role": "admin", "iat": now, "exp": now + timedelta(minutes=5)}
    token = jwt.encode(payload, "outro-segredo-tambem-com-32-bytes-ou-mais", algorithm=ALGORITHM)

    with pytest.raises(InvalidTokenError, match="Token inválido."):
        decode_access_token(token)


def test_tampered_payload_is_rejected():
    header, _, signature = create_access_token(2, "user").split(".")
    forged = jwt.utils.base64url_encode(b'{"sub":"2","role":"admin","iat":1,"exp":9999999999}')

    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{forged.decode()}.{signature}")


def test_unsigned_token_is_rejected():
    now = datetime.now(timezone.utc)
    payload = {"sub": "1", "role": "admin", "iat": now, "exp": now + timedelta(minutes=5)}
    token = jwt.encode(payload, None, algorithm="none")

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


@pytest.mark.parametrize("missing", ["sub", "role", "iat", "exp"])
def test_token_without_required_claim_is_rejected(missing):
    with pytest.raises(InvalidTokenError):
        decode_access_token(make_token(**{missing: None}))


@pytest.mark.parametrize("subject", ["abc", "0", "-1", "1.5", "", "١"])
def test_token_with_invalid_subject_is_rejected(subject):
    with pytest.raises(InvalidTokenError):
        decode_access_token(make_token(sub=subject))


def test_token_with_unknown_role_is_rejected():
    with pytest.raises(InvalidTokenError):
        decode_access_token(make_token(role="superadmin"))


@pytest.mark.parametrize("token", ["", "abc", "a.b.c", None, 123])
def test_malformed_token_is_rejected(token):
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


@pytest.mark.parametrize("user_id", [0, -5, True, "1", 1.0])
def test_create_rejects_invalid_user_id(user_id):
    with pytest.raises(ValueError):
        create_access_token(user_id, "user")


def test_create_rejects_unknown_role():
    with pytest.raises(ValueError):
        create_access_token(1, "root")


@pytest.mark.parametrize("secret", [None, "curto-demais"])
def test_missing_or_short_secret_is_a_config_error(settings, secret):
    settings.jwt_secret = secret

    with pytest.raises(JWTConfigError):
        create_access_token(1, "user")
    with pytest.raises(JWTConfigError):
        decode_access_token("qualquer.coisa.aqui")
