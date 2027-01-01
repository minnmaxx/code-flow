from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from code_flow.issue_registry import IssueInput, Provenance, extract_provenance


def test_extract_provenance_normalizes_fields_and_hashes_content() -> None:
    reported_at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    issue = IssueInput(
        title="  Login fails  ",
        description="  Returns 500  ",
        source="  GitHub  ",
        source_id=" 42 ",
        url=" https://example.test/issues/42 ",
        reported_by=" alice ",
        reported_at=reported_at,
    )

    provenance = extract_provenance(issue)

    assert provenance == Provenance(
        source="github",
        source_id="42",
        url="https://example.test/issues/42",
        reported_by="alice",
        reported_at=reported_at,
        title="Login fails",
        content_hash=hashlib.sha256(b"Login fails\nReturns 500").hexdigest(),
    )


def test_extract_provenance_defaults_blank_fields() -> None:
    issue = IssueInput(
        title="T",
        description="D",
        source="   ",
        source_id="  ",
        url=" ",
        reported_by="",
    )

    provenance = extract_provenance(issue)

    assert provenance.source == "unknown"
    assert provenance.source_id is None
    assert provenance.url is None
    assert provenance.reported_by is None
    assert provenance.reported_at is None
    assert provenance.title == "T"
    assert provenance.content_hash == hashlib.sha256(b"T\nD").hexdigest()


def test_missing_source_defaults_to_unknown() -> None:
    provenance = extract_provenance(IssueInput(title="T", description="D"))
    assert provenance.source == "unknown"


def test_content_hash_is_stable_and_tracks_title_and_description() -> None:
    base = extract_provenance(IssueInput(title="T", description="D"))
    same = extract_provenance(IssueInput(title=" T ", description=" D "))
    other_description = extract_provenance(IssueInput(title="T", description="D2"))
    other_title = extract_provenance(IssueInput(title="T2", description="D"))

    assert base.content_hash == same.content_hash
    assert len({base.content_hash, other_description.content_hash, other_title.content_hash}) == 3


@pytest.mark.parametrize(
    ("title", "description"),
    [("   ", "D"), ("T", "   "), ("", "D"), ("T", "")],
)
def test_issue_input_rejects_blank_title_or_description(
    title: str, description: str
) -> None:
    with pytest.raises(ValidationError):
        IssueInput(title=title, description=description)
