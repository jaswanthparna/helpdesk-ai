from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "HelpDesk AI"

    POSTGRES_HOST: str = "127.0.0.1"
    POSTGRES_PORT: int = Field(default=5433, ge=1, le=65535)

    POSTGRES_USER: str
    POSTGRES_PASSWORD: SecretStr
    POSTGRES_DB: str

    EMBEDDING_DIMENSION: int = 768

    DEMO_MODE: bool = True

    JWT_SECRET: SecretStr | None = None

    JWT_ACCESS_TOKEN_MINUTES: int = Field(
        default=30,
        ge=1,
        le=60,
    )

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD.get_secret_value(),
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()