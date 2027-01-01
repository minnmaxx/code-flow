from __future__ import annotations

from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel

from _support import last_user_payload, output_response
from code_flow.issue_registry import (
    InvalidMatchError,
    IssueInput,
    IssueMatcher,
    IssueProcessor,
    IssueRepository,
    IssueSummarizer,
)

CANONICAL_SUMMARIES = {
    "Login fails with 500": "Login requests fail with HTTP 500 due to a crash in session lookup.",
    "Password reset email missing": "Password reset emails are never delivered to customers.",
    "Customers cannot receive reset email": "Password reset emails are never delivered to customers.",
}


def issue_dict(
    title: str,
    *,
    source: str = "github",
    source_id: str = "1",
    reported_by: str = "alice",
) -> dict:
    return {
        "title": title,
        "description": f"Detailed report: {title}",
        "source": source,
        "source_id": source_id,
        "url": f"https://example.test/issues/{source_id}",
        "reported_by": reported_by,
    }


def make_agents(
    calls: dict[str, int],
    *,
    forced_match_id: str | None = None,
) -> tuple[IssueMatcher, IssueSummarizer]:
    """Build real agent wrappers backed by scripted models.

    The fake matcher mirrors a model applying the matching criteria: it matches
    an incoming issue to an existing issue whose summary is the canonical
    summary for that issue's root cause.
    """

    def matcher_model(
        messages: list[ModelMessage], info: AgentInfo
    ):
        calls["match"] += 1
        payload = last_user_payload(messages)
        if forced_match_id is not None:
            return output_response(
                info, {"matched_issue_id": forced_match_id, "rationale": "forced"}
            )
        title = payload["incoming_issue"]["title"]
        expected_summary = CANONICAL_SUMMARIES.get(title)
        matches = [
            candidate
            for candidate in payload["existing_issues"]
            if candidate["summary"] == expected_summary
        ]
        matched_id = matches[0]["issue_id"] if matches else None
        return output_response(
            info, {"matched_issue_id": matched_id, "rationale": "scripted"}
        )

    def summarizer_model(
        messages: list[ModelMessage], info: AgentInfo
    ):
        calls["summary"] += 1
        payload = last_user_payload(messages)
        title = payload["issue"]["title"]
        return output_response(info, {"summary": CANONICAL_SUMMARIES[title]})

    return (
        IssueMatcher(model=FunctionModel(matcher_model)),
        IssueSummarizer(model=FunctionModel(summarizer_model)),
    )


def make_processor(
    tmp_path: Path, calls: dict[str, int], *, forced_match_id: str | None = None
) -> tuple[IssueProcessor, Path]:
    path = tmp_path / "registry" / "issues.json"
    repository = IssueRepository(path)
    matcher, summarizer = make_agents(calls, forced_match_id=forced_match_id)
    return (
        IssueProcessor(repository, matcher=matcher, summarizer=summarizer),
        path,
    )


def test_empty_repository_creates_then_matches_existing_issue(tmp_path: Path) -> None:
    calls = {"match": 0, "summary": 0}
    processor, path = make_processor(tmp_path, calls)

    outcomes = processor.process_issues(
        [
            issue_dict("Login fails with 500", source_id="1"),
            issue_dict("Password reset email missing", source_id="2"),
            issue_dict(
                "Customers cannot receive reset email",
                source="support",
                source_id="ticket-9",
                reported_by="bob",
            ),
        ]
    )

    assert [outcome.status for outcome in outcomes] == ["created", "created", "matched"]
    assert [outcome.issue_id for outcome in outcomes] == [
        "ISS-0001",
        "ISS-0002",
        "ISS-0002",
    ]
    assert [outcome.provenance_recorded for outcome in outcomes] == [True, True, True]
    assert [outcome.summary for outcome in outcomes] == [
        CANONICAL_SUMMARIES["Login fails with 500"],
        CANONICAL_SUMMARIES["Password reset email missing"],
        CANONICAL_SUMMARIES["Password reset email missing"],
    ]
    # The first issue hit an empty repository, so the matcher only ran for
    # issues 2 and 3; only new issues were summarized.
    assert calls == {"match": 2, "summary": 2}

    assert path.exists()
    reloaded = IssueRepository(path)
    records = reloaded.issues
    assert [record.id for record in records] == ["ISS-0001", "ISS-0002"]
    assert records[0].summary == CANONICAL_SUMMARIES["Login fails with 500"]
    assert len(records[0].provenances) == 1
    assert records[0].provenances[0].source == "github"
    assert len(records[1].provenances) == 2
    assert {p.source for p in records[1].provenances} == {"github", "support"}
    assert records[1].provenances[1] == outcomes[2].provenance
    assert records[1].provenances[1].title == "Customers cannot receive reset email"
    assert records[1].provenances[1].reported_by == "bob"


def test_reprocessing_same_list_is_idempotent(tmp_path: Path) -> None:
    calls = {"match": 0, "summary": 0}
    processor, path = make_processor(tmp_path, calls)
    issues = [
        issue_dict("Login fails with 500", source_id="1"),
        issue_dict("Password reset email missing", source_id="2"),
        issue_dict(
            "Customers cannot receive reset email",
            source="support",
            source_id="ticket-9",
        ),
    ]
    processor.process_issues(issues)
    assert calls == {"match": 2, "summary": 2}

    outcomes = processor.process_issues(issues)

    assert [outcome.status for outcome in outcomes] == ["matched", "matched", "matched"]
    assert [outcome.issue_id for outcome in outcomes] == [
        "ISS-0001",
        "ISS-0002",
        "ISS-0002",
    ]
    assert [outcome.provenance_recorded for outcome in outcomes] == [False, False, False]
    assert calls == {"match": 5, "summary": 2}

    records = IssueRepository(path).issues
    assert [record.id for record in records] == ["ISS-0001", "ISS-0002"]
    assert [len(record.provenances) for record in records] == [1, 2]


def test_duplicate_issue_within_one_batch_matches_newly_created_issue(
    tmp_path: Path,
) -> None:
    calls = {"match": 0, "summary": 0}
    processor, path = make_processor(tmp_path, calls)

    outcomes = processor.process_issues(
        [
            issue_dict(
                "Password reset email missing", source="github", source_id="1"
            ),
            issue_dict(
                "Customers cannot receive reset email",
                source="support",
                source_id="ticket-9",
            ),
        ]
    )

    assert [outcome.status for outcome in outcomes] == ["created", "matched"]
    assert [outcome.issue_id for outcome in outcomes] == ["ISS-0001", "ISS-0001"]
    assert [outcome.provenance_recorded for outcome in outcomes] == [True, True]
    assert calls == {"match": 1, "summary": 1}

    records = IssueRepository(path).issues
    assert len(records) == 1
    assert [p.source for p in records[0].provenances] == ["github", "support"]


def test_unknown_match_id_raises_and_leaves_repository_unchanged(
    tmp_path: Path,
) -> None:
    calls = {"match": 0, "summary": 0}
    processor, path = make_processor(
        tmp_path, calls, forced_match_id="ISS-9999"
    )
    processor.process_issue(IssueInput(**issue_dict("Login fails with 500")))
    calls["match"] = 0
    calls["summary"] = 0
    before = path.read_text(encoding="utf-8")

    with pytest.raises(InvalidMatchError, match="ISS-9999"):
        processor.process_issue(
            IssueInput(**issue_dict("Password reset email missing", source_id="2"))
        )

    assert path.read_text(encoding="utf-8") == before
    assert [record.id for record in IssueRepository(path).issues] == ["ISS-0001"]
    assert calls == {"match": 1, "summary": 0}


def test_processor_requires_matcher_and_summarizer(tmp_path: Path) -> None:
    repository = IssueRepository(tmp_path / "issues.json")
    calls = {"match": 0, "summary": 0}
    matcher, summarizer = make_agents(calls)

    with pytest.raises(ValueError, match="matcher is required"):
        IssueProcessor(repository, summarizer=summarizer)

    with pytest.raises(ValueError, match="summarizer is required"):
        IssueProcessor(repository, matcher=matcher)


def test_empty_batch_returns_no_outcomes_and_does_not_touch_repository(
    tmp_path: Path,
) -> None:
    calls = {"match": 0, "summary": 0}
    processor, path = make_processor(tmp_path, calls)

    assert processor.process_issues([]) == []

    assert not path.exists()
    assert calls == {"match": 0, "summary": 0}
