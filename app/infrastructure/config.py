from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_ignore_empty=True
    )

    database_url: str
    admin_email: str | None = None
    admin_password: str | None = None
    jwt_secret: str | None = None
    jwt_expire_minutes: int = Field(default=60, gt=0, le=1440)

@lru_cache
def get_settings() -> Settings:
    return Settings()
