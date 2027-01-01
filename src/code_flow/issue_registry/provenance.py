"""Deterministic provenance extraction from incoming issues."""

from __future__ import annotations

import hashlib

from code_flow.issue_registry.models import IssueInput, Provenance

UNKNOWN_SOURCE = "unknown"


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def content_hash(title: str, description: str) -> str:
    """Return the deterministic SHA-256 fingerprint of an issue's content."""
    payload = f"{title.strip()}\n{description.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def extract_provenance(issue: IssueInput) -> Provenance:
    """Extract normalized provenance metadata from an incoming issue."""
    title = issue.title.strip()
    description = issue.description.strip()
    source = (issue.source or "").strip().lower() or UNKNOWN_SOURCE
    return Provenance(
        source=source,
        source_id=_clean_optional(issue.source_id),
        url=_clean_optional(issue.url),
        reported_by=_clean_optional(issue.reported_by),
        reported_at=issue.reported_at,
        title=title,
        content_hash=content_hash(title, description),
    )
