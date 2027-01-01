from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from code_flow.issue_registry import (
    IssueNotFoundError,
    IssueRecord,
    IssueRepository,
    Provenance,
    RepositorySnapshot,
)


def make_provenance(**overrides: object) -> Provenance:
    values: dict[str, object] = {
        "source": "github",
        "source_id": "1",
        "url": "https://example.test/issues/1",
        "reported_by": "alice",
        "reported_at": datetime(2026, 1, 2, tzinfo=timezone.utc),
        "title": "Title",
        "content_hash": "a" * 64,
    }
    values.update(overrides)
    return Provenance.model_validate(values)


def test_new_repository_is_empty_and_does_not_create_file(tmp_path: Path) -> None:
    path = tmp_path / "registry" / "issues.json"

    repository = IssueRepository(path)

    assert repository.issues == []
    assert repository.get("ISS-0001") is None
    assert not path.exists()


def test_create_issue_generates_sequential_ids_and_persists(tmp_path: Path) -> None:
    path = tmp_path / "registry" / "issues.json"
    repository = IssueRepository(path)
    first_provenance = make_provenance(source_id="1")
    second_provenance = make_provenance(source_id="2")

    first = repository.create_issue("First summary", first_provenance)
    second = repository.create_issue("Second summary", second_provenance)

    assert [first.id, second.id] == ["ISS-0001", "ISS-0002"]
    assert first.provenances == [first_provenance]
    assert second.provenances == [second_provenance]

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert [issue["id"] for issue in raw["issues"]] == ["ISS-0001", "ISS-0002"]

    reloaded = IssueRepository(path)
    assert [record.id for record in reloaded.issues] == ["ISS-0001", "ISS-0002"]
    assert reloaded.get("ISS-0001") == first
    assert reloaded.get("ISS-0002") == second


def test_returned_records_are_copies(tmp_path: Path) -> None:
    repository = IssueRepository(tmp_path / "issues.json")
    created = repository.create_issue("Summary", make_provenance())

    mutated = repository.get(created.id)
    assert mutated is not None
    mutated.summary = "changed"
    mutated.provenances.clear()

    stored = repository.get(created.id)
    assert stored is not None
    assert stored.summary == "Summary"
    assert len(stored.provenances) == 1


def test_record_provenance_appends_unique_and_dedupes(tmp_path: Path) -> None:
    path = tmp_path / "issues.json"
    repository = IssueRepository(path)
    first = make_provenance(source_id="1")
    second = make_provenance(source="support", source_id="ticket-2")
    record = repository.create_issue("Summary", first)

    assert repository.record_provenance(record.id, first) is False
    assert repository.record_provenance(record.id, second) is True
    assert repository.record_provenance(record.id, second) is False

    reloaded = IssueRepository(path)
    stored = reloaded.get(record.id)
    assert stored is not None
    assert stored.provenances == [first, second]


def test_record_provenance_for_unknown_issue_raises(tmp_path: Path) -> None:
    path = tmp_path / "issues.json"
    repository = IssueRepository(path)
    repository.create_issue("Summary", make_provenance())
    before = path.read_text(encoding="utf-8")

    with pytest.raises(IssueNotFoundError, match="ISS-9999"):
        repository.record_provenance("ISS-9999", make_provenance(source_id="2"))

    assert path.read_text(encoding="utf-8") == before
    assert len(repository.issues) == 1


def test_id_sequence_continues_after_reload_based_on_max_existing_id(
    tmp_path: Path,
) -> None:
    path = tmp_path / "issues.json"
    snapshot = RepositorySnapshot(
        issues=[
            IssueRecord(
                id="ISS-0007",
                summary="Existing issue",
                provenances=[make_provenance()],
            )
        ]
    )
    path.write_text(snapshot.model_dump_json(), encoding="utf-8")

    repository = IssueRepository(path)
    created = repository.create_issue("New issue", make_provenance(source_id="2"))

    assert created.id == "ISS-0008"


def test_load_rejects_duplicate_issue_ids(tmp_path: Path) -> None:
    path = tmp_path / "issues.json"
    record = IssueRecord(
        id="ISS-0001", summary="Issue", provenances=[make_provenance()]
    )
    snapshot = RepositorySnapshot(issues=[record, record])
    path.write_text(snapshot.model_dump_json(), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate issue id"):
        IssueRepository(path)
