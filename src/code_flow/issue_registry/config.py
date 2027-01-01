"""Environment-driven LLM endpoint configuration for issue registry agents."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from code_flow.issue_registry.errors import ConfigurationError

ENV_BASE_URL = "ISSUE_REGISTRY_LLM_BASE_URL"
ENV_API_KEY = "ISSUE_REGISTRY_LLM_API_KEY"
ENV_MODEL = "ISSUE_REGISTRY_LLM_MODEL"

DEFAULT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


@dataclass(frozen=True)
class LlmSettings:
    """Resolved connection settings for the issue registry model."""

    base_url: str
    api_key: SecretStr
    model: str


def load_env_file(path: str | Path | None = None) -> None:
    """Load a dotenv file without overriding already-set environment variables."""
    env_path = Path(path) if path is not None else DEFAULT_ENV_FILE
    load_dotenv(env_path, override=False)


def _required(env: Mapping[str, str], name: str) -> str:
    value = (env.get(name) or "").strip()
    if not value:
        raise ConfigurationError(
            f"missing required environment variable {name}; set it in .env or the environment"
        )
    return value


def get_llm_settings(env: Mapping[str, str] | None = None) -> LlmSettings:
    """Read and validate LLM settings from the given env or process environment."""
    if env is None:
        load_env_file()
        env = os.environ
    return LlmSettings(
        base_url=_required(env, ENV_BASE_URL).rstrip("/"),
        api_key=SecretStr(_required(env, ENV_API_KEY)),
        model=_required(env, ENV_MODEL),
    )


def build_issue_registry_model(
    env: Mapping[str, str] | None = None,
) -> OpenAIChatModel:
    """Create the OpenAI-compatible chat model configured for issue registry agents."""
    settings = get_llm_settings(env)
    provider = OpenAIProvider(
        base_url=settings.base_url,
        api_key=settings.api_key,
    )
    return OpenAIChatModel(settings.model, provider=provider)
