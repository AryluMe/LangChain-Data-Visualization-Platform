from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings


class AppSettings(BaseSettings):
    """Application configuration loaded from environment variables."""

    deepseek_api_key: Optional[str] = None
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_cache_dir: Optional[Path] = None

    temp_dir: Path = Path(".cache/uploads")
    persist_vector_store: bool = False
    vector_store_path: Path = Path(".cache/vectorstore")

    report_output_dir: Path = Path(".cache/reports")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    """Return cached application settings."""
    settings = AppSettings()
    settings.temp_dir.mkdir(parents=True, exist_ok=True)
    settings.report_output_dir.mkdir(parents=True, exist_ok=True)
    if settings.persist_vector_store:
        settings.vector_store_path.mkdir(parents=True, exist_ok=True)
    return settings
