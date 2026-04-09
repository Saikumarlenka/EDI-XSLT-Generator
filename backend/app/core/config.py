"""
config.py — Central configuration for the entire backend.

WHY THIS FILE EXISTS:
  Instead of calling os.getenv("DATABASE_URL") in 10 different files,
  we load all environment variables ONCE here using pydantic-settings.
  Every other module does: from app.core.config import settings

HOW IT WORKS:
  Pydantic reads the .env file and validates every value.
  If a required variable is missing, the app refuses to start — which
  is exactly what we want (fail fast, not fail silently in production).
"""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App identity
    app_name: str = "XSLT Generator"
    app_env: str = "development"
    debug: bool = True

    # PostgreSQL — stores job history, status, generated XSLT
    database_url: str
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "postgres"
    postgres_port: int = 5432

    # Redis — Celery broker + result backend
    redis_url: str = "redis://redis:6379/0"

    # Ollama — local LLM server running LLaMA 3 and DeepSeek
    ollama_base_url: str = "http://ollama:11434"
    llama_model: str = "llama3:8b"
    deepseek_model: str = "deepseek-coder-v2:16b"

    # ChromaDB — vector store for RAG retrieval
    chroma_host: str = "chromadb"
    chroma_port: int = 8000
    chroma_collection: str = "xslt_snippets"

    # CORS — which origins React is allowed to call from
    cors_origins: list[str] = [
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",
    ]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """
    lru_cache ensures Settings() is only constructed once.
    Subsequent calls return the cached instance — no repeated .env reads.
    """
    return Settings()


# Module-level singleton — import this everywhere
settings = get_settings()
