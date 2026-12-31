"""Bounded, non-executing Docker source checks.

Dockerfiles and simple Compose declarations only. This deliberately is not a
Compose/YAML interpreter: anchors, merges, and dynamic values may be unresolved.
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

from .scanner import Finding, MAX_BYTES

COMPOSE_NAMES = {"compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml"}
SECRET_NAME = re.compile(r"(?:^|_)(?:PASSWORD|PASSWD|SECRET|TOKEN|API_KEY|PRIVATE_KEY|ACCESS_KEY)(?:_|$)", re.I)


def is_dockerfile(path: Path) -> bool:
    name = path.name.lower()
    return name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile")


def is_compose(path: Path) -> bool:
    name = path.name.lower()
    return (name in COMPOSE_NAMES or (name.startswith(("compose.", "docker-compose.")) and
                                     path.suffix.lower() in {".yaml", ".yml"}))


def is_container_file(path: Path) -> bool:
    return is_dockerfile(path) or is_compose(path)


def logical_lines(text: str):
    """Yield Dockerfile continuation groups with their original line number."""
    pending, start = "", 1
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not pending:
            start = i
        pending += (" " if pending else "") + stripped.rstrip("\\").rstrip()
        if stripped.endswith("\\"):
            continue
        yield start, pending
        pending = ""
    if pending:
        yield start, pending


def container_findings(path: Path, label: str, text: str) -> list[Finding]:
    findings = []

    def flag(rule, line, message, remediation, severity="medium"):
        findings.append(Finding(rule, severity, label, line, message, remediation, "docker"))

    if is_dockerfile(path):
        stage = False
        user = None
        stage_line = None
        aliases = set()
        broad_copy = None
        for line, instruction in logical_lines(text):
            parts = instruction.split(None, 1)
            cmd, raw = parts[0], parts[1] if len(parts) == 2 else ""
            cmd = cmd.upper()
            if cmd == "FROM":
                try:
                    parts = [p for p in shlex.split(raw) if not p.startswith("--")]
                except ValueError:
                    continue
                if not parts:
                    continue
                image = parts[0]
                stage, stage_line, user = True, line, None
                # Registry ports are not image tags; look only at the final path segment.
                if (image.lower() != "scratch" and image.lower() not in aliases and "$" not in image
                    and "@" not in image and (":" not in image.rsplit("/", 1)[-1] or image.lower().endswith(":latest"))):
                    flag("DDL026", line, "Base image has an implicit or latest tag.",
                         "Use a maintained explicit image version or digest and plan updates.", "low")
                if len(parts) >= 3 and parts[-2].lower() == "as":
                    aliases.add(parts[-1].lower())
            elif cmd == "USER" and stage:
                user = raw.strip()
                stage_line = line
            elif cmd in {"ENV", "ARG"}:
                # Check variable names without including their values in output.
                try:
                    parts = shlex.split(raw)
                except ValueError:
                    continue
                keys = [p.split("=", 1)[0] for p in parts if "=" in p]
                if parts and (not keys or "=" not in parts[0]):
                    keys.append(parts[0])
                if any(SECRET_NAME.search(k) for k in keys):
                    flag("DDL028", line, "A Docker build argument or environment name looks sensitive.",
                         "Review secret use; prefer build secret mounts or protected runtime secrets.")
            elif cmd in {"COPY", "ADD"}:
                tokens = raw.split()
                if len(tokens) >= 2 and tokens[0] == ".":
                    broad_copy = line
        if stage and (user is None or user.split(":", 1)[0].lower() in {"root", "0"}):
            flag("DDL027", stage_line, "Final Dockerfile stage has no explicit non-root USER.",
                 "Verify inherited/runtime user and configure a non-root service user when appropriate.")
        if broad_copy and not ((path.parent / ".dockerignore").is_file() or
                               (path.parent / (path.name + ".dockerignore")).is_file()):
            flag("DDL029", broad_copy, "Broad build-context copy without a nearby .dockerignore.",
                 "Review build context and exclude sensitive or generated files.", "low")
    else:
        # Only direct literal line patterns. Comments and interpolated values
        # are excluded where possible; no YAML loading or variable expansion.
        for line, raw in enumerate(text.splitlines(), 1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if re.match(r"^privileged\s*:\s*(?:true|yes|on)\s*(?:#.*)?$", stripped, re.I):
                flag("DDL030", line, "A Compose declaration enables privileged mode.",
                     "Remove unnecessary privileges and review required capabilities.", "high")
            if (stripped.startswith("-") or re.match(r"^source\s*:", stripped)) and re.search(r"(?:^|[\s'\"=:/])(?:/var/run/docker\.sock|/run/docker\.sock)(?:[:'\"\s]|$)", stripped):
                flag("DDL031", line, "A Compose declaration mounts a Docker socket.",
                     "Remove or tightly restrict daemon socket access.", "high")
            if re.match(r"^network_mode\s*:\s*['\"]?host['\"]?\s*(?:#.*)?$", stripped, re.I):
                flag("DDL032", line, "A Compose declaration uses host networking.",
                     "Prefer isolated networking unless host mode is required.")
            m = re.match(r"^(?:-\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*[:=]\s*(.+)$", stripped)
            if m and SECRET_NAME.search(m.group(1)):
                value = m.group(2).split(" #", 1)[0].strip().strip("'\"")
                if value and value.lower() not in {"null", "~", "true", "false"} and not value.startswith(("$", "!", "*", "&", "{", "[", "|", ">")):
                    flag("DDL033", line, "A Compose declaration contains a literal credential-like value.",
                         "Review whether it is a secret; move sensitive values to protected runtime configuration.")
    return findings
