from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from _support import last_user_payload, output_response
from code_flow import config_loader
from code_flow.issue_registry import (
    DEFAULT_ENV,
    DEFAULT_MATCH_CRITERIA,
    IssueInput,
    IssueMatcher,
    IssueRecord,
    IssueSummarizer,
    IssueSummary,
    MatchDecision,
    build_issue_registry_model,
)
from code_flow.issue_registry.agents import SUMMARY_INSTRUCTIONS


def make_issue() -> IssueInput:
    return IssueInput(
        title="Reset email missing",
        description="Customers never receive password reset emails after requesting them.",
        source="github",
        source_id="12",
        url="https://example.test/issues/12",
        reported_by="alice",
    )


def make_record() -> IssueRecord:
    return IssueRecord(
        id="ISS-0002",
        summary="Password reset emails are never delivered to customers.",
        provenances=[],
    )


def test_agents_construct_with_env_configured_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_dir = tmp_path / "env"
    env_dir.mkdir()
    (env_dir / f"{DEFAULT_ENV}.env").write_text(
        "ISSUE_REGISTRY_LLM_BASE_URL=http://localhost:9000/v1\n"
        "ISSUE_REGISTRY_LLM_MODEL=test-model\n",
        encoding="utf-8",
    )
    (env_dir / f"{DEFAULT_ENV}.secret.env").write_text(
        "ISSUE_REGISTRY_LLM_API_KEY=test-key\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config_loader, "ENV_DIR", env_dir)

    model = build_issue_registry_model()
    assert IssueMatcher(model=model).agent is not None
    assert IssueSummarizer(model=model).agent is not None


@pytest.mark.parametrize("agent_cls", [IssueMatcher, IssueSummarizer])
def test_agents_require_model(agent_cls) -> None:
    with pytest.raises(ValueError, match="model is required"):
        agent_cls()
    with pytest.raises(ValueError, match="model is required"):
        agent_cls(model=None)


def test_matcher_skips_model_when_registry_is_empty() -> None:
    def fail(messages: list[ModelMessage], info: AgentInfo):
        raise AssertionError("model must not be called for an empty registry")

    matcher = IssueMatcher(model=FunctionModel(fail))

    decision = matcher.find_match(make_issue(), [])

    assert decision.matched_issue_id is None


def test_matcher_prompt_contains_criteria_issue_and_candidates() -> None:
    captured: dict = {}

    def fake_model(messages: list[ModelMessage], info: AgentInfo):
        captured["instructions"] = info.instructions
        captured["payload"] = last_user_payload(messages)
        return output_response(
            info, {"matched_issue_id": "ISS-0002", "rationale": "same root cause"}
        )

    matcher = IssueMatcher(model=FunctionModel(fake_model))
    issue = make_issue()

    decision = matcher.find_match(issue, [make_record()])

    assert decision == MatchDecision(
        matched_issue_id="ISS-0002", rationale="same root cause"
    )
    assert DEFAULT_MATCH_CRITERIA in (captured["instructions"] or "")
    assert captured["payload"] == {
        "incoming_issue": {
            "title": "Reset email missing",
            "description": (
                "Customers never receive password reset emails after requesting them."
            ),
        },
        "existing_issues": [
            {
                "issue_id": "ISS-0002",
                "summary": "Password reset emails are never delivered to customers.",
            }
        ],
    }


def test_matcher_supports_custom_criteria() -> None:
    captured: dict = {}

    def fake_model(messages: list[ModelMessage], info: AgentInfo):
        captured["instructions"] = info.instructions
        return output_response(info, {"matched_issue_id": None, "rationale": None})

    criteria = "Only match when the titles are identical."
    matcher = IssueMatcher(model=FunctionModel(fake_model), criteria=criteria)

    decision = matcher.find_match(make_issue(), [make_record()])

    assert decision.matched_issue_id is None
    assert criteria in (captured["instructions"] or "")
    assert DEFAULT_MATCH_CRITERIA not in (captured["instructions"] or "")


def test_match_decision_normalizes_whitespace_and_blank_ids() -> None:
    padded = IssueMatcher(
        model=TestModel(
            custom_output_args={"matched_issue_id": "  ISS-0009  ", "rationale": "x"}
        )
    )
    blank = IssueMatcher(
        model=TestModel(
            custom_output_args={"matched_issue_id": "   ", "rationale": None}
        )
    )

    assert padded.find_match(make_issue(), [make_record()]).matched_issue_id == "ISS-0009"
    assert blank.find_match(make_issue(), [make_record()]).matched_issue_id is None


def test_summarizer_sends_issue_and_returns_structured_summary() -> None:
    captured: dict = {}

    def fake_model(messages: list[ModelMessage], info: AgentInfo):
        captured["instructions"] = info.instructions
        captured["payload"] = last_user_payload(messages)
        captured["schema"] = info.output_tools[0].parameters_json_schema
        return output_response(
            info,
            {"summary": "Password reset emails are never delivered to customers."},
        )

    summarizer = IssueSummarizer(model=FunctionModel(fake_model))
    issue = make_issue()

    summary = summarizer.summarize(issue)

    assert summary == IssueSummary(
        summary="Password reset emails are never delivered to customers."
    )
    assert captured["instructions"] == SUMMARY_INSTRUCTIONS
    assert captured["payload"] == {
        "issue": {
            "title": "Reset email missing",
            "description": (
                "Customers never receive password reset emails after requesting them."
            ),
        }
    }
    assert "summary" in captured["schema"]["properties"]


def test_summary_rejects_empty_text() -> None:
    with pytest.raises(ValidationError):
        IssueSummary(summary="   ")
