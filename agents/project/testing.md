# Testing playbook

Read before writing or changing tests.

## Test design

- Test outcomes a caller observes: returned data, persisted JSON snapshots,
  deduplicated provenances, validation failures, and error cases. Never
  assert existence alone (C6).
- Name the seams under test in the issue or brief before writing a test:
  the highest interface that reaches the behavior, ideally one. Mock only
  the system boundary (`FunctionModel` or `TestModel` passed into
  `IssueMatcher` and `IssueSummarizer`, and `tmp_path` for files); a mock
  of the repo's own modules is counted by the quality ratchet and may not
  multiply.
- Prove red before green: run the new test against the pre-change code
  and show it fail (`sh scripts/proven-red.sh <base> <head>`; CI runs it on
  every PR). A bug fix starts with that red command, shown, before any
  code is read for a theory.
- A new gate assertion (anything under `scripts/` or
  `test/instruction_gate_test.py`) is proven red against a scratch
  violation, then the scratch is removed in the same commit.
- Parsers, normalizers, and anything with a round trip or an invariant
  get table-driven or property-based edge-case coverage.
- No fixed sleeps.

## Commands

```bash
.venv/bin/pytest
```

## Traps that have burned agents

- Pass explicit `FunctionModel`/`TestModel` instances to `IssueMatcher` and
  `IssueSummarizer`, and pass both agents explicitly to `IssueProcessor`;
  none of them construct default models (`03be7e8`).
