from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.exceptions import ConflictError, UnauthorizedError
from app.infrastructure.config import get_settings
from app.infrastructure.jwt_service import create_access_token
from app.models import User
from app.repositories import user_repository
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate

INVALID_CREDENTIALS = "E-mail ou senha inválidos."

_DUMMY_HASH = hash_password("senha-falsa-falsa-muito-falsa")


def register_user(session: Session, data: UserCreate) -> User:
    if user_repository.get_by_email(session, str(data.email)) is not None:
        raise ConflictError("Este e-mail já está cadastrado.")

    user = user_repository.add_user(
        session,
        name=data.name,
        email=str(data.email),
        password_hash=hash_password(data.password.get_secret_value()),
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        # A restrição UNIQUE também cobre cadastros simultâneos do mesmo e-mail.
        if user_repository.get_by_email(session, str(data.email)) is not None:
            raise ConflictError("Este e-mail já está cadastrado.") from None
        raise

    session.refresh(user)
    return user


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