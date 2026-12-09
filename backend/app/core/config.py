"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Canonical shared configuration for all War Room subsystems."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    BACKEND_PORT: int = 8000
    FRONTEND_PORT: int = 5173

    DATABASE_URL: str = "postgresql+asyncpg://warroom:warroom@postgres:5432/warroom"
    DATABASE_URL_SYNC: str = "postgresql+psycopg://warroom:warroom@postgres:5432/warroom"

    CHROMA_HOST: str = "chromadb"
    CHROMA_PORT: int = 8001

    ARTIFACT_STORAGE_DIR: str = "/app/data/artifacts"

    LLM_PROVIDER: str = "mock"
    LLM_MODEL: str = "gemini-2.5-flash"
    LLM_API_KEY: str = ""

    EMBEDDING_PROVIDER: str = "sentence_transformers"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    JWT_SECRET_KEY: str = "dev-change-me-32-bytes-minimum-secret"
    JWT_EXPIRE_MINUTES: int = 480
    APPROVAL_TTL_MINUTES: int = 30
    INGESTION_API_KEY: str = "dev-ingest-key"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    LOG_LEVEL: str = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
