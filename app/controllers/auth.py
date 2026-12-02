from fastapi import APIRouter

from app.controllers.dependencies import CurrentUser, DbSession
from app.schemas.auth import LoginRequest, TokenResponse
from app.usecases.auth_usercases import login_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, session: DbSession):
    return login_user(session, data)


@router.get("/me")
def me(user: CurrentUser):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}