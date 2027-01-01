"""Deterministic issue registry for deduplicating and tracking reported issues."""

from code_flow.config_loader import DEFAULT_ENV, get_env_dict
from code_flow.issue_registry.agents import (
    DEFAULT_MATCH_CRITERIA,
    IssueMatcher,
    IssueSummarizer,
    build_match_prompt,
    build_summary_prompt,
)
from code_flow.issue_registry.config import (
    ENV_API_KEY,
    ENV_BASE_URL,
    ENV_MODEL,
    LlmSettings,
    build_issue_registry_model,
    get_llm_settings,
)
from code_flow.issue_registry.errors import (
    ConfigurationError,
    InvalidMatchError,
    IssueNotFoundError,
    IssueRegistryError,
)
from code_flow.issue_registry.models import (
    IssueInput,
    IssueRecord,
    IssueSummary,
    MatchDecision,
    ProcessOutcome,
    Provenance,
    RepositorySnapshot,
)
from code_flow.issue_registry.processor import IssueProcessor
from code_flow.issue_registry.provenance import extract_provenance
from code_flow.issue_registry.store import ID_PREFIX, IssueRepository

__all__ = [
    "DEFAULT_ENV",
    "DEFAULT_MATCH_CRITERIA",
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENV_MODEL",
    "ID_PREFIX",
    "ConfigurationError",
    "InvalidMatchError",
    "IssueInput",
    "IssueMatcher",
    "IssueNotFoundError",
    "IssueProcessor",
    "IssueRecord",
    "IssueRegistryError",
    "IssueRepository",
    "IssueSummarizer",
    "IssueSummary",
    "LlmSettings",
    "MatchDecision",
    "ProcessOutcome",
    "Provenance",
    "RepositorySnapshot",
    "build_issue_registry_model",
    "build_match_prompt",
    "build_summary_prompt",
    "extract_provenance",
    "get_env_dict",
    "get_llm_settings",
]
