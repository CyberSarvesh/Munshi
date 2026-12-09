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
    stt_model: str = os.getenv("MUNSHI_STT_MODEL", "openai/whisper-large-v3-turbo")
    # The owner agent's LLM, hosted on SIE (tool calling). Any SIE chat model with tool support works.
    agent_model: str = os.getenv("MUNSHI_AGENT_MODEL", "google/gemma-4-31B-it:h100-96k-hires-out8k-no-spec")  # ~2-6 s a turn
    # Google Cloud, optional: text-to-speech for the spoken brief, and a speech-to-text fallback when SIE is down.
    # Either an API key restricted to those two APIs, or a service-account key file (needs google-auth).
    google_api_key: str | None = os.getenv("GOOGLE_API_KEY") or None
    google_credentials: str | None = os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or None
    google_tts_voice: str | None = os.getenv("GOOGLE_TTS_VOICE") or None   # e.g. hi-IN-Neural2-A

    # The LLM that words customers' messages: an SIE-hosted model by default. Set LLM_BASE_URL / LLM_API_KEY only
    # to use an outside OpenAI-compatible endpoint instead.
    llm_base_url: str | None = os.getenv("LLM_BASE_URL") or None
    llm_api_key: str | None = os.getenv("LLM_API_KEY") or None
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")                      # outside endpoint only
    draft_model: str = os.getenv("MUNSHI_DRAFT_MODEL", agent_model)              # on SIE
    # On by default: every LLM draft is fact-checked against the ledger and Guardian-checked, and the template is
    # used whenever a check fails or no LLM answers. false = templates only.
    llm_drafts: bool = os.getenv("MUNSHI_LLM_DRAFTS", "true").lower() == "true"
    llm_timeout: float = float(os.getenv("MUNSHI_LLM_TIMEOUT", "8"))
    # Reading customers' replies: Gemma on SIE picks the intent (about 0.6 s), the reranker is the fallback.
    # The safety and order rules still run first. false = reranker only.
    llm_intent: bool = os.getenv("MUNSHI_LLM_INTENT", "true").lower() == "true"
    intent_model: str = os.getenv("MUNSHI_INTENT_MODEL", agent_model)

    # Business profile - drives the legal escalation rules
    business_name: str = os.getenv("MUNSHI_BUSINESS_NAME", "Gupta Agencies")
    udyam_registered_mse: bool = os.getenv("MUNSHI_UDYAM_MSE", "true").lower() == "true"

    @property
    def offline(self) -> bool:
        """True when no SIE server is configured - Munshi then uses local fallbacks."""
        return self.sie_base_url is None and self.sie_api_key is None


settings = Settings()
