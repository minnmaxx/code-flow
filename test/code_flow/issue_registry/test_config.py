from __future__ import annotations

import os
from pathlib import Path

import pytest
from pydantic_ai.models.openai import OpenAIChatModel

from code_flow.issue_registry import (
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_MODEL,
    ConfigurationError,
    build_issue_registry_model,
    get_llm_settings,
    load_env_file,
)


def test_get_llm_settings_reads_environment() -> None:
    settings = get_llm_settings(
        {
            ENV_BASE_URL: "  http://localhost:11434/v1/  ",
            ENV_API_KEY: "  secret-key  ",
            ENV_MODEL: "  qwen3  ",
        }
    )

    assert settings.base_url == "http://localhost:11434/v1"
    assert settings.model == "qwen3"
    assert settings.api_key.get_secret_value() == "secret-key"


@pytest.mark.parametrize("missing", [ENV_BASE_URL, ENV_API_KEY, ENV_MODEL])
def test_missing_setting_raises_configuration_error(missing: str) -> None:
    env = {
        ENV_BASE_URL: "http://localhost:11434/v1",
        ENV_API_KEY: "secret-key",
        ENV_MODEL: "qwen3",
    }
    del env[missing]

    with pytest.raises(ConfigurationError, match=missing):
        get_llm_settings(env)


def test_blank_setting_raises_configuration_error() -> None:
    env = {
        ENV_BASE_URL: "http://localhost:11434/v1",
        ENV_API_KEY: "secret-key",
        ENV_MODEL: "   ",
    }

    with pytest.raises(ConfigurationError, match=ENV_MODEL):
        get_llm_settings(env)


def test_build_model_uses_configured_endpoint_and_model() -> None:
    model = build_issue_registry_model(
        {
            ENV_BASE_URL: "http://localhost:11434/v1",
            ENV_API_KEY: "secret-key",
            ENV_MODEL: "qwen3",
        }
    )

    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "qwen3"
    assert str(model.provider.base_url).rstrip("/") == "http://localhost:11434/v1"
    assert model.provider.client.api_key == "secret-key"


def test_load_env_file_loads_missing_values_without_overriding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / "test.env"
    env_file.write_text(
        f"{ENV_BASE_URL}=http://file/v1\n"
        f"{ENV_API_KEY}=file-key\n"
        f"{ENV_MODEL}=file-model\n",
        encoding="utf-8",
    )
    monkeypatch.delenv(ENV_MODEL, raising=False)
    monkeypatch.setenv(ENV_BASE_URL, "http://existing/v1")

    load_env_file(env_file)

    assert os.environ[ENV_MODEL] == "file-model"
    assert os.environ[ENV_BASE_URL] == "http://existing/v1"
