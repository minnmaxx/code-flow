"""PydanticAI agents: duplicate matching and issue summarization."""

from __future__ import annotations

import json
from collections.abc import Sequence

from pydantic_ai import Agent
from pydantic_ai.models import KnownModelName, Model

from code_flow.issue_registry.config import build_issue_registry_model
from code_flow.issue_registry.models import (
    IssueInput,
    IssueRecord,
    IssueSummary,
    MatchDecision,
)

ModelSpec = Model | KnownModelName | str | None

DEFAULT_MATCH_CRITERIA = """\
- Two issues match only when they describe the same underlying problem with the \
same root cause, even if the wording, examples, symptoms, or affected paths differ.
- An issue that only shares a topic, component, or symptom with an existing issue \
but has a different root cause or needs a different fix is NOT a match.
- An incoming issue that adds more detail or another reproduction of an existing \
issue's defect IS a match.
- If several existing issues match, choose the single best match.
- If no existing issue clearly matches, return matched_issue_id as null. Prefer a \
missed match over incorrectly merging distinct issues."""

SUMMARY_INSTRUCTIONS = """\
You summarize a single issue report for an issue registry. Write a concise, \
self-contained summary in 2-4 sentences that captures:
- the problem or defect,
- the affected behavior or component,
- the key symptoms and impact.
Use only facts stated in the issue; do not invent details, root causes, or fixes. \
Do not include provenance metadata such as source, URL, reporter, or dates. The \
summary must stand alone without the original report and be usable for comparing \
against other issues later."""


def _matcher_instructions(criteria: str) -> str:
    return (
        "You decide whether an incoming issue duplicates an existing issue in an "
        "issue registry. Compare the incoming issue against the candidate existing "
        "issues supplied by the user.\n\n"
        "Matching criteria:\n"
        f"{criteria}\n\n"
        "Return matched_issue_id as the exact issue_id of the matching existing "
        "issue, or null when none matches. Give a brief rationale in rationale."
    )


def build_match_prompt(issue: IssueInput, existing: Sequence[IssueRecord]) -> str:
    """Build the deterministic JSON prompt sent to the matcher agent."""
    payload = {
        "incoming_issue": {
            "title": issue.title,
            "description": issue.description,
        },
        "existing_issues": [
            {"issue_id": record.id, "summary": record.summary} for record in existing
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def build_summary_prompt(issue: IssueInput) -> str:
    """Build the deterministic JSON prompt sent to the summarizer agent."""
    payload = {
        "issue": {
            "title": issue.title,
            "description": issue.description,
        }
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


class IssueMatcher:
    """Agent that decides whether an incoming issue matches an existing one."""

    def __init__(
        self,
        model: ModelSpec = None,
        *,
        criteria: str = DEFAULT_MATCH_CRITERIA,
        name: str = "issue_matcher",
    ) -> None:
        self.criteria = criteria
        agent_model = build_issue_registry_model() if model is None else model
        self._agent: Agent[object, MatchDecision] = Agent(
            agent_model,
            output_type=MatchDecision,
            instructions=_matcher_instructions(criteria),
            name=name,
        )

    @property
    def agent(self) -> Agent[object, MatchDecision]:
        return self._agent

    def find_match(
        self, issue: IssueInput, existing: Sequence[IssueRecord]
    ) -> MatchDecision:
        """Return a match decision; skips the model when the registry is empty."""
        if not existing:
            return MatchDecision(
                matched_issue_id=None, rationale="registry is empty"
            )
        result = self._agent.run_sync(build_match_prompt(issue, existing))
        return result.output


class IssueSummarizer:
    """Agent that writes a concise summary for a new issue."""

    def __init__(
        self, model: ModelSpec = None, *, name: str = "issue_summarizer"
    ) -> None:
        agent_model = build_issue_registry_model() if model is None else model
        self._agent: Agent[object, IssueSummary] = Agent(
            agent_model,
            output_type=IssueSummary,
            instructions=SUMMARY_INSTRUCTIONS,
            name=name,
        )

    @property
    def agent(self) -> Agent[object, IssueSummary]:
        return self._agent

    def summarize(self, issue: IssueInput) -> IssueSummary:
        result = self._agent.run_sync(build_summary_prompt(issue))
        return result.output
