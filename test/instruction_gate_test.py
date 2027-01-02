"""Instruction gate. Adapted from gap-trap (pytest).

Verifies that every symbol and path cited by a contract in AGENTS.project.md
exists where claimed, AGENTS.md stays portable, always-loaded instruction
files stay within the word budget, cited commit hashes exist in git history,
knowledge files hold no private data, docs cite valid rule IDs, project
commands always invoke .venv, and grep gates enforce contract Never clauses
across non-test source files.
"""

from __future__ import annotations

import io
import re
import subprocess
import tokenize
from collections.abc import Callable
from pathlib import Path

import pytest

# ---- config ---------------------------------------------------------------
REPO: Path = Path(__file__).resolve().parents[1]
SRC_DIR: str = "src"
SOURCE_EXT: tuple[str, ...] = (".py",)
TEST_DIRS: set[str] = {"tests", "test", "__tests__"}
FORBIDDEN_IN_CORE: list[str] = [
    "code-flow",
    "code_flow",
    "issue_registry",
    "config_loader",
    "pydantic_ai",
    "pydantic-ai",
    SRC_DIR,
    "agents/project",
]
WORD_BUDGET: int = 3000
MIN_CONTRACTS: int = 4
ALWAYS_LOADED: list[str] = ["AGENTS.md", "AGENTS.project.md", "CLAUDE.md"]
KNOWLEDGE_FILES: list[str] = [
    "agents/project/domain-context.md",
    "agents/project/glossary.md",
    "agents/project/out-of-scope.md",
    "agents/generic/agent-workflows.md",
]
DOCS_PATHS: list[str] = ["README.md", "docs"]
VENV_COMMAND_FILES: list[str] = [
    "Makefile",
    ".githooks/pre-commit",
    "scripts/gap-trap.conf",
    ".ratchet-counters",
    ".mutation-targets",
]
VENV_DOC_FILES: list[str] = [
    "AGENTS.project.md",
    "agents/project/testing.md",
]
NON_VENV_CMD_RE: re.Pattern[str] = re.compile(
    r"(?<![\w./-])(?<!-m )(?:uv\s+run|python3?(?:\.\d+)?|pytest|mypy|ruff)(?!\\?\.(?:ini|toml))\b"
)
GREP_GATES: list[tuple[str, re.Pattern[str], Callable[[str], bool]]] = [
    (
        "Config: no process env reads or load_dotenv in src",
        re.compile(r"\bos\.(environ|getenv)\b|\bload_dotenv\b"),
        lambda rel: False,
    ),
    (
        "Config: no dotenv_values outside config_loader.py",
        re.compile(r"\bdotenv_values\b"),
        lambda rel: rel == "code_flow/config_loader.py",
    ),
    (
        "Config: no OpenAIChatModel or OpenAIProvider outside issue_registry/config.py",
        re.compile(r"\b(OpenAIChatModel|OpenAIProvider)\b"),
        lambda rel: rel == "code_flow/issue_registry/config.py",
    ),
    (
        "Agents: no PydanticAI Agent or run_sync/run outside issue_registry/agents.py",
        re.compile(r"\bAgent\(|\.(run_sync|run)\("),
        lambda rel: rel == "code_flow/issue_registry/agents.py",
    ),
    (
        "Persistence: no direct snapshot JSON I/O outside issue_registry/store.py",
        re.compile(r"\.write_text\(|\bjson\.dump\(|\bmodel_validate_json\("),
        lambda rel: rel == "code_flow/issue_registry/store.py",
    ),
    (
        "Provenance: no Provenance construction or hashlib outside issue_registry/provenance.py",
        re.compile(r"(?<!class )\bProvenance\(|\bhashlib\."),
        lambda rel: rel == "code_flow/issue_registry/provenance.py",
    ),
]
# ---- end config -----------------------------------------------------------

SRC: Path = REPO / SRC_DIR
FIELD_RE: re.Pattern[str] = re.compile(r"^(Owns|Path|Never|Gate):")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def source_files() -> list[Path]:
    return [
        p
        for p in SRC.rglob("*")
        if p.is_file() and p.suffix in SOURCE_EXT and "__pycache__" not in p.parts
    ]


def is_test_path(p: Path) -> bool:
    rel: Path = p.relative_to(SRC)
    return (
        any(part in TEST_DIRS for part in rel.parts)
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
    )


def parse_contracts(md: str) -> list[tuple[str, str]]:
    section: str = (
        md.split("## Architecture contracts", 1)[1].split("\n## ", 1)[0]
        if "## Architecture contracts" in md
        else ""
    )
    out: list[tuple[str, str]] = []
    for block in section.split("\n### ")[1:]:
        name: str
        _: str
        body: str
        name, _, body = block.partition("\n")
        out.append((name.strip(), body))
    return out


def fold_fields(body: str) -> list[str]:
    """Fold wrapped markdown lines back into the contract field they continue."""
    out: list[str] = []
    open_field: bool = False
    for raw in body.splitlines():
        line: str = raw.strip()
        if not line:
            open_field = False
        elif FIELD_RE.match(line):
            out.append(line)
            open_field = True
        elif open_field:
            out[-1] += " " + line
    return out


def backtick_tokens(line: str) -> list[str]:
    return [t.removesuffix("()") for t in re.findall(r"`([^`]+)`", line)]


def text_under(rel: str) -> str:
    """Return source text under a repo-relative file or directory."""
    p: Path = REPO / rel
    if not p.exists():
        return ""
    if p.is_dir():
        return "\n".join(
            read(f) for f in p.rglob("*") if f.suffix in SOURCE_EXT and f.is_file()
        )
    return read(p)


def test_contracts_have_all_four_lines() -> None:
    contracts: list[tuple[str, str]] = parse_contracts(
        read(REPO / "AGENTS.project.md")
    )
    assert len(contracts) >= MIN_CONTRACTS
    for name, body in contracts:
        fields: list[str] = fold_fields(body)
        for field in ("Owns:", "Path:", "Never:", "Gate:"):
            assert any(line.startswith(field) for line in fields), (
                f"{name} missing {field}"
            )


def test_every_symbol_and_path_in_contracts_exists() -> None:
    contracts: list[tuple[str, str]] = parse_contracts(
        read(REPO / "AGENTS.project.md")
    )
    non_test_source: str = "\n".join(
        read(p) for p in source_files() if not is_test_path(p)
    )
    checked_overall: int = 0
    for name, body in contracts:
        lines: list[str] = [
            line
            for line in fold_fields(body)
            if line.startswith(("Path:", "Gate:"))
        ]
        checked: int = 0
        for line in lines:
            tokens: list[str] = backtick_tokens(line)
            paths: list[str] = [t for t in tokens if "/" in t]
            symbols: list[str] = [t for t in tokens if "/" not in t]
            for token in paths:
                assert (REPO / token).exists(), f"{name}: path {token} missing"
                checked += 1
            scoped: bool = line.startswith("Path:") and bool(paths)
            haystack: str = (
                "\n".join(text_under(p) for p in paths)
                if scoped
                else non_test_source
            )
            where: str = (
                ", ".join(paths) if scoped else f"{SRC_DIR} (non-test files)"
            )
            for token in symbols:
                assert re.search(rf"\b{re.escape(token)}\b", haystack), (
                    f"{name}: symbol {token} not found in {where}"
                )
                checked += 1
        assert checked > 0, (
            f"{name}: its Path/Gate lines name nothing the gate can check"
        )
        checked_overall += checked
    assert checked_overall > 0, "no contract token was checked at all"


def test_core_is_portable() -> None:
    core: str = read(REPO / "AGENTS.md").lower()
    for token in FORBIDDEN_IN_CORE:
        assert token.lower() not in core, f'AGENTS.md contains "{token}"'


def test_always_loaded_files_within_word_budget() -> None:
    for f in ALWAYS_LOADED:
        assert (REPO / f).exists(), (
            f"{f} is missing; the budget would fall for free"
        )
    total: int = sum(len(read(REPO / f).split()) for f in ALWAYS_LOADED)
    assert total <= WORD_BUDGET, f"combined {total} words > budget {WORD_BUDGET}"


def test_cited_commit_hashes_exist() -> None:
    md: str = read(REPO / "agents/project/domain-context.md")
    hashes: list[str] = sorted(
        {
            h
            for h in re.findall(r"\b[0-9a-f]{7,40}\b", md)
            if re.search(r"\d", h)
        }
    )
    assert len(hashes) > 0, "no commit hashes found in domain-context.md"
    for h in hashes:
        r: subprocess.CompletedProcess[bytes] = subprocess.run(
            ["git", "cat-file", "-e", f"{h}^{{commit}}"],
            cwd=REPO,
            capture_output=True,
            check=False,
        )
        assert r.returncode == 0, f"cited commit {h} not found in history"


def test_knowledge_files_hold_no_private_data() -> None:
    scanned: int = 0
    for f in KNOWLEDGE_FILES:
        p: Path = REPO / f
        if not p.exists():
            continue
        scanned += 1
        text: str = read(p)
        assert not re.search(
            r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text
        ), f"{f} contains an IP address"
        assert not re.search(
            r"\b[\w.+-]+@[\w-]+\.[A-Za-z]{2,}\b", text
        ), f"{f} contains an email address"
    assert scanned == len(KNOWLEDGE_FILES)


def test_docs_cite_rule_ids_that_exist() -> None:
    valid: set[str] = set(
        re.findall(r"^- ([IPCM]\d+)\.", read(REPO / "AGENTS.md"), re.MULTILINE)
    )
    assert len(valid) > 0
    doc_files: list[Path] = []
    for rel in DOCS_PATHS:
        target: Path = REPO / rel
        if target.is_file():
            doc_files.append(target)
        elif target.is_dir():
            doc_files.extend(
                p for p in target.rglob("*") if p.suffix in (".md", ".rst")
            )
    assert len(doc_files) > 0
    for p in doc_files:
        for m in re.finditer(
            r"\brules? ([IPCM]\d+)\b", read(p), re.IGNORECASE
        ):
            assert m.group(1).upper() in valid, (
                f"{p.name}: unknown rule id {m.group(1)}"
            )


def _strip_comments(code: str) -> str:
    """Blank out comments while leaving strings and line positions intact."""
    lines: list[str] = code.splitlines(keepends=True)
    try:
        tokens: list[tokenize.TokenInfo] = list(
            tokenize.generate_tokens(io.StringIO(code).readline)
        )
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return re.sub(r"(?m)^\s*#.*$", "", code)
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        row: int
        col: int
        row, col = tok.start
        end_col: int = tok.end[1]
        line: str = lines[row - 1]
        lines[row - 1] = line[:col] + " " * (end_col - col) + line[end_col:]
    return "".join(lines)


def _code_files() -> list[tuple[str, str]]:
    return [
        (p.relative_to(SRC).as_posix(), _strip_comments(read(p)))
        for p in source_files()
        if not is_test_path(p)
    ]


def test_grep_gates_scan_files_at_all() -> None:
    assert len(_code_files()) > 0


@pytest.mark.parametrize(
    ("name", "pattern", "exempt"),
    GREP_GATES,
    ids=[g[0] for g in GREP_GATES],
)
def test_grep_gate(
    name: str,
    pattern: re.Pattern[str],
    exempt: Callable[[str], bool],
) -> None:
    offenders: list[str] = [
        rel
        for rel, code in _code_files()
        if not exempt(rel) and pattern.search(code)
    ]
    assert offenders == [], f"{name}: {offenders}"


def test_project_commands_use_venv() -> None:
    scanned: int = 0
    offenders: list[str] = []
    for rel in VENV_COMMAND_FILES:
        path: Path = REPO / rel
        assert path.exists(), f"{rel} is missing"
        scanned += 1
        for lineno, raw in enumerate(read(path).splitlines(), start=1):
            stripped: str = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            code_part: str = stripped.split("#", 1)[0]
            if NON_VENV_CMD_RE.search(code_part):
                offenders.append(f"{rel}:{lineno}: {stripped}")
    for rel in VENV_DOC_FILES:
        path = REPO / rel
        assert path.exists(), f"{rel} is missing"
        scanned += 1
        in_block: bool = False
        for lineno, raw in enumerate(read(path).splitlines(), start=1):
            stripped = raw.strip()
            if stripped.startswith("```"):
                in_block = not in_block
                continue
            if not in_block or not stripped or stripped.startswith("#"):
                continue
            code_part = stripped.split("#", 1)[0]
            if NON_VENV_CMD_RE.search(code_part):
                offenders.append(f"{rel}:{lineno}: {stripped}")
    assert scanned == len(VENV_COMMAND_FILES) + len(VENV_DOC_FILES)
    assert offenders == [], f"Commands must use .venv: {offenders}"
