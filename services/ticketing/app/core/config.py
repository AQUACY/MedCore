from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MedCore Ticketing"
    secret_key: str = "medcore-dev-shared-secret-change-me"
    algorithm: str = "HS256"
    database_url: str = "mysql+pymysql://root@localhost:3306/medcore_ticketing"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000"
    public_base_url: str = "http://127.0.0.1:8001"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
