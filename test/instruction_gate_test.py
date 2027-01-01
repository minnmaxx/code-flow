"""Instruction gate. Adapted from gap-trap (pytest).

Verifies that every symbol and path cited by a contract in AGENTS.project.md
exists where claimed, AGENTS.md stays portable, always-loaded instruction
files stay within the word budget, cited commit hashes exist in git history,
knowledge files hold no private data, docs cite valid rule IDs, and grep
gates enforce contract Never clauses across non-test source files.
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
REPO = Path(__file__).resolve().parents[1]
SRC_DIR = "src"
SOURCE_EXT = (".py",)
TEST_DIRS = {"tests", "test", "__tests__"}
FORBIDDEN_IN_CORE = [
    "code-flow",
    "code_flow",
    "issue_registry",
    "config_loader",
    "pydantic_ai",
    "pydantic-ai",
    SRC_DIR,
    "agents/project",
]
WORD_BUDGET = 3000
MIN_CONTRACTS = 4
ALWAYS_LOADED = ["AGENTS.md", "AGENTS.project.md", "CLAUDE.md"]
KNOWLEDGE_FILES = [
    "agents/project/domain-context.md",
    "agents/project/glossary.md",
    "agents/project/out-of-scope.md",
    "agents/generic/agent-workflows.md",
]
DOCS_PATHS = ["README.md", "docs"]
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

SRC = REPO / SRC_DIR
FIELD_RE = re.compile(r"^(Owns|Path|Never|Gate):")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def source_files() -> list[Path]:
    return [
        p
        for p in SRC.rglob("*")
        if p.is_file() and p.suffix in SOURCE_EXT and "__pycache__" not in p.parts
    ]


def is_test_path(p: Path) -> bool:
    rel = p.relative_to(SRC)
    return (
        any(part in TEST_DIRS for part in rel.parts)
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
    )


def parse_contracts(md: str) -> list[tuple[str, str]]:
    section = (
        md.split("## Architecture contracts", 1)[1].split("\n## ", 1)[0]
        if "## Architecture contracts" in md
        else ""
    )
    out: list[tuple[str, str]] = []
    for block in section.split("\n### ")[1:]:
        name, _, body = block.partition("\n")
        out.append((name.strip(), body))
    return out


def fold_fields(body: str) -> list[str]:
    """Fold wrapped markdown lines back into the contract field they continue."""
    out: list[str] = []
    open_field = False
    for raw in body.splitlines():
        line = raw.strip()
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
    p = REPO / rel
    if not p.exists():
        return ""
    if p.is_dir():
        return "\n".join(
            read(f) for f in p.rglob("*") if f.suffix in SOURCE_EXT and f.is_file()
        )
    return read(p)


def test_contracts_have_all_four_lines() -> None:
    contracts = parse_contracts(read(REPO / "AGENTS.project.md"))
    assert len(contracts) >= MIN_CONTRACTS
    for name, body in contracts:
        fields = fold_fields(body)
        for field in ("Owns:", "Path:", "Never:", "Gate:"):
            assert any(line.startswith(field) for line in fields), (
                f"{name} missing {field}"
            )


def test_every_symbol_and_path_in_contracts_exists() -> None:
    contracts = parse_contracts(read(REPO / "AGENTS.project.md"))
    non_test_source = "\n".join(
        read(p) for p in source_files() if not is_test_path(p)
    )
    checked_overall = 0
    for name, body in contracts:
        lines = [
            line
            for line in fold_fields(body)
            if line.startswith(("Path:", "Gate:"))
        ]
        checked = 0
        for line in lines:
            tokens = backtick_tokens(line)
            paths = [t for t in tokens if "/" in t]
            symbols = [t for t in tokens if "/" not in t]
            for token in paths:
                assert (REPO / token).exists(), f"{name}: path {token} missing"
                checked += 1
            scoped = line.startswith("Path:") and bool(paths)
            haystack = (
                "\n".join(text_under(p) for p in paths)
                if scoped
                else non_test_source
            )
            where = ", ".join(paths) if scoped else f"{SRC_DIR} (non-test files)"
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
    core = read(REPO / "AGENTS.md").lower()
    for token in FORBIDDEN_IN_CORE:
        assert token.lower() not in core, f'AGENTS.md contains "{token}"'


def test_always_loaded_files_within_word_budget() -> None:
    for f in ALWAYS_LOADED:
        assert (REPO / f).exists(), (
            f"{f} is missing; the budget would fall for free"
        )
    total = sum(len(read(REPO / f).split()) for f in ALWAYS_LOADED)
    assert total <= WORD_BUDGET, f"combined {total} words > budget {WORD_BUDGET}"


def test_cited_commit_hashes_exist() -> None:
    md = read(REPO / "agents/project/domain-context.md")
    hashes = sorted(
        {
            h
            for h in re.findall(r"\b[0-9a-f]{7,40}\b", md)
            if re.search(r"\d", h)
        }
    )
    assert len(hashes) > 0, "no commit hashes found in domain-context.md"
    for h in hashes:
        r = subprocess.run(
            ["git", "cat-file", "-e", f"{h}^{{commit}}"],
            cwd=REPO,
            capture_output=True,
            check=False,
        )
        assert r.returncode == 0, f"cited commit {h} not found in history"


def test_knowledge_files_hold_no_private_data() -> None:
    scanned = 0
    for f in KNOWLEDGE_FILES:
        p = REPO / f
        if not p.exists():
            continue
        scanned += 1
        text = read(p)
        assert not re.search(
            r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text
        ), f"{f} contains an IP address"
        assert not re.search(
            r"\b[\w.+-]+@[\w-]+\.[A-Za-z]{2,}\b", text
        ), f"{f} contains an email address"
    assert scanned == len(KNOWLEDGE_FILES)


def test_docs_cite_rule_ids_that_exist() -> None:
    valid = set(
        re.findall(r"^- ([IPCM]\d+)\.", read(REPO / "AGENTS.md"), re.MULTILINE)
    )
    assert len(valid) > 0
    doc_files: list[Path] = []
    for rel in DOCS_PATHS:
        target = REPO / rel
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
    lines = code.splitlines(keepends=True)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(code).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return re.sub(r"(?m)^\s*#.*$", "", code)
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        row, col = tok.start
        end_col = tok.end[1]
        line = lines[row - 1]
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
    offenders = [
        rel
        for rel, code in _code_files()
        if not exempt(rel) and pattern.search(code)
    ]
    assert offenders == [], f"{name}: {offenders}"
