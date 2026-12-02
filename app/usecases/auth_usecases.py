from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.exceptions import ConflictError
from app.models import User
from app.repositories import user_repository
from app.schemas.user import UserCreate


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
