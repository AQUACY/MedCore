from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ENV_FILE = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE) if _ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MedCore Knowledge"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    auto_migrate: bool = True

    secret_key: str = "change-me-knowledge-secret-key-not-shared"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    algorithm: str = "HS256"

    database_url: str = "mysql+pymysql://root@localhost:3306/medcore_knowledge"

    cors_origins: str = "http://127.0.0.1:5175,http://localhost:5175"

    storage_dir: str = "storage"
    max_upload_size_mb: int = 100
    allowed_upload_mimes: str = (
        "application/pdf,"
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document,"
        "text/markdown,text/plain,image/png,image/jpeg,image/tiff"
    )
    default_review_period_months: int = 12

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:1.5b"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_timeout: int = 120

    seed_admin_email: str = "admin@medcore.local"
    seed_admin_password: str = "Admin@12345"
    seed_admin_name: str = "System Administrator"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_mime_list(self) -> list[str]:
        return [m.strip() for m in self.allowed_upload_mimes.split(",") if m.strip()]

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_dir)
        if not path.is_absolute():
            path = _BACKEND_DIR / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
