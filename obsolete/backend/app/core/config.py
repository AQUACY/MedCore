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

    app_name: str = "MedCore"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    secret_key: str = "change-me-in-production-medcore-secret-key-32chars"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    algorithm: str = "HS256"

    database_url: str = "mysql+pymysql://medcore:medcore@localhost:3306/medcore"

    redis_url: str = "redis://localhost:6379/0"

    upload_dir: str = "uploads"
    max_upload_size_mb: int = 20
    allowed_upload_extensions: str = ".jpg,.jpeg,.png,.gif,.webp,.pdf,.doc,.docx,.xls,.xlsx,.txt,.log,.zip"

    cors_origins: str = "http://localhost:9000,http://localhost:8080,http://127.0.0.1:9000"

    ticket_number_pattern: str = "MED-ICT-{YYYY}-{#####}"
    seed_admin_email: str = "admin@medcore.local"
    seed_admin_password: str = "Admin@12345"
    seed_admin_name: str = "System Administrator"

    # MedCore AI / Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout: int = 120
    ollama_temperature: float = 0.3
    ollama_num_ctx: int = 4096
    ollama_num_predict: int = 1024
    ai_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_extensions_list(self) -> list[str]:
        return [e.strip().lower() for e in self.allowed_upload_extensions.split(",") if e.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
