from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.exceptions import ForbiddenError, UnauthorizedError
from app.infrastructure.database import get_db
from app.models import User
from app.repositories import user_repository
from app.schemas.common import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PaginationParams
from app.infrastructure.jwt_service import InvalidTokenError, decode_access_token

DbSession = Annotated[Session, Depends(get_db)]

bearer_scheme = HTTPBearer(auto_error=False)


def get_pagination(
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> PaginationParams:
    """Lê e valida page e size da query string."""
    return PaginationParams(page=page, size=size)


def get_current_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    """Autentica a requisição pelo token Bearer e devolve o usuário do banco."""
    if credentials is None:
        raise UnauthorizedError()
    try:
        payload = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise UnauthorizedError(exc.message) from exc

    user = user_repository.get_by_id(session, payload.user_id)
    if user is None: 
        raise UnauthorizedError("Token inválido.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise ForbiddenError("Acesso restrito a administradores.")
    return user