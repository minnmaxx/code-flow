"""LLM endpoint configuration for issue registry agents.

Settings come from the repository's ``env/`` directory via
:func:`code_flow.config_loader.get_env_dict`. The environment name is changeable:
pass a different ``env`` name (for example ``"test"``) or pass an explicit
mapping of values (handy for tests).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import SecretStr
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from code_flow.config_loader import DEFAULT_ENV, get_env_dict
from code_flow.issue_registry.errors import ConfigurationError

ENV_BASE_URL = "ISSUE_REGISTRY_LLM_BASE_URL"
ENV_API_KEY = "ISSUE_REGISTRY_LLM_API_KEY"
ENV_MODEL = "ISSUE_REGISTRY_LLM_MODEL"

EnvSource = str | Mapping[str, str]


@dataclass(frozen=True)
class LlmSettings:
    """Resolved connection settings for the issue registry model."""

    base_url: str
    api_key: SecretStr
    model: str


def _resolve_env(env: EnvSource) -> Mapping[str, str]:
    if isinstance(env, str):
        return get_env_dict(env)
    return env


def _required(env: Mapping[str, str], name: str) -> str:
    value = (env.get(name) or "").strip()
    if not value:
        raise ConfigurationError(
            f"missing required configuration {name}; "
            "set it in env/{env}.env or env/{env}.secret.env"
        )
    return value


def get_llm_settings(env: EnvSource = DEFAULT_ENV) -> LlmSettings:
    """Read and validate LLM settings from an environment name or value mapping."""
    values = _resolve_env(env)
    return LlmSettings(
        base_url=_required(values, ENV_BASE_URL).rstrip("/"),
        api_key=SecretStr(_required(values, ENV_API_KEY)),
        model=_required(values, ENV_MODEL),
    )


def build_issue_registry_model(
    env: EnvSource = DEFAULT_ENV,
) -> OpenAIChatModel:
    """Create the OpenAI-compatible chat model configured for issue registry agents."""
    settings = get_llm_settings(env)
    provider = OpenAIProvider(
        base_url=settings.base_url,
        api_key=settings.api_key,
    )
    return OpenAIChatModel(settings.model, provider=provider)
