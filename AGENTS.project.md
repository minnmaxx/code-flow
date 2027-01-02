# code-flow Project Instructions

Read `AGENTS.md` first. Contracts, project rules, verification, playbooks.
The sanctioned path is the only path; a bypass is a bug even when it works.

## Architecture contracts

### Environment and LLM Configuration
Owns: environment profile loading from `env/` without reading or mutating the process environment, plus LLM endpoint validation and chat model construction.
Path: `get_env_dict` (`src/code_flow/config_loader.py`); `get_llm_settings` and `build_issue_registry_model` (`src/code_flow/issue_registry/config.py`).
Never: os.environ, os.getenv, load_dotenv, dotenv_values outside `src/code_flow/config_loader.py`, or OpenAIChatModel and OpenAIProvider outside `src/code_flow/issue_registry/config.py`.
Gate: `test/instruction_gate_test.py` (grep gates for process env reads, dotenv loaders, and model provider construction).

### Issue Registry LLM Agents
Owns: PydanticAI agent construction, deterministic JSON prompt formatting, and synchronous model calls for duplicate matching and issue summarization.
Path: `IssueMatcher`, `IssueSummarizer`, `build_match_prompt`, and `build_summary_prompt` (`src/code_flow/issue_registry/agents.py`).
Never: constructing PydanticAI Agent or calling run_sync/run outside `src/code_flow/issue_registry/agents.py`, or including provenance metadata (source, URL, reporter, timestamps) in prompts.
Gate: `test/instruction_gate_test.py` (no Agent construction or run_sync calls outside the agents module); review for prompt provenance exclusion.

### Issue Repository Persistence
Owns: JSON snapshot loading, sequential ISS-NNNN ID generation, defensive copy-on-read, provenance deduplication, and atomic file writes for the issue registry.
Path: `IssueRepository` (`src/code_flow/issue_registry/store.py`).
Never: reading or writing registry JSON snapshots directly (write_text, json.dump, model_validate_json) in src/ outside `src/code_flow/issue_registry/store.py`, or mutating returned IssueRecord instances in place across callers.
Gate: `test/instruction_gate_test.py` (no direct snapshot serialization or file writes outside the store module); review for copy isolation.

### Provenance Extraction
Owns: normalizing incoming issue fields and computing deterministic SHA-256 content hashes over title and description.
Path: `extract_provenance` and `content_hash` (`src/code_flow/issue_registry/provenance.py`).
Never: instantiating Provenance or calling hashlib in src/ outside `src/code_flow/issue_registry/provenance.py`.
Gate: `test/instruction_gate_test.py` (no Provenance construction or hashlib calls outside the provenance module).

## Project rules

- Run commands from the repository root (`.`). Always use `.venv` (`.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/mypy`, `.venv/bin/ruff`) for Python execution, testing, linting, and type checking; host Python lacks project dependencies and the pinned runtime. Gate: `test/instruction_gate_test.py` (`test_project_commands_use_venv`).
- All variables and functions must be typed; unannotated bindings hide interface and state assumptions. Gate: `.venv/bin/mypy --disallow-untyped-defs` on `src` and gate scripts; `scripts/ratchet.sh` (`untyped_functions`, `untyped_variables`).
- Do not use union of types for an input unless explicitly approved; polymorphic inputs complicate call-site contracts. Gate: `scripts/ratchet.sh` (`union_input_params`; raising `.ratchet-baseline` requires `CODEOWNERS` review and a commit-message reason per C7).
- Run `git config core.hooksPath .githooks` once per clone so the pre-commit gates exist.
- Prose people read (docs, commit bodies, PR and issue bodies, review
  comments) follows P10; when the slop-mop skill is installed, write it
  with that skill and run its detect mode for prose reviews, on the
  harness's top coding model.
- A `feat` PR links its spec or says in its `## Spec` section why it
  needs none. Gate: the `pr-acceptance` CI job.
- GitHub comments by an agent end with `Posted by <agent>, assisting
  @minnmaxx.`.

## Verification

```
make gates                                    # unit tests, instruction gate, strict mypy on src/gates, ratchet
make gates-fast                               # instruction gate, ratchet, strict mypy on src/gates
.venv/bin/pytest
.venv/bin/mypy --disallow-untyped-defs --disallow-incomplete-defs src test/instruction_gate_test.py scripts/type-gate-check.py
.venv/bin/ruff check src test scripts/type-gate-check.py
sh scripts/ratchet.sh                         # holds ruff, mypy, length, mock, assertion, typing, and union-input counts
```

Per commit and before handing off, `sh scripts/stop-gate.sh` (the gates
covering the change); the full set once, before push or PR.
Ratchet baselines lower with `sh scripts/ratchet.sh --update`, which refuses to
write a rise; raising one is a hand edit to `.ratchet-baseline` with a reason
in the commit message (C7). CI also runs proven red (P2) and
`pr-acceptance` (PR body needs `## Acceptance` content, and `## Spec` on a
`feat`). State completed checks in handoff.

## Playbooks

Read each listed playbook before work in that area.

| Work | Read first |
|---|---|
| Multi-agent or long-running work | `agents/generic/agent-workflows.md` |
| Naming, briefs, docs, proposing work | `agents/project/glossary.md`, `agents/project/out-of-scope.md` |
| Tests and boundary seams | `agents/project/testing.md` |
| Developer or user documentation | `agents/project/documentation.md` |
| Issue registry and configuration quirks | `agents/project/domain-context.md` |

Portable playbooks live in `agents/generic/`; project ones in
`agents/project/`.
