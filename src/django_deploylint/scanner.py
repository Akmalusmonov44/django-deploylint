"""Conservative source-level checks. Never imports the inspected project."""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import subprocess
import tokenize

MAX_BYTES = 1024 * 1024
UNKNOWN = object()
LEVELS = {"low": 1, "medium": 2, "high": 3}
RULE_IDS = tuple(f"DDL{i:03d}" for i in range(1, 39))
# Core defaults documented in Django 5.2 and 6.0. Applied only to
# unassigned keys, never to unknown values from dynamic code/imports.
DEFAULTS = {
    "DEBUG": False, "SECRET_KEY": "", "ALLOWED_HOSTS": [],
    "SESSION_COOKIE_SECURE": False, "CSRF_COOKIE_SECURE": False,
    "SECURE_SSL_REDIRECT": False, "SECURE_HSTS_SECONDS": 0, "MIDDLEWARE": None,
    "SECRET_KEY_FALLBACKS": [],
}
KEYS = {
    "DEBUG", "SECRET_KEY", "SECRET_KEY_FALLBACKS", "ALLOWED_HOSTS",
    "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE", "SECURE_SSL_REDIRECT",
    "SECURE_HSTS_SECONDS", "MIDDLEWARE", "CORS_ALLOW_ALL_ORIGINS",
    "CORS_ORIGIN_ALLOW_ALL", "CORS_ALLOW_CREDENTIALS", "DATABASES", "REST_FRAMEWORK", "INSTALLED_APPS",
}


@dataclass(frozen=True)
class Location:
    path: str
    line: int | None
    origin: str = "source"


@dataclass(frozen=True)
class Value:
    value: object
    where: Location


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    path: str
    line: int | None
    message: str
    remediation: str
    origin: str = "source"


@dataclass
class Report:
    files: list[str]
    findings: list[Finding]
    unresolved: list[str]
    notes: list[str]
    defaulted: list[str] = field(default_factory=list)
    scanned_source_files: int = 0
    complete: bool = True
    settings_summary: dict[str, dict[str, str]] = field(default_factory=dict)
    history: dict | None = None

    def as_dict(self) -> dict:
        from .rules import category, explanation
        result = asdict(self)
        for i, finding in enumerate(result["findings"]):
            finding["category"] = category(finding["rule"])
            finding["explanation"] = explanation(finding["rule"])
            if self.history and i < len(self.history.get("statuses", [])):
                finding["status"] = self.history["statuses"][i]
        return result


class ScanError(Exception):
    """Scan cannot reliably complete."""


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def read_tree(path: Path, label: str) -> ast.Module:
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ScanError(f"{label}: settings file exceeds 1 MiB")
        with tokenize.open(path) as source:
            content = source.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ScanError(f"{label}: settings file exceeds 1 MiB")
        return ast.parse(content, filename=label)
    except SyntaxError as exc:
        raise ScanError(f"{label}:{exc.lineno or 1}: invalid Python syntax") from None
    except (OSError, UnicodeError, LookupError, RecursionError, ValueError) as exc:
        # Never print source text or raw exception payloads.
        raise ScanError(f"{label}: cannot read or parse settings ({type(exc).__name__})") from None


def literal(node: ast.AST) -> object:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, RecursionError, OverflowError):
        return UNKNOWN


def evaluate(node: ast.AST, state: dict[str, Value], depth: int = 0) -> object:
    """Restricted literal expressions only; no access to runtime environment."""
    if depth > 32:
        return UNKNOWN
    if isinstance(node, ast.Name):
        return state.get(node.id, Value(UNKNOWN, Location("", None))).value
    if isinstance(node, (ast.List, ast.Tuple)):
        items = [evaluate(n, state, depth + 1) for n in node.elts]
        if any(x is UNKNOWN for x in items):
            return UNKNOWN
        return items if isinstance(node, ast.List) else tuple(items)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        result = evaluate(node.operand, state, depth + 1)
        return UNKNOWN if result is UNKNOWN else not bool(result)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        lhs, rhs = evaluate(node.left, state, depth + 1), evaluate(node.right, state, depth + 1)
        if type(lhs) is type(rhs) and isinstance(lhs, (list, tuple, str)) and len(lhs) + len(rhs) <= 10000:
            return lhs + rhs
        if type(lhs) is int and type(rhs) is int:
            return lhs + rhs
        return UNKNOWN
    if isinstance(node, ast.IfExp):
        test = evaluate(node.test, state, depth + 1)
        if test is not UNKNOWN:
            return evaluate(node.body if test else node.orelse, state, depth + 1)
    return literal(node)


def affected(node: ast.AST) -> set[str]:
    """Identify direct assignments and common mutations of monitored names."""
    hits: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            hits.update(a.asname or a.name.split(".")[0] for a in child.names if a.name != "*")
        if isinstance(child, ast.Name) and isinstance(child.ctx, (ast.Store, ast.Del)):
            hits.add(child.id)
        elif isinstance(child, (ast.Subscript, ast.Attribute)):
            if isinstance(child.ctx, (ast.Store, ast.Del)):
                hits.update(n.id for n in ast.walk(child.value) if isinstance(n, ast.Name))
        elif isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute):
            hits.update(n.id for n in ast.walk(child.func.value) if isinstance(n, ast.Name))
    return hits


def collect(tree: ast.Module, label: str, state: dict[str, Value],
            layers: dict[str, dict[str, Value]]) -> None:
    for stmt in tree.body:
        where = Location(label, stmt.lineno)
        if isinstance(stmt, ast.ImportFrom) and any(a.name == "*" for a in stmt.names):
            # Resolve only explicitly selected earlier sibling modules, without importing.
            sibling = (Path(label).parent / f"{stmt.module}.py").as_posix()
            if stmt.level == 1 and stmt.module and "." not in stmt.module and sibling in layers:
                # Unknown explicit exports are conservative; ordinary settings modules
                # export public names. Missing settings remain missing, for default checks.
                if "__all__" in layers[sibling]:
                    state.update({key: Value(UNKNOWN, where) for key in set(state) | KEYS})
                else:
                    state.update({key: val for key, val in layers[sibling].items() if not key.startswith("_")})
            else:
                state.update({key: Value(UNKNOWN, where) for key in set(state) | KEYS})
            continue
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for alias in stmt.names:
                name = alias.asname or alias.name.split(".")[0]
                state[name] = Value(UNKNOWN, where)
            continue
        if isinstance(stmt, ast.Assign):
            targets, value = stmt.targets, stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets, value = [stmt.target], stmt.value
        else:
            targets, value = [], None
        direct = {t.id for t in targets if isinstance(t, ast.Name)}
        # Conditional wildcard imports can affect any setting.
        if any((isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names))
               or (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {"exec", "globals"})
               for n in ast.walk(stmt)):
            state.update({key: Value(UNKNOWN, where) for key in set(state) | KEYS})
        # Direct mutation makes object aliases uncertain too.
        for key in affected(stmt) - direct:
            entry = state.get(key)
            if entry and isinstance(entry.value, (list, dict)):
                for alias, other in list(state.items()):
                    if other.value is entry.value:
                        state[alias] = Value(UNKNOWN, where)
            state[key] = Value(UNKNOWN, where)
        result = evaluate(value, state) if value is not None else UNKNOWN
        for key in direct:
            state[key] = Value(result, where)


def run_rules(state: dict[str, Value]) -> list[Finding]:
    findings: list[Finding] = []

    def get(key: str) -> object:
        entry = state.get(key)
        return entry.value if entry else UNKNOWN

    def flag(key: str, rule: str, severity: str, message: str, fix: str) -> None:
        where = state[key].where
        if where.origin == "default":
            message = f"{key} is not assigned; assuming Django's documented default. " + message.replace("explicitly ", "").replace("literal ", "")
        findings.append(Finding(rule, severity, where.path, where.line, message, fix, where.origin))

    if get("DEBUG") is not UNKNOWN and bool(get("DEBUG")):
        flag("DEBUG", "DDL001", "high", "DEBUG is truthy in source configuration.",
             "Disable DEBUG in deployment settings.")
    if get("SECRET_KEY") == "":
        flag("SECRET_KEY", "DDL016", "high", "SECRET_KEY is empty.",
             "Supply a generated signing key from protected configuration before deploying.")
    elif isinstance(get("SECRET_KEY"), str):
        flag("SECRET_KEY", "DDL002", "high", "SECRET_KEY is a literal string in source.",
             "Load it from a protected secret store or environment; rotate if exposed.")
    hosts = get("ALLOWED_HOSTS")
    if isinstance(hosts, (list, tuple)) and "*" in hosts:
        flag("ALLOWED_HOSTS", "DDL003", "high", "ALLOWED_HOSTS permits every host.",
             "Specify trusted hostnames or enforce equivalent host validation.")
    elif isinstance(hosts, (list, tuple)) and not hosts:
        flag("ALLOWED_HOSTS", "DDL004", "medium", "ALLOWED_HOSTS is empty.",
             "Set deployment hostnames explicitly.")
    for key, rule, message, fix in [
        ("SESSION_COOKIE_SECURE", "DDL005", "Session cookies are explicitly not HTTPS-only.",
         "Enable SESSION_COOKIE_SECURE for HTTPS deployments."),
        ("CSRF_COOKIE_SECURE", "DDL006", "CSRF cookies are explicitly not HTTPS-only.",
         "Enable CSRF_COOKIE_SECURE for HTTPS deployments."),
        ("SECURE_SSL_REDIRECT", "DDL007", "Django HTTPS redirection is explicitly disabled.",
         "Enforce HTTPS at Django or a trusted reverse proxy."),
    ]:
        if get(key) is False:
            flag(key, rule, "medium", message, fix)
    hsts = get("SECURE_HSTS_SECONDS")
    if type(hsts) is int and hsts <= 0:
        flag("SECURE_HSTS_SECONDS", "DDL008", "medium", "HSTS is explicitly disabled or invalid.",
             "Plan and enable HSTS after confirming HTTPS works throughout the site.")
    middleware = get("MIDDLEWARE")
    if middleware is None:
        middleware = []
    if isinstance(middleware, (list, tuple)) and all(isinstance(x, str) for x in middleware):
        if "django.middleware.security.SecurityMiddleware" not in middleware:
            flag("MIDDLEWARE", "DDL009", "medium", "SecurityMiddleware is absent from the literal middleware list.",
                 "Review whether Django SecurityMiddleware or equivalent proxy protections are required.")
        if "django.middleware.csrf.CsrfViewMiddleware" not in middleware:
            flag("MIDDLEWARE", "DDL010", "medium", "CsrfViewMiddleware is absent from the literal middleware list.",
                 "Verify CSRF protection for browser requests; enable middleware where appropriate.")
    for key in ("CORS_ALLOW_ALL_ORIGINS", "CORS_ORIGIN_ALLOW_ALL"):
        if get(key) is True:
            flag(key, "DDL011", "high" if get("CORS_ALLOW_CREDENTIALS") is True else "medium",
                 "CORS allows all origins in source configuration.",
                 "Restrict CORS to required origins and review credentialed requests.")
    dbs = get("DATABASES")
    if isinstance(dbs, dict) and any(isinstance(db, dict) and isinstance(db.get("PASSWORD"), str)
                                     and bool(db["PASSWORD"]) for db in dbs.values()):
        flag("DATABASES", "DDL012", "high", "A database password is a nonempty literal string.",
             "Move credentials into protected configuration; rotate exposed passwords.")
    fallbacks = get("SECRET_KEY_FALLBACKS")
    if isinstance(fallbacks, (list, tuple)) and any(isinstance(x, str) and x for x in fallbacks):
        flag("SECRET_KEY_FALLBACKS", "DDL013", "high", "A fallback signing key is a nonempty literal string.",
             "Load fallback keys securely and retire them after the rotation window.")
    return findings


def tracked_hygiene(root: Path) -> tuple[list[Finding], str | None]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--"],
            capture_output=True, timeout=10, check=False,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        )
        if proc.returncode:
            return [], "Git hygiene skipped: no readable Git index."
    except (OSError, subprocess.TimeoutExpired):
        return [], "Git hygiene skipped: git unavailable or timed out."
    out: list[Finding] = []
    environments: set[str] = set()
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        path = raw.decode("utf-8", errors="replace")
        name = Path(path).name.lower()
        if name in {".env.example", ".env.sample", ".env.template", ".env.dist"}:
            continue
        if name == ".env" or name.startswith(".env."):
            out.append(Finding("DDL014", "high", path, None, "Environment file is tracked by Git.",
                               "Check for secrets, stop tracking sensitive files, and rotate exposed credentials.", "git"))
        elif name in {"db.sqlite3", "db.sqlite", "local.sqlite3"}:
            out.append(Finding("DDL015", "low", path, None, "Local SQLite database is tracked by Git.",
                               "Check for personal data and exclude local databases when appropriate.", "git"))
        elif name in {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"} or name.endswith((".key", ".p12", ".pfx")):
            out.append(Finding("DDL024", "medium", path, None, "A possible private-key or credential file is tracked by Git.",
                               "Inspect privately and remove or rotate if it contains sensitive credentials.", "git"))
        parts = path.split("/")
        for i, part in enumerate(parts[:-1]):
            if part.lower() in {".venv", "venv", "virtualenv"}:
                environments.add("/".join(parts[:i+1]))
                break
    for directory in sorted(environments):
        out.append(Finding("DDL025", "low", directory, None, "Virtual environment files are tracked by Git.",
                           "Ignore generated environments and track dependency declarations instead.", "git"))
    return out, None


def scan(root: Path, settings: list[str] | None = None, *, git: bool = True,
         defaults: bool = True, project: bool = True) -> Report:
    from .project import discover, inventory, source_scan
    from .patterns import settings_patterns
    from .drf import drf_settings_findings
    from .comparison import summarize_settings

    root = root.resolve()
    if not root.is_dir():
        raise ScanError("Project root does not exist or is not a directory.")
    paths: list[Path] = []
    coverage_notes: list[str] = []
    if not settings or project:
        paths, coverage_notes = inventory(root)
    notes: list[str] = []
    if not settings:
        settings, discovery_note = discover(root, paths)
        notes.append(discovery_note)
    state: dict[str, Value] = {}
    files: list[str] = []
    layers: dict[str, dict[str, Value]] = {}
    source_findings: list[Finding] = []
    visiting: set[str] = set()

    def load(raw: str, depth: int = 0, *, explicit: bool = False) -> None:
        if depth > 24 or len(files) > 100:
            raise ScanError("Settings import depth or file limit exceeded.")
        try:
            path = (root / raw).resolve(strict=True)
            label = rel(root, path)
        except (OSError, ValueError, RuntimeError):
            raise ScanError("A selected settings file is missing or outside the project root.") from None
        if not path.is_file() or path.suffix != ".py":
            raise ScanError(f"{label}: select a Python settings file.")
        if label in visiting:
            raise ScanError("Circular settings import detected.")
        if label in layers and not explicit:
            return
        tree = read_tree(path, label)
        visiting.add(label)
        # Resolve only the simple, top-level relative sibling wildcard imports.
        # Keep manual layer ordering as an explicit modeling choice.
        if len(settings) == 1:
            for stmt in tree.body:
                if (isinstance(stmt, ast.ImportFrom) and stmt.level == 1
                    and stmt.module and "." not in stmt.module and any(a.name == "*" for a in stmt.names)):
                    target = path.parent / (stmt.module + ".py")
                    if target.is_file() and not target.is_symlink() and target.resolve().is_relative_to(root):
                        load(rel(root, target.resolve()), depth + 1)
        collect(tree, label, state, layers)
        layers[label] = dict(state)
        files.append(label)
        source_findings.extend(settings_patterns(tree, label))
        visiting.remove(label)

    for raw in settings:
        load(raw, explicit=True)
    defaulted: list[str] = []
    if defaults:
        for key, value in DEFAULTS.items():
            if key not in state:
                defaulted.append(key)
                state[key] = Value(value, Location(files[-1], None, "default"))
        notes.append("Absent settings use documented Django 5.2/6.0 core defaults as deployment review prompts; dynamic or imported values remain unresolved.")
    else:
        notes.append("Django default-value checks disabled.")
    findings = run_rules(state)
    findings.extend(drf_settings_findings(state, files[-1], defaults))
    # Source-level findings persist even if a later layer overrides that literal.
    # Avoid duplicate reporting of the same rule and source line.
    unique = {(f.rule, f.path, f.line, f.origin): f for f in source_findings + findings}
    findings = list(unique.values())
    notes.extend(["Static source review only; project code is never imported, executed, or sent anywhere.",
                  "Review unresolved settings, external overrides, and actual deployment configuration with Django's runtime deployment checks."])
    if git:
        extra, note = tracked_hygiene(root)
        findings.extend(extra)
        notes.append(note or "Git tracked-file hygiene checks completed.")
    else:
        notes.append("Git hygiene disabled.")
    scanned = 0
    if project:
        extra, scanned, partial = source_scan(root, paths, set(files))
        findings.extend(extra)
        coverage_notes.extend(partial)
    else:
        notes.append("Application-source scanning disabled.")
    notes.extend(coverage_notes)
    findings = sorted(set(findings), key=lambda f: (-LEVELS[f.severity], f.path, f.line or 0, f.rule, f.message))
    unresolved = sorted(key for key in KEYS if key not in state or state[key].value is UNKNOWN)
    return Report(files, findings, unresolved, notes, sorted(defaulted), scanned, not coverage_notes,
                  summarize_settings(state))
