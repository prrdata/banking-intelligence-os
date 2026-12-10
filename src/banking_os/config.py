"""Centralized configuration for Banking Intelligence OS.

Enterprise Design Note:
    All paths, CBUAE regulatory thresholds, and LLM settings live in a single
    validated Pydantic Settings object. In a real bank, these values are injected
    via Kubernetes Secrets / Azure Key Vault / HashiCorp Vault as environment
    variables — zero hardcoded credentials or magic numbers in business logic.
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    bank_name: str = "Emirates Horizon Bank (UAE Demo)"
    currency: str = "AED"

    # Storage paths
    warehouse_path: Path = PROJECT_ROOT / "data" / "warehouse.duckdb"
    raw_data_dir: Path = PROJECT_ROOT / "data" / "raw"
    models_dir: Path = PROJECT_ROOT / "data" / "models"
    knowledge_base_dir: Path = PROJECT_ROOT / "knowledge_base"

    # LLM configuration (pluggable adapter: auto | gemini | openai | ollama | mock)
    llm_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""

    # UAE Central Bank (CBUAE) regulatory constants
    cbuae_max_dbr_salaried: float = 0.50
    cbuae_max_dbr_pensioner: float = 0.30
    cbuae_card_limit_dbr_factor: float = 0.05  # 5% of credit limit counts toward DBR
    cbuae_early_settlement_fee_cap_aed: float = 10_000.0
    cbuae_complaint_sla_days: int = 5

    # Governance
    enable_pii_masking: bool = True
    enable_audit_log: bool = True


settings = Settings()
