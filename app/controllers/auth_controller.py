from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.controllers.dependencies import CurrentUser, DbSession
from app.infrastructure.database import get_db
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate, UserRead
from app.usecases.auth_usecases import login_user, register_user

router = APIRouter(prefix="/api", tags=["Autenticação"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, session: Session = Depends(get_db)):
    return register_user(session, data)


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, session: DbSession):
    return login_user(session, data)


@router.get("/auth/me", response_model=UserRead)
def me(user: CurrentUser):
    return user