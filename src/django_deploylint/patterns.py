"""Review secret literals and common unsafe environment fallback patterns."""
from __future__ import annotations

import ast

from .scanner import Finding, literal


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        return f"{prefix}.{node.attr}" if prefix else ""
    return ""


LOOKUPS = {"os.getenv", "getenv", "os.environ.get", "environ.get",
           "env", "config", "env.str", "env.bool", "env.int", "env.get"}


def lookup(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        return dotted(node.func) in LOOKUPS
    return (isinstance(node, ast.Subscript) and dotted(node.value) in {"os.environ", "environ"})


def fallback(node: ast.AST) -> ast.AST | None:
    if isinstance(node, ast.Call) and lookup(node):
        for kw in node.keywords:
            if kw.arg == "default":
                return kw.value
        if len(node.args) >= 2:
            return node.args[1]
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or) and len(node.values) == 2 and lookup(node.values[0]):
        return node.values[1]
    return None


def nonempty_string(node: ast.AST | None) -> bool:
    return node is not None and isinstance(literal(node), str) and bool(literal(node))


def literal_password(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Dict) and any(
        isinstance(key, ast.Constant) and key.value == "PASSWORD" and
        (nonempty_string(value) or nonempty_string(fallback(value)))
        for key, value in zip(n.keys, n.values)
    ) for n in ast.walk(node))


def settings_patterns(tree: ast.Module, label: str) -> list[Finding]:
    out: set[Finding] = set()

    def add(rule: str, severity: str, line: int, msg: str, fix: str) -> None:
        out.add(Finding(rule, severity, label, line, msg, fix))

    # These review actual literals in selected source files even if a later layer
    # overrides them. Comments, string contents and environment values are not printed.
    for stmt in ast.walk(tree):
        if isinstance(stmt, ast.Assign):
            targets, val = stmt.targets, stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets, val = [stmt.target], stmt.value
        else:
            continue
        names = {t.id for t in targets if isinstance(t, ast.Name)}
        line = stmt.lineno
        if "SECRET_KEY" in names:
            if nonempty_string(val):
                add("DDL002", "high", line, "SECRET_KEY is a literal string in source.",
                    "Load it from a protected secret store or environment; rotate if exposed.")
            if nonempty_string(fallback(val)):
                add("DDL017", "high", line, "SECRET_KEY has a literal environment fallback.",
                    "Require a secret from protected configuration rather than using a source fallback.")
        if "SECRET_KEY_FALLBACKS" in names and isinstance(val, (ast.List, ast.Tuple)):
            if any(nonempty_string(x) or nonempty_string(fallback(x)) for x in val.elts):
                add("DDL013", "high", line, "A fallback signing key is a nonempty literal or fallback.",
                    "Load fallback keys securely and retire them after the rotation window.")
        database_targets = [t for t in targets if isinstance(t, ast.Subscript) and
                            any(isinstance(n, ast.Name) and n.id == "DATABASES" for n in ast.walk(t.value))]
        if (("DATABASES" in names or database_targets) and literal_password(val)) or any(
                isinstance(t.slice, ast.Constant) and t.slice.value == "PASSWORD" and
                (nonempty_string(val) or nonempty_string(fallback(val))) for t in database_targets):
            add("DDL012", "high", line, "A database password is a nonempty literal or fallback.",
                "Move credentials to protected configuration; rotate exposed passwords.")
        if "DEBUG" in names:
            default = fallback(val)
            if default is not None:
                v = literal(default)
                name = dotted(val.func) if isinstance(val, ast.Call) else ""
                if v is True or (isinstance(v, str) and (
                    v.lower() in {"true", "yes", "on", "1"} if name in {"env.bool", "config"} else bool(v)
                )):
                    add("DDL018", "medium", line, "DEBUG has a potentially truthy environment fallback.",
                        "Use an explicitly parsed boolean with a disabled default and review deployment values.")
            if (isinstance(val, ast.Call) and dotted(val.func) == "bool" and len(val.args) == 1
                and lookup(val.args[0])):
                add("DDL019", "medium", line, "DEBUG wraps an environment lookup in bool().",
                    "Parse explicit boolean tokens; nonempty strings such as False are truthy in Python.")
    return sorted(out, key=lambda f: (f.line or 0, f.rule, f.message))
