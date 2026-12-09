from datetime import datetime, timezone
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ReservationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room_id: int = Field(gt=0)
    start: AwareDatetime
    end: AwareDatetime
    reason: Reason

    @field_validator("start")
    @classmethod
    def validate_start_not_in_past(cls, value: datetime) -> datetime:
        if value < datetime.now(timezone.utc):
            raise ValueError("Não é possível reservar no passado.")
        return value

    @field_validator("end")
    @classmethod
    def validate_end_after_start(cls, value: datetime, info: ValidationInfo) -> datetime:
        start = info.data.get("start")
        if start is not None and value <= start:
            raise ValueError("O fim deve ser depois do início.")
        return value


class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    user_id: int
    start: datetime
    end: datetime
    reason: str

class ReservationPage(BaseModel):
    items: list[ReservationOut]
    total: int
    page: int
    size: int