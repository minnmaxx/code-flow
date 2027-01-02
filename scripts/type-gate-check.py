"""AST checks for Python typing and union-input rules."""

from __future__ import annotations

import ast
import pathlib
import subprocess
import sys

REPO: pathlib.Path = pathlib.Path(__file__).resolve().parents[1]


def _tracked_python_files() -> list[pathlib.Path]:
    raw_output: str = subprocess.check_output(
        ["git", "ls-files", "src", "test"],
        cwd=REPO,
        text=True,
    )
    paths: list[pathlib.Path] = []
    for rel in raw_output.splitlines():
        if not rel.endswith(".py"):
            continue
        candidate: pathlib.Path = REPO / rel
        if candidate.is_file():
            paths.append(candidate)
    return paths


def _module_aliases(tree: ast.Module) -> dict[str, ast.expr]:
    aliases: dict[str, ast.expr] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            aliases[node.targets[0].id] = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            aliases[node.target.id] = node.value
        elif isinstance(node, ast.TypeAlias):
            aliases[node.name.id] = node.value
    return aliases


def _expr_has_union(
    expr: ast.expr,
    aliases: dict[str, ast.expr],
    seen: set[str],
) -> bool:
    for node in ast.walk(expr):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return True
        if isinstance(node, ast.Subscript):
            base: str = ast.unparse(node.value)
            if base in {"Union", "typing.Union", "Optional", "typing.Optional"}:
                return True
        if isinstance(node, ast.Name) and node.id in aliases and node.id not in seen:
            next_seen: set[str] = seen | {node.id}
            if _expr_has_union(aliases[node.id], aliases, next_seen):
                return True
    return False


def _collect_findings(metric: str) -> list[str]:
    findings: list[str] = []
    for path in _tracked_python_files():
        rel: str = path.relative_to(REPO).as_posix()
        source: str = path.read_text(encoding="utf-8")
        tree: ast.Module = ast.parse(source, filename=rel)
        aliases: dict[str, ast.expr] = _module_aliases(tree)

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params: list[ast.arg] = (
                    node.args.posonlyargs + node.args.args + node.args.kwonlyargs
                )
                if metric == "untyped-functions":
                    missing: bool = any(
                        arg.annotation is None
                        for arg in params
                        if arg.arg not in {"self", "cls"}
                    )
                    if node.args.vararg is not None and node.args.vararg.annotation is None:
                        missing = True
                    if node.args.kwarg is not None and node.args.kwarg.annotation is None:
                        missing = True
                    if node.returns is None:
                        missing = True
                    if missing:
                        findings.append(f"{rel}:{node.lineno}:{node.name}")
                elif metric == "union-inputs":
                    all_params: list[ast.arg] = list(params)
                    if node.args.vararg is not None:
                        all_params.append(node.args.vararg)
                    if node.args.kwarg is not None:
                        all_params.append(node.args.kwarg)
                    for arg in all_params:
                        if arg.annotation is not None and _expr_has_union(
                            arg.annotation, aliases, set()
                        ):
                            rendered: str = ast.unparse(arg.annotation)
                            findings.append(
                                f"{rel}:{arg.lineno}:{node.name}({arg.arg}: {rendered})"
                            )
            elif metric == "untyped-variables" and isinstance(node, ast.Assign):
                for target in node.targets:
                    if not isinstance(target, ast.Subscript):
                        findings.append(f"{rel}:{node.lineno}:{ast.unparse(target)}")
    return findings


def main(argv: list[str]) -> int:
    if len(argv) not in {2, 3} or (len(argv) == 3 and argv[2] != "--list"):
        sys.stderr.write(
            "usage: type-gate-check.py <untyped-functions|untyped-variables|union-inputs> [--list]\n"
        )
        return 2
    metric: str = argv[1]
    if metric not in {"untyped-functions", "untyped-variables", "union-inputs"}:
        sys.stderr.write(f"unknown metric: {metric}\n")
        return 2
    findings: list[str] = _collect_findings(metric)
    if len(argv) == 3:
        for item in findings:
            sys.stdout.write(f"{item}\n")
    else:
        sys.stdout.write(f"{len(findings)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
