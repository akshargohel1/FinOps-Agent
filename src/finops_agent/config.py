"""Application configuration using Pydantic Settings."""

from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data"


class Settings(BaseSettings):
    """Runtime settings for FinOps-Agent."""

    model_config = SettingsConfigDict(env_prefix="FINOPS_", env_file=".env", extra="ignore")

    app_name: str = "FinOps-Agent"
    environment: str = "development"
    data_dir: Path = _default_data_dir()

    # Optional FinBridge C# MCP integration endpoint
    finbridge_mcp_url: Optional[str] = None

    # Optional live Anthropic Claude key; falls back to deterministic local synthesizer when unset
    anthropic_api_key: Optional[str] = None
    anthropic_model: str = "claude-sonnet-4-20250514"

    # Governance & security defaults
    enforce_read_only_mcp: bool = True
    require_human_approval: bool = True


settings = Settings()
