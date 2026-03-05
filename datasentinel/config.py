"""Application configuration via environment variables."""

from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """DataSentinel configuration."""

    # Application database (stores tenants, profiles, incidents)
    DATABASE_URL: str = "sqlite+aiosqlite:///./datasentinel.db"

    # LLM configuration
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_API_KEY: Optional[str] = None

    # Profiler settings
    DEFAULT_SCAN_INTERVAL_MINUTES: int = 30
    DRIFT_ZSCORE_THRESHOLD: float = 3.0
    DRIFT_PCT_CHANGE_THRESHOLD: float = 50.0  # percent

    # SQL sandbox
    MAX_SQL_ROWS: int = 500
    SQL_TIMEOUT_SECONDS: int = 30

    # Agent
    MAX_AGENT_ITERATIONS: int = 8

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # Warehouse data directory (per-tenant SQLite files live here)
    WAREHOUSE_DIR: str = "./warehouses"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
