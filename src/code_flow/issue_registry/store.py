"""JSON-backed deterministic issue repository."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from code_flow.issue_registry.errors import IssueNotFoundError
from code_flow.issue_registry.models import IssueRecord, Provenance, RepositorySnapshot

ID_PREFIX = "ISS"
ID_WIDTH = 4
_ID_PATTERN = re.compile(rf"^{ID_PREFIX}-(\d+)$")


class IssueRepository:
    """Persistent list of distinctive issues, keyed by deterministic id.

    A missing or empty file represents an empty repository. Every mutation is
    persisted atomically before the method returns.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._issues: dict[str, IssueRecord] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        raw = self.path.read_text(encoding="utf-8")
        if not raw.strip():
            return
        snapshot = RepositorySnapshot.model_validate_json(raw)
        issues: dict[str, IssueRecord] = {}
        for record in snapshot.issues:
            if record.id in issues:
                raise ValueError(f"duplicate issue id {record.id!r} in {self.path}")
            issues[record.id] = record
        self._issues = issues

    def _save(self) -> None:
        snapshot = RepositorySnapshot(issues=list(self._issues.values()))
        payload = snapshot.model_dump_json(indent=2) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    @property
    def issues(self) -> list[IssueRecord]:
        """Return copies of all records in creation order."""
        return [record.model_copy(deep=True) for record in self._issues.values()]

    def get(self, issue_id: str) -> IssueRecord | None:
        """Return a copy of one record, or None when absent."""
        record = self._issues.get(issue_id)
        return record.model_copy(deep=True) if record is not None else None

    def _next_id(self) -> str:
        max_sequence = 0
        for issue_id in self._issues:
            match = _ID_PATTERN.match(issue_id)
            if match is not None:
                max_sequence = max(max_sequence, int(match.group(1)))
        return f"{ID_PREFIX}-{max_sequence + 1:0{ID_WIDTH}d}"

    def create_issue(self, summary: str, provenance: Provenance) -> IssueRecord:
        """Create and persist a new issue with a freshly generated id."""
        record = IssueRecord(
            id=self._next_id(),
            summary=summary,
            provenances=[provenance],
        )
        self._issues[record.id] = record
        self._save()
        return record.model_copy(deep=True)

    def record_provenance(self, issue_id: str, provenance: Provenance) -> bool:
        """Attach provenance to an existing issue unless already present.

        Returns True when a new provenance entry was added.
        """
        record = self._issues.get(issue_id)
        if record is None:
            raise IssueNotFoundError(issue_id)
        if provenance in record.provenances:
            return False
        record.provenances.append(provenance)
        self._save()
        return True
