"""Bounded project discovery and conservative application-source checks."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import re
from typing import Iterable

from .scanner import Finding, ScanError, read_tree, rel, MAX_BYTES
from .docker import is_container_file, container_findings
from .drf import drf_python_findings

SKIP_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "env", "virtualenv", "site-packages",
             "node_modules", "__pycache__", "build", "dist", ".tox", ".nox", ".pytest_cache",
             ".mypy_cache", ".ruff_cache", "migrations", "vendor", "staticfiles"}
MAX_FILES = 5000
MAX_DIRS = 5000
MAX_PROJECT_BYTES = 32 * 1024 * 1024


def safe_inside(root: Path, path: Path) -> bool:
    try:
        return not path.is_symlink() and path.resolve().is_relative_to(root)
    except (OSError, RuntimeError):
        return False


def inventory(root: Path) -> tuple[list[Path], list[str]]:
    """Do not follow symlinks; limit traversal and collect only Python/templates."""
    files: list[Path] = []
    notes: list[str] = []
    dirs_seen = 0

    def onerror(exc: OSError) -> None:
        notes.append("A project directory could not be read.")

    for current, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        folder = Path(current)
        dirs_seen += 1
        if dirs_seen > MAX_DIRS:
            notes.append("Project traversal stopped at the directory limit.")
            break
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")
                         and not d.endswith(".egg-info") and safe_inside(root, folder / d)
                         and not (folder / d / "pyvenv.cfg").is_file())
        for name in sorted(names):
            path = folder / name
            if path.suffix.lower() not in {".py", ".html", ".djhtml"} and not is_container_file(path):
                continue
            if re.fullmatch(r"deploylint-(?:report|compare)(?:-\d+)?\.html", name, re.I):
                continue
            if not safe_inside(root, path) or not path.is_file():
                continue
            files.append(path)
            if len(files) >= MAX_FILES:
                notes.append("Project traversal stopped at the source-file limit.")
                return files, notes
    return files, notes


def settings_module(tree: ast.Module) -> set[str]:
    """Extract literal DJANGO_SETTINGS_MODULE declarations, without execution."""
    modules = set()
    for node in ast.walk(tree):
        candidate = None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "setdefault" and len(node.args) >= 2:
                name, val = node.args[:2]
                if isinstance(name, ast.Constant) and name.value == "DJANGO_SETTINGS_MODULE":
                    candidate = val
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
                    if target.slice.value == "DJANGO_SETTINGS_MODULE":
                        candidate = node.value
        if isinstance(candidate, ast.Constant) and isinstance(candidate.value, str):
            if all(part.isidentifier() for part in candidate.value.split(".")):
                modules.add(candidate.value)
    return modules


def discover(root: Path, files: Iterable[Path]) -> tuple[list[str], str]:
    files = list(files)
    manages = [p for p in files if p.name == "manage.py"]
    if root / "manage.py" in manages:
        manages = [root / "manage.py"]
    candidates: set[Path] = set()
    for manage in manages:
        try:
            modules = settings_module(read_tree(manage, rel(root, manage)))
        except ScanError:
            continue
        for module in modules:
            parts = module.split(".")
            for base in (manage.parent, manage.parent / "src", root, root / "src"):
                target = base.joinpath(*parts)
                for path in (target.with_suffix(".py"), target / "__init__.py"):
                    if safe_inside(root, path) and path.is_file():
                        candidates.add(path.resolve())
    if len(candidates) == 1:
        choice = next(iter(candidates))
        return [rel(root, choice)], "Selected the literal settings module from manage.py; verify that this is your deployment configuration."
    if not candidates:
        candidates = {p for p in files if p.name == "settings.py" or
                      (p.parent.name == "settings" and p.name == "__init__.py")}
        # A bare package initializer can be ambiguous when the project instead uses
        # named environments; do not silently pick development or production.
        candidates = {p for p in candidates if p.name != "__init__.py" or
                      not any(q.parent == p.parent and q.name not in {"__init__.py", "base.py"}
                              and q.suffix == ".py" for q in files)}
        if not candidates:
            candidates = {p for p in files if p.parent.name == "settings" and
                          p.name not in {"__init__.py", "base.py"} and p.suffix == ".py"}
    if len(candidates) == 1:
        return [rel(root, next(iter(candidates)))], "Selected the only discovered settings file; verify that it is your deployment configuration."
    if not candidates:
        raise ScanError("No Django settings file found. Run at the project root or use --settings path/to/settings.py.")
    labels = sorted(rel(root, p) for p in candidates)
    preview = ", ".join(labels[:12]) + (" (more candidates omitted)" if len(labels) > 12 else "")
    raise ScanError("Multiple settings candidates; select one with --settings: " + preview)


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        return f"{prefix}.{node.attr}" if prefix else ""
    return ""


def python_findings(tree: ast.Module, label: str) -> list[Finding]:
    aliases: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.level == 0 and stmt.module:
            for a in stmt.names:
                if a.name != "*":
                    aliases[a.asname or a.name] = stmt.module + "." + a.name
        elif isinstance(stmt, ast.Import):
            for a in stmt.names:
                aliases[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]

    def resolved(node: ast.AST) -> str:
        raw = dotted(node)
        head, sep, tail = raw.partition(".")
        return aliases.get(head, head) + (sep + tail if sep else "")

    out: set[Finding] = set()
    def add(rule: str, line: int, msg: str, fix: str) -> None:
        out.add(Finding(rule, "medium", label, line, msg, fix, "application"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for decorator in node.decorator_list:
                expr = decorator.func if isinstance(decorator, ast.Call) else decorator
                if resolved(expr) == "django.views.decorators.csrf.csrf_exempt":
                    add("DDL020", decorator.lineno, "A Django view or class explicitly disables CSRF protection.",
                        "Review the endpoint's request authentication and CSRF requirements.")
        if isinstance(node, ast.Call):
            name = resolved(node.func)
            if name == "django.utils.safestring.mark_safe":
                add("DDL021", node.lineno, "mark_safe bypasses Django HTML escaping.",
                    "Review all input; use escaping or format_html for constructed HTML.")
            if name == "django.views.decorators.csrf.csrf_exempt":
                add("DDL020", node.lineno, "Django CSRF protection is explicitly bypassed.",
                    "Review the endpoint's request authentication and CSRF requirements.")
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"execute", "executemany", "raw", "extra"} and node.args:
                sql = node.args[0]
                interpolated = (isinstance(sql, ast.JoinedStr) or
                    isinstance(sql, ast.BinOp) and isinstance(sql.op, (ast.Mod, ast.Add)) or
                    isinstance(sql, ast.Call) and isinstance(sql.func, ast.Attribute) and sql.func.attr == "format")
                if interpolated:
                    add("DDL022", node.lineno, "A SQL-like method receives dynamically constructed text.",
                        "Verify this is SQL and use parameterized queries rather than interpolating input.")
    out.update(drf_python_findings(tree, label, resolved))
    return sorted(out, key=lambda f: (f.line or 0, f.rule, f.message))


def source_scan(root: Path, paths: list[Path], exclude: set[str]) -> tuple[list[Finding], int, list[str]]:
    findings: list[Finding] = []
    notes: list[str] = []
    count = total_bytes = failures = 0
    for path in paths:
        label = rel(root, path)
        if label in exclude:
            continue
        try:
            size = path.stat().st_size
            if size > MAX_BYTES:
                failures += 1
                continue
            if total_bytes + size > MAX_PROJECT_BYTES:
                notes.append("Application scan stopped at the 32 MiB source budget.")
                break
            total_bytes += size
            if path.suffix.lower() == ".py":
                findings.extend(python_findings(read_tree(path, label), label))
            elif is_container_file(path):
                with path.open("r", encoding="utf-8") as fh:
                    content = fh.read(MAX_BYTES + 1)
                if len(content) > MAX_BYTES:
                    failures += 1
                    continue
                findings.extend(container_findings(path, label, content))
            else:
                # Inspect only single-line Django variable tags; this is a pattern, not taint analysis.
                with path.open("r", encoding="utf-8") as fh:
                    for lineno, line in enumerate(fh, 1):
                        if re.search(r"\{\{[^{}]*\|\s*safe\b[^{}]*\}\}", line):
                            findings.append(Finding("DDL023", "medium", label, lineno,
                                "A template variable uses the safe filter, bypassing escaping.",
                                "Verify the value is trusted or sanitized before displaying HTML.", "application"))
            count += 1
        except (OSError, UnicodeError, ScanError, RecursionError):
            failures += 1
    if failures:
        notes.append(f"{failures} application source file(s) skipped (unreadable, oversized, or unsupported syntax).")
    return findings, count, notes
