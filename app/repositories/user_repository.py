from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User


def get_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(func.lower(User.email) == email.lower()))


def add_user(session: Session, *, name: str, email: str, password_hash: str) -> User:
    user = User(name=name, email=email, password_hash=password_hash, role="user")
    session.add(user)
    return user

def get_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)
