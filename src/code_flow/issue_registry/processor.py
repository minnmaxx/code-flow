"""Deterministic orchestration of matching, summarizing and saving issues."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from code_flow.issue_registry.agents import IssueMatcher, IssueSummarizer
from code_flow.issue_registry.errors import InvalidMatchError
from code_flow.issue_registry.models import IssueInput, ProcessOutcome
from code_flow.issue_registry.provenance import extract_provenance
from code_flow.issue_registry.store import IssueRepository


class IssueProcessor:
    """Processes incoming issues against an issue repository.

    Only duplicate matching and summarization use PydanticAI agents; provenance
    extraction, ids, deduplication, persistence and state transitions are
    deterministic.
    """

    def __init__(
        self,
        repository: IssueRepository,
        *,
        matcher: IssueMatcher | None = None,
        summarizer: IssueSummarizer | None = None,
    ) -> None:
        if matcher is None:
            raise ValueError("matcher is required")
        if summarizer is None:
            raise ValueError("summarizer is required")
        self.repository = repository
        self.matcher = matcher
        self.summarizer = summarizer

    def process_issues(
        self, issues: Iterable[IssueInput | Mapping[str, Any]]
    ) -> list[ProcessOutcome]:
        """Process a list of issues in order, returning one outcome per issue."""
        outcomes: list[ProcessOutcome] = []
        for raw in issues:
            issue = raw if isinstance(raw, IssueInput) else IssueInput.model_validate(raw)
            outcomes.append(self.process_issue(issue))
        return outcomes

    def process_issue(self, issue: IssueInput) -> ProcessOutcome:
        """Match one issue against the repository or register it as new."""
        provenance = extract_provenance(issue)
        existing = self.repository.issues

        matched_issue_id: str | None = None
        if existing:
            decision = self.matcher.find_match(issue, existing)
            matched_issue_id = decision.matched_issue_id

        if matched_issue_id is not None:
            known_ids = {record.id for record in existing}
            if matched_issue_id not in known_ids:
                raise InvalidMatchError(
                    f"matcher returned unknown issue id {matched_issue_id!r}"
                )
            added = self.repository.record_provenance(matched_issue_id, provenance)
            record = self.repository.get(matched_issue_id)
            assert record is not None
            return ProcessOutcome(
                status="matched",
                issue_id=matched_issue_id,
                summary=record.summary,
                provenance=provenance,
                provenance_recorded=added,
            )

        summary = self.summarizer.summarize(issue).summary
        record = self.repository.create_issue(summary, provenance)
        return ProcessOutcome(
            status="created",
            issue_id=record.id,
            summary=record.summary,
            provenance=provenance,
            provenance_recorded=True,
        )
