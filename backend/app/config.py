"""Application configuration and resilient Gemini -> Groq -> OpenRouter LLM factory."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional, Sequence

from langchain_core.messages import BaseMessage
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

ROOT_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Runtime settings loaded from root .env or environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_PATH) if ROOT_ENV_PATH.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql://eye7:eye7_dev_password@localhost:5432/eye7_carepilot"

    GOOGLE_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    GEMINI_REASONING_MODEL: str = "gemini-2.5-flash"
    GEMINI_FAST_MODEL: str = "gemini-2.5-flash-lite"
    GROQ_FAST_MODEL: str = "llama-3.3-70b-versatile"
    OPENROUTER_HEAVY_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"
    OPENROUTER_AUTO_MODEL: str = "openrouter/auto"

    WHATSAPP_VERIFY_TOKEN: str = "eye7_carepilot_verify_2026"
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""

    DEMO_MODE: bool = True
    FRONTEND_URL: str = "http://localhost:3000"

    SUPER_ADMIN_EMAIL: str = "superadmin@carepilot.in"
    SUPER_ADMIN_PASSWORD: str = "CarePilot@Super2026"
    SUPER_ADMIN_JWT_SECRET: str = "dev_super_admin_jwt_secret_change_in_prod"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def _is_usable_key(key: str) -> bool:
    if not key:
        return False
    lowered = key.strip().lower()
    return not (
        lowered.startswith("your_")
        or lowered.startswith("paste_")
        or lowered.startswith("placeholder")
        or lowered.startswith("sk-placeholder")
        or lowered in {"changeme", "none", "test", "dummy"}
    )


def _build_provider_candidates(fast: bool = False) -> list[tuple[str, Any]]:
    settings = get_settings()
    candidates: list[tuple[str, Any]] = []

    if _is_usable_key(settings.GOOGLE_API_KEY):
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI

            model = settings.GEMINI_FAST_MODEL if fast else settings.GEMINI_REASONING_MODEL
            candidates.append(
                (
                    f"gemini:{model}",
                    ChatGoogleGenerativeAI(
                        model=model,
                        google_api_key=settings.GOOGLE_API_KEY,
                        temperature=0.2,
                        max_retries=1,
                    ),
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.debug("Gemini init skipped: %s", exc)

    if _is_usable_key(settings.GROQ_API_KEY):
        try:
            from langchain_groq import ChatGroq

            candidates.append(
                (
                    f"groq:{settings.GROQ_FAST_MODEL}",
                    ChatGroq(
                        model=settings.GROQ_FAST_MODEL,
                        groq_api_key=settings.GROQ_API_KEY,
                        temperature=0.2,
                        max_retries=1,
                    ),
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.debug("Groq init skipped: %s", exc)

    if _is_usable_key(settings.OPENROUTER_API_KEY):
        try:
            from langchain_openai import ChatOpenAI

            model = settings.OPENROUTER_AUTO_MODEL if fast else settings.OPENROUTER_HEAVY_MODEL
            candidates.append(
                (
                    f"openrouter:{model}",
                    ChatOpenAI(
                        model=model,
                        api_key=settings.OPENROUTER_API_KEY,
                        base_url="https://openrouter.ai/api/v1",
                        temperature=0.2,
                        max_retries=1,
                    ),
                )
            )
        except Exception as exc:  # pragma: no cover
            logger.debug("OpenRouter init skipped: %s", exc)

    return candidates


def invoke_llm_with_fallback(
    messages: Sequence[BaseMessage],
    *,
    fast: bool = False,
    structured_schema: Any = None,
) -> Optional[Any]:
    """
    Invoke LLM chaining Gemini -> Groq -> OpenRouter.
    Returns None if all providers fail or no live keys are configured,
    allowing callers to execute deterministic fallbacks seamlessly.
    """
    for name, llm in _build_provider_candidates(fast=fast):
        try:
            runnable = llm.with_structured_output(structured_schema) if structured_schema else llm
            result = runnable.invoke(list(messages))
            if result is not None:
                return result
        except Exception as exc:
            logger.warning("LLM provider %s failed (%s); trying next fallback.", name, exc)
            continue
    return None
