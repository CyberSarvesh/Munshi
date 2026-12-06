"""Runtime configuration, read from environment variables (see .env.example)."""
import os
from dataclasses import dataclass

try:  # optional
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass(frozen=True)
class Settings:
    sie_base_url: str | None = os.getenv("SIE_BASE_URL") or None
    sie_api_key: str | None = os.getenv("SIE_API_KEY") or None

    # Model ids served by SIE - all swappable
    embed_model: str = os.getenv("MUNSHI_EMBED_MODEL", "BAAI/bge-m3")
    rerank_model: str = os.getenv("MUNSHI_RERANK_MODEL", "Qwen/Qwen3-Reranker-0.6B")
    extract_model: str = os.getenv("MUNSHI_EXTRACT_MODEL", "urchade/gliner_multi-v2.1")
    ocr_model: str = os.getenv("MUNSHI_OCR_MODEL", "zai-org/GLM-OCR")

    # Planner / negotiator LLM (any OpenAI-compatible endpoint, or SIE generate)
    llm_base_url: str | None = os.getenv("LLM_BASE_URL") or None
    llm_api_key: str | None = os.getenv("LLM_API_KEY") or None
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    # Off by default: drafts are templates unless this is true AND an LLM key is set.
    llm_drafts: bool = os.getenv("MUNSHI_LLM_DRAFTS", "false").lower() == "true"
    llm_timeout: float = float(os.getenv("MUNSHI_LLM_TIMEOUT", "8"))

    # Business profile - drives the legal escalation rules
    business_name: str = os.getenv("MUNSHI_BUSINESS_NAME", "Gupta Agencies")
    udyam_registered_mse: bool = os.getenv("MUNSHI_UDYAM_MSE", "true").lower() == "true"

    @property
    def offline(self) -> bool:
        """True when no SIE server is configured - Munshi then uses local fallbacks."""
        return self.sie_base_url is None and self.sie_api_key is None


settings = Settings()
