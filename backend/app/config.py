from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]  # repo root: c:\pessoal\cs2-tactical


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = 18420
    database_path: str = str(BASE_DIR / "data" / "copilot.db")
    cors_origins: str = "http://localhost:15173,http://127.0.0.1:15173"

    # Valve CS2 Game State Integration (GSI)
    cs2_gsi_auth_token: str = "cs2_copilot_local_secret"

    # Provider-agnostic AI settings (used in Phase 3)
    ai_provider: str = "openai"
    ai_model: str = "gpt-4o-mini"
    ai_fast_model: str = ""
    ai_vision_model: str = "gpt-4o"
    ai_whisper_model: str = "whisper-1"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    ollama_base_url: str = "http://localhost:11434/v1"

    # Player Profile & Demo Auto-Watcher (100% Offline-First)
    player_nickname: str = "XGundiX"
    demos_watch_dir: str = ""
    demos_auto_watch_enabled: bool = False
    demo_storage_mode: str = "compress_zst"  # compress_zst | db_only | keep_raw

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.database_path)
        if not p.is_absolute():
            p = (BASE_DIR / "backend" / p).resolve()
        return p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
