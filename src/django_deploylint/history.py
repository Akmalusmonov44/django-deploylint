"""Opt-in local scan history with comparable-scope, line-independent matching."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile

from . import __version__
from .scanner import Finding, Report, ScanError

MAX_HISTORY = 30
MAX_HISTORY_BYTES = 4 * 1024 * 1024


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def fingerprint(f: Finding) -> str:
    # Ignore moving lines while still counting repeated occurrences separately.
    return digest([f.rule, f.path, f.origin, f.severity, f.message])


def scope_id(report: Report, *, defaults: bool, project: bool, git: bool, ignored: list[str]) -> str:
    git_covered = any(n == "Git tracked-file hygiene checks completed." for n in report.notes)
    return digest({"version": __version__, "layers": report.files, "defaults": defaults,
                   "project": project, "git": git, "git_covered": git_covered, "ignored": sorted(set(ignored))})


def directory(root: Path, create: bool = False) -> Path:
    root = root.resolve()
    if not root.is_dir():
        raise ScanError("Project root does not exist or is not a directory.")
    path = root / ".deploylint"
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ScanError("History location is not a regular local directory.")
    if create:
        try:
            path.mkdir(mode=0o700, exist_ok=True)
        except OSError:
            raise ScanError("Local history directory could not be created.") from None
    if not path.resolve().is_relative_to(root):
        raise ScanError("History directory is outside the project.")
    return path


def read_history(root: Path) -> list[dict]:
    path = directory(root) / "history.json"
    if path.is_symlink():
        raise ScanError("Refusing to read a symlinked history file.")
    if not path.exists():
        return []
    try:
        if not path.is_file() or path.stat().st_size > MAX_HISTORY_BYTES:
            raise ValueError()
        data = json.loads(path.read_text(encoding="utf-8"))
        records = data["scans"]
        if data["schema_version"] != 1 or not isinstance(records, list) or len(records) > MAX_HISTORY:
            raise ValueError()
        for record in records:
            if not isinstance(record, dict) or not isinstance(record["scope"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["scope"]) or not isinstance(record["recorded_at"], str):
                raise ValueError()
            if not isinstance(record["counts"], dict) or any(type(record["counts"].get(k)) is not int or record["counts"][k] < 0
                                                               for k in ("high", "medium", "low")):
                raise ValueError()
            if not isinstance(record["findings"], list):
                raise ValueError()
            for f in record["findings"]:
                if not isinstance(f, dict) or any(not isinstance(f.get(k), str) for k in
                                                   ("fingerprint", "rule", "path", "severity", "origin")):
                    raise ValueError()
                if f.get("line") is not None and type(f["line"]) is not int:
                    raise ValueError()
        return records
    except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError) as exc:
        raise ScanError("Local history is unreadable or invalid; preserve it and choose a clean project history directory.") from None


def finding_record(f: Finding) -> dict:
    return {"fingerprint": fingerprint(f), "rule": f.rule, "path": f.path, "severity": f.severity,
            "origin": f.origin, "line": f.line}


def counts(report: Report) -> dict:
    return {level: sum(f.severity == level for f in report.findings) for level in ("high", "medium", "low")}


def delta(previous: list[dict] | None, current: list[dict]) -> dict:
    if previous is None:
        return {"has_baseline": False, "new": 0, "persistent": 0, "no_longer_detected": 0,
                "statuses": ["baseline"] * len(current), "no_longer_details": []}
    remaining = Counter(f["fingerprint"] for f in previous)
    statuses = []
    for f in current:
        key = f["fingerprint"]
        if remaining[key] > 0:
            statuses.append("persistent")
            remaining[key] -= 1
        else:
            statuses.append("new")
    removed = []
    for f in previous:
        k = f["fingerprint"]
        if remaining[k] > 0:
            removed.append({key: f[key] for key in ("rule", "path", "severity", "origin", "line")})
            remaining[k] -= 1
    return {"has_baseline": True, "new": statuses.count("new"), "persistent": statuses.count("persistent"),
            "no_longer_detected": len(removed), "statuses": statuses, "no_longer_details": removed}


def track(root: Path, report: Report, scope: str) -> dict:
    if not report.complete:
        raise ScanError("Partial source scans are not saved as comparable history.")
    folder = directory(root, create=True)
    lock = folder / ".history.lock"
    history = folder / "history.json"
    try:
        with lock.open("x") as fp:
            fp.write(str(os.getpid()))
    except OSError:
        raise ScanError("History is locked or not writable; no history was overwritten.") from None
    temporary = None
    try:
        records = read_history(root)
        matched = [r for r in records if r["scope"] == scope]
        current = [finding_record(f) for f in report.findings]
        diff = delta(matched[-1]["findings"] if matched else None, current)
        record = {"recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "scope": scope, "version": __version__, "counts": counts(report), "findings": current}
        new_records = (records + [record])[-MAX_HISTORY:]
        while True:
            payload = json.dumps({"schema_version": 1, "scans": new_records}, indent=2, ensure_ascii=True)
            if len(payload.encode("utf-8")) + 1 <= MAX_HISTORY_BYTES:
                break
            if len(new_records) <= 1:
                raise ScanError("This scan exceeds the local history size budget.")
            new_records.pop(0)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=folder,
                                         prefix=".history-", delete=False) as fp:
            temporary = Path(fp.name)
            fp.write(payload + "\n")
        if history.is_symlink():
            raise ScanError("Refusing to replace a symlinked history file.")
        os.replace(temporary, history)
        diff["trend"] = [{"recorded_at": r["recorded_at"], **r["counts"]} for r in
                         [r for r in new_records if r["scope"] == scope][-10:]]
        diff["scope"] = scope[:12]
        return diff
    except OSError:
        raise ScanError("Local scan history could not be saved.") from None
    finally:
        try:
            if temporary is not None and temporary.exists():
                temporary.unlink()
            lock.unlink(missing_ok=True)
        except OSError:
            pass


def history_text(records: list[dict]) -> str:
    if not records:
        return "No local scan history yet. Run django-deploylint scan --track."
    rows = ["Django DeployLint — local scan history",
            "UTC timestamp                 High  Medium  Low   Scope"]
    for r in reversed(records):
        c = r["counts"]
        when = "".join(c if c.isprintable() else "?" for c in r["recorded_at"])
        rows.append(f"{when:<29} {c['high']:>4}  {c['medium']:>6}  {c['low']:>3}   {r['scope'][:12]}")
    rows.append("Only identical scopes are compared. History contains findings, not secret values.")
    return "\n".join(rows)
