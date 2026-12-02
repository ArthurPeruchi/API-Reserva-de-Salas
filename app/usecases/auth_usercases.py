from sqlalchemy.orm import Session

from app.exceptions import UnauthorizedError
from app.infrastructure.config import get_settings
from app.models import User
from app.repositories import user_repository
from app.schemas.auth import LoginRequest, TokenResponse
from app.core.security import hash_password, verify_password
from app.infrastructure.jwt_service import create_access_token

INVALID_CREDENTIALS = "E-mail ou senha inválidos."

_DUMMY_HASH = hash_password("senha-falsa-para-tempo-constante")


def authenticate_user(session: Session, email: str, password: str) -> User:
    user = user_repository.get_by_email(session, email)
    password_ok = verify_password(
        password, user.password_hash if user else _DUMMY_HASH
    )
    if user is None or not password_ok:
        raise UnauthorizedError(INVALID_CREDENTIALS)
    return user


def login_user(session: Session, data: LoginRequest) -> TokenResponse:
    user = authenticate_user(
        session, str(data.email), data.password.get_secret_value()
    )
    token = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token,
        expires_in=get_settings().jwt_expire_minutes * 60,
    )