"""Load environment configuration from the repository's env/ directory.

Environment files are the single source of truth for configuration:

- ``env/{env}.env`` holds non-secret settings and is committed.
- ``env/{env}.secret.env`` holds secrets and is git-ignored; copy
  ``env/.secret.env.template`` to create one.

Values from the process/terminal environment are never read.
"""

from __future__ import annotations

from pathlib import Path

from dotenv import dotenv_values

ENV_DIR = Path(__file__).resolve().parents[2] / "env"
DEFAULT_ENV = "local_sit"


def _get_env_files(env: str) -> list[Path]:
    """Return the env file paths for a given environment."""
    return [ENV_DIR / f"{env}.env", ENV_DIR / f"{env}.secret.env"]


def _available_envs() -> list[str]:
    """Return the names of environments present under ``ENV_DIR``."""
    if not ENV_DIR.is_dir():
        return []
    return sorted(
        path.name.removesuffix(".env")
        for path in ENV_DIR.glob("*.env")
        if not path.name.startswith(".") and not path.name.endswith(".secret.env")
    )


def _load_env_values(env: str) -> dict[str, str]:
    """Load values from ``env/{env}.env`` and ``env/{env}.secret.env``."""
    env_files = _get_env_files(env)
    found_files = [path for path in env_files if path.exists()]
    if not found_files:
        available = ", ".join(_available_envs()) or "(none)"
        raise FileNotFoundError(
            f"Environment '{env}' not found. "
            f"Expected one or more of: {', '.join(str(path) for path in env_files)}. "
            f"Available environments: {available}"
        )

    env_values: dict[str, str] = {}
    for env_file in found_files:
        env_values.update(
            {
                key: value
                for key, value in dotenv_values(env_file).items()
                if value is not None
            }
        )
    return env_values


def get_env_dict(env: str = DEFAULT_ENV) -> dict[str, str]:
    """Return a dictionary of values from ``env/{env}.env`` and its secret file."""
    return _load_env_values(env)
