import os
import logging
from typing import Optional, Literal
from pydantic import BaseModel, field_validator, model_validator, Field
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Consistently load environment variables
load_dotenv()

class AppConfig(BaseModel):
    # Database
    db_user: str = Field(default_factory=lambda: os.getenv("DB_USER", "postgres"))
    db_password: str = Field(default_factory=lambda: os.getenv("DB_PASSWORD", ""))
    db_host: str = Field(default_factory=lambda: os.getenv("DB_HOST", "localhost"))
    db_port: str = Field(default_factory=lambda: os.getenv("DB_PORT", "5432"))
    db_name: str = Field(default_factory=lambda: os.getenv("DB_NAME", "paperquery_db"))
    db_readonly_user: Optional[str] = Field(default_factory=lambda: os.getenv("DB_READONLY_USER"))
    db_readonly_password: Optional[str] = Field(default_factory=lambda: os.getenv("DB_READONLY_PASSWORD"))

    # Connection Pool settings
    db_pool_min_size: int = Field(default_factory=lambda: int(os.getenv("DB_POOL_MIN_SIZE", "2")))
    db_pool_max_size: int = Field(default_factory=lambda: int(os.getenv("DB_POOL_MAX_SIZE", "10")))
    db_pool_timeout: float = Field(default_factory=lambda: float(os.getenv("DB_POOL_TIMEOUT", "30.0")))

    # SQL Security Config (Phase 13)
    sql_statement_timeout_ms: int = Field(default_factory=lambda: int(os.getenv("SQL_STATEMENT_TIMEOUT_MS", "5000")), validate_default=True)
    sql_max_limit: int = Field(default_factory=lambda: int(os.getenv("SQL_MAX_LIMIT", "100")), validate_default=True)

    # API Keys
    openai_api_key: Optional[str] = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    gemini_api_key: Optional[str] = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY"))
    openrouter_api_key: Optional[str] = Field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY"))

    # General LLM Fallbacks
    llm_provider: Optional[str] = Field(default_factory=lambda: os.getenv("LLM_PROVIDER"))
    llm_model: Optional[str] = Field(default_factory=lambda: os.getenv("LLM_MODEL"))

    # Specific Roles
    generator_provider: Optional[str] = Field(default_factory=lambda: os.getenv("GENERATOR_PROVIDER"))
    generator_model: Optional[str] = Field(default_factory=lambda: os.getenv("GENERATOR_MODEL"))
    judge_provider: Optional[str] = Field(default_factory=lambda: os.getenv("JUDGE_PROVIDER"))
    judge_model: Optional[str] = Field(default_factory=lambda: os.getenv("JUDGE_MODEL"))

    ollama_base_url: str = Field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))

    # Caching and State
    retrieval_cache_max_entries: int = Field(default_factory=lambda: os.getenv("RETRIEVAL_CACHE_MAX_ENTRIES", "1000"), validate_default=True)
    cache_enabled: bool = Field(default_factory=lambda: os.getenv("CACHE_ENABLED", "true").lower() == "true", validate_default=True)
    conversation_max_turns: int = Field(default_factory=lambda: os.getenv("CONVERSATION_MAX_TURNS", "10"), validate_default=True)
    token_budget: int = Field(default_factory=lambda: os.getenv("TOKEN_BUDGET", "15000"), validate_default=True)
    llm_timeout: int = Field(default_factory=lambda: os.getenv("LLM_TIMEOUT", "120"), validate_default=True)
    rrf_k: int = Field(default_factory=lambda: os.getenv("RRF_K", "60"), validate_default=True)

    # M10 Config (Prepared)
    llm_fallback_enabled: bool = Field(default_factory=lambda: os.getenv("LLM_FALLBACK_ENABLED", "false").lower() == "true")
    llm_fallback_provider: Optional[str] = Field(default_factory=lambda: os.getenv("LLM_FALLBACK_PROVIDER"))
    llm_fallback_model: Optional[str] = Field(default_factory=lambda: os.getenv("LLM_FALLBACK_MODEL"))
    evaluation_strict_provider: bool = Field(default_factory=lambda: os.getenv("EVALUATION_STRICT_PROVIDER", "true").lower() == "true")

    # Reranker Mode
    reranker_enabled: bool = Field(default_factory=lambda: os.getenv("RERANKER_ENABLED", "true").lower() == "true")

    @field_validator("retrieval_cache_max_entries", "conversation_max_turns", "token_budget", "llm_timeout", "rrf_k", "sql_statement_timeout_ms", "sql_max_limit")
    @classmethod
    def check_positive(cls, v: int) -> int:
        if v < 0:
            raise ValueError(f"Value must be non-negative. Got {v}.")
        return v

    @model_validator(mode="after")
    def validate_providers_and_keys(self) -> "AppConfig":
        active_providers = set()

        def resolve_provider(role_provider: Optional[str]) -> str:
            p = role_provider or self.llm_provider
            if not p:
                if self.gemini_api_key:
                    p = "gemini"
                elif self.openai_api_key:
                    p = "openai"
                else:
                    p = "mock"
            return p.lower()

        gen_prov = resolve_provider(self.generator_provider)
        active_providers.add(gen_prov)

        judge_prov = resolve_provider(self.judge_provider)
        active_providers.add(judge_prov)

        if self.llm_fallback_enabled and self.llm_fallback_provider:
            active_providers.add(self.llm_fallback_provider.lower())

        supported_providers = {"openrouter", "openai", "gemini", "ollama", "mock"}
        for p in active_providers:
            if p not in supported_providers:
                raise ValueError(f"Invalid provider: {p}. Supported: {supported_providers}")

        # Check API keys only for ACTIVE providers
        if "openrouter" in active_providers and not self.openrouter_api_key:
            raise ValueError("OpenRouter API key is required because OpenRouter is an active provider.")
        if "openai" in active_providers and not self.openai_api_key:
            raise ValueError("OpenAI API key is required because OpenAI is an active provider.")
        if "gemini" in active_providers and not self.gemini_api_key:
            raise ValueError("Gemini API key is required because Gemini is an active provider.")

        # Fallback constraints
        if self.llm_fallback_enabled:
            if not self.llm_fallback_provider:
                raise ValueError("LLM_FALLBACK_PROVIDER must be set when LLM_FALLBACK_ENABLED is true.")
            if gen_prov == self.llm_fallback_provider.lower():
                raise ValueError("Primary generator provider and fallback provider cannot be identical when fallback is enabled.")

        return self

def get_config() -> AppConfig:
    try:
        return AppConfig()
    except Exception as e:
        # Sanitize output by not including the raw validation error which might dump the dict (containing keys)
        # Pydantic 2 ValidationError includes inputs. We want to avoid printing them.
        error_msg = str(e)
        if "API key" in error_msg:
            raise RuntimeError("Configuration validation failed: Required API key missing for an active provider.")
        elif "Invalid provider" in error_msg:
            raise RuntimeError("Configuration validation failed: Unsupported provider configured.")
        elif "non-negative" in error_msg:
            raise RuntimeError("Configuration validation failed: Numeric bounds error.")
        elif "Primary generator provider and fallback provider" in error_msg:
            raise RuntimeError("Configuration validation failed: Primary and fallback providers cannot be identical.")
        else:
            raise RuntimeError("Configuration validation failed due to invalid environment variables.")

# Singleton configuration instance
config = get_config()
