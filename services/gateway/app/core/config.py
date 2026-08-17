from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MedCore AI Gateway"
    secret_key: str = "medcore-dev-shared-secret-change-me"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    refresh_token_expire_days: int = 14
    database_url: str = "mysql+pymysql://root@localhost:3306/medcore_ai"
    ticketing_base_url: str = "http://127.0.0.1:8006"
    hms_base_url: str = "http://127.0.0.1:8010"
    knowledge_base_url: str = "http://127.0.0.1:8011"
    claimit_base_url: str = ""
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5175,http://localhost:5175"

    # Local Ollama brain (llama3.2 is lighter; set OLLAMA_MODEL=qwen2.5:7b if RAM allows)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:latest"
    ollama_timeout_seconds: float = 240.0
    ollama_temperature: float = 0.3
    ollama_num_ctx: int = 4096
    ollama_max_tool_rounds: int = 3
    # Keeps the model resident so each turn skips a cold load
    ollama_keep_alive: str = "30m"
    # Caps rambling replies — generation is the slow part on modest GPUs
    ollama_num_predict: int = 220
    ollama_preload_on_startup: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
