"""Pydantic models for issues, provenance, repository state and agent outputs."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class IssueInput(BaseModel):
    """An issue report submitted for registration."""

    title: NonEmptyStr
    description: NonEmptyStr
    source: str | None = None
    source_id: str | None = None
    url: str | None = None
    reported_by: str | None = None
    reported_at: datetime | None = None


class Provenance(BaseModel):
    """Where an issue observation came from, captured deterministically."""

    source: str
    source_id: str | None = None
    url: str | None = None
    reported_by: str | None = None
    reported_at: datetime | None = None
    title: str
    content_hash: str


class IssueRecord(BaseModel):
    """A distinctive issue stored in the registry."""

    id: str
    summary: NonEmptyStr
    provenances: list[Provenance] = Field(default_factory=list)


class RepositorySnapshot(BaseModel):
    """On-disk representation of the issue repository."""

    version: Literal[1] = 1
    issues: list[IssueRecord] = Field(default_factory=list)


class MatchDecision(BaseModel):
    """Matcher agent output: the id of a matching existing issue, if any."""

    matched_issue_id: str | None = None
    rationale: str | None = None

    @field_validator("matched_issue_id")
    @classmethod
    def _normalize_issue_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class IssueSummary(BaseModel):
    """Summarizer agent output: a concise summary of a new issue."""

    summary: NonEmptyStr


class ProcessOutcome(BaseModel):
    """Deterministic result of processing one incoming issue."""

    status: Literal["created", "matched"]
    issue_id: str
    summary: str
    provenance: Provenance
    provenance_recorded: bool
