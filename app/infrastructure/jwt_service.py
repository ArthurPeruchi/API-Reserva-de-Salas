from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from app.infrastructure.config import get_settings

ALGORITHM = "HS256"
MIN_SECRET_BYTES = 32
VALID_ROLES = ("user", "admin")
REQUIRED_CLAIMS = ["sub", "role", "iat", "exp"]


class JWTConfigError(RuntimeError):
    """JWT_SECRET ausente ou curto demais. É erro do servidor (500), não do cliente."""


class InvalidTokenError(Exception):

    def __init__(self, message: str = "Token inválido.") -> None:
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class TokenPayload:
    user_id: int
    role: str
    expires_at: datetime


def _get_secret() -> str:
    secret = get_settings().jwt_secret
    if not secret or len(secret.encode("utf-8")) < MIN_SECRET_BYTES:
        raise JWTConfigError(
            f"Configure JWT_SECRET no .env com pelo menos {MIN_SECRET_BYTES} bytes."
        )
    return secret


def create_access_token(user_id: int, role: str) -> str:
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id < 1:
        raise ValueError("user_id deve ser um inteiro positivo.")
    if role not in VALID_ROLES:
        raise ValueError(f"role deve ser um destes valores: {', '.join(VALID_ROLES)}.")

    secret = _get_secret()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=get_settings().jwt_expire_minutes),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> TokenPayload:
    secret = _get_secret()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("Token expirado.") from exc
    except jwt.PyJWTError as exc:
        raise InvalidTokenError() from exc

    subject = payload["sub"]
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdigit():
        raise InvalidTokenError()
    user_id = int(subject)
    if user_id < 1:
        raise InvalidTokenError()

    role = payload["role"]
    if role not in VALID_ROLES:
        raise InvalidTokenError()

    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    return TokenPayload(user_id=user_id, role=role, expires_at=expires_at)
