"""Application settings loaded safely from environment variables or `.env`.

Beginner note:
    Instead of sprinkling `os.getenv(...)` calls everywhere in the codebase, we
    centralize all configuration inside a single Pydantic `Settings` class.
    If a required setting has the wrong type, FastAPI fails fast at startup
    instead of crashing halfway through an agent run.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the repository root so `.env` works whether we launch from `/` or `/backend`.
REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[3] / "outputs"


class Settings(BaseSettings):
    """Typed runtime configuration for Scout AI."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # NVIDIA NIM OpenAI-compatible API settings
    nvidia_api_key: str = Field(default="", description="NVIDIA NIM API key (nvapi-...)")
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        description="OpenAI-compatible base URL for NVIDIA NIM",
    )

    # Dual-model routing: heavy model for planning/synthesis, fast model for tool loops
    reasoning_model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    fast_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"

    # Persistence: PostgreSQL in production, SQLite for zero-config local dev
    database_url: str = "sqlite:///./scout_ai.db"

    # Optional external API keys (tools fall back to free providers when blank)
    tavily_api_key: str = ""
    github_token: str = ""

    # Agent safety and runtime guardrails
    max_agent_iterations: int = Field(default=10, ge=1, le=25)
    require_approval_for_files: bool = True
    output_dir: Path = DEFAULT_OUTPUT_DIR
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        """Split comma-separated CORS origins into a clean list for FastAPI."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_postgres(self) -> bool:
        """Return True when configured with a PostgreSQL connection string."""
        return self.database_url.startswith("postgres")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance so `.env` is only parsed once."""
    settings = Settings()
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    return settings
