from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.infrastructure.database import get_db
from app.schemas.user import UserCreate, UserRead
from app.usecases.register_user import register_user

router = APIRouter(prefix="/api", tags=["Usuários"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, session: Session = Depends(get_db)):
    return register_user(session, data)
