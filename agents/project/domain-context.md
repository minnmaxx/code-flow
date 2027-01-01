# code-flow domain context

Verified project facts for writing code: API quirks, platform behavior,
and approaches that already failed. Read before working on the subsystem
it covers. New entries arrive through the self-improvement protocol
(AGENTS.md M5) when a session learns a durable fact the hard way. Entries
carry no personal data, hostnames, or addresses. Each entry cites the
commit hash behind it; the instruction gate checks the hash exists.

## Configuration and environments

- Environment profiles live under `env/{env}.env` (committed) and
  `env/{env}.secret.env` (gitignored, copied from `env/.secret.env.template`)
  and are loaded via `dotenv_values` in `code_flow.config_loader.get_env_dict`.
  An earlier `load_env_file` helper mutated `os.environ` (`e918fe2`) and was
  replaced so terminal environment variables never override profile files (`a9daa41`).
- Required inputs fail fast rather than falling back to defaults: `IssueMatcher`
  and `IssueSummarizer` require an explicit `model`, `IssueProcessor` requires
  explicit `matcher` and `summarizer` arguments, and `IssueInput.source` must be
  non-empty rather than defaulting to `"unknown"` (`03be7e8`).

## Platform quirks

- `uv.lock` was committed at initialization (`eb63161`), then deleted (`af8e3f9`)
  and added to `.gitignore` (`c8ae581`). Dependency constraints live in
  `pyproject.toml`.
- PR titles and bodies are untrusted input: prompt-driven review workflows that
  interpolate PR text and authorize auto-merge expose a prompt-injection path
  (`cd436e8`).

## Libraries and state

- Only duplicate matching (`IssueMatcher`) and new-issue summarization
  (`IssueSummarizer`) invoke `pydantic_ai` models. Provenance normalization,
  content hashing, sequential `ISS-NNNN` allocation, unknown match-ID rejection
  (`InvalidMatchError`), and temp-file + `os.fsync` + `os.replace` persistence
  in `IssueRepository` stay deterministic (`bd381a4`).
