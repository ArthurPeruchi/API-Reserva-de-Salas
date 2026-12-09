from datetime import datetime

from sqlalchemy import insert, literal, select
from sqlalchemy.orm import Session

from app.models import Reservation


def create_if_available(
    session: Session, *, room_id: int, user_id: int,
    start: datetime, end: datetime, reason: str,
) -> Reservation | None:
    """Insere somente se o intervalo [start, end) estiver livre na mesma sala.

    No SQLite, consultar e inserir no mesmo INSERT ... SELECT evita a janela
    entre uma consulta separada e o INSERT de duas requisições concorrentes.
    A transação continua sob responsabilidade do caso de uso.
    """
    overlapping = select(Reservation.id).where(
        Reservation.room_id == room_id,
        Reservation.start < end,
        Reservation.end > start,
    ).exists()
    values = {
        "room_id": room_id,
        "user_id": user_id,
        "start": start,
        "end": end,
        "reason": reason,
    }
    # Preserva UtcDateTime também nos valores do SELECT: offsets diferentes
    # devem ser convertidos para UTC antes de gravar e comparar no banco.
    columns = Reservation.__table__.c
    candidate = select(*(
        literal(value, type_=columns[name].type) for name, value in values.items()
    )).where(~overlapping)
    statement = insert(Reservation).from_select(list(values), candidate).returning(Reservation)
    return session.scalar(statement)
