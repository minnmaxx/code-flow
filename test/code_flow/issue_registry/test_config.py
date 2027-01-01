from __future__ import annotations

from pathlib import Path

import pytest
from pydantic_ai.models.openai import OpenAIChatModel

from code_flow import config_loader
from code_flow.issue_registry import (
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_MODEL,
    ConfigurationError,
    build_issue_registry_model,
    get_env_dict,
    get_llm_settings,
)


def write_env_file(path: Path, values: dict[str, str]) -> None:
    path.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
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


def test_get_env_dict_merges_env_and_secret_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env_file(
        tmp_path / "test.env",
        {ENV_BASE_URL: "http://file/v1", ENV_MODEL: "file-model"},
    )
    write_env_file(tmp_path / "test.secret.env", {ENV_API_KEY: "file-key"})
    monkeypatch.setattr(config_loader, "ENV_DIR", tmp_path)

    assert get_env_dict("test") == {
        ENV_BASE_URL: "http://file/v1",
        ENV_MODEL: "file-model",
        ENV_API_KEY: "file-key",
    }


def test_get_llm_settings_reads_selected_env_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env_file(
        tmp_path / "test.env",
        {ENV_BASE_URL: "http://test/v1", ENV_MODEL: "test-model"},
    )
    write_env_file(tmp_path / "test.secret.env", {ENV_API_KEY: "test-key"})
    write_env_file(
        tmp_path / "local_sit.env",
        {ENV_BASE_URL: "http://local/v1", ENV_MODEL: "local-model"},
    )
    write_env_file(tmp_path / "local_sit.secret.env", {ENV_API_KEY: "local-key"})
    monkeypatch.setattr(config_loader, "ENV_DIR", tmp_path)

    test_settings = get_llm_settings("test")
    local_settings = get_llm_settings("local_sit")

    assert test_settings.base_url == "http://test/v1"
    assert test_settings.model == "test-model"
    assert test_settings.api_key.get_secret_value() == "test-key"
    assert local_settings.base_url == "http://local/v1"
    assert local_settings.model == "local-model"
    assert local_settings.api_key.get_secret_value() == "local-key"


def test_process_environment_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env_file(
        tmp_path / "test.env",
        {ENV_BASE_URL: "http://file/v1", ENV_MODEL: "file-model"},
    )
    write_env_file(tmp_path / "test.secret.env", {ENV_API_KEY: "file-key"})
    monkeypatch.setattr(config_loader, "ENV_DIR", tmp_path)
    monkeypatch.setenv(ENV_BASE_URL, "http://terminal/v1")
    monkeypatch.setenv(ENV_API_KEY, "terminal-key")
    monkeypatch.setenv(ENV_MODEL, "terminal-model")

    settings = get_llm_settings("test")

    assert settings.base_url == "http://file/v1"
    assert settings.model == "file-model"
    assert settings.api_key.get_secret_value() == "file-key"


def test_missing_environment_raises_file_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env_file(tmp_path / "test.env", {ENV_MODEL: "file-model"})
    monkeypatch.setattr(config_loader, "ENV_DIR", tmp_path)

    with pytest.raises(FileNotFoundError, match="Available environments: test"):
        get_env_dict("local_sit")
