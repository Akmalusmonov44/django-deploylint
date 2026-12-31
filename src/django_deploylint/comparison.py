"""Compare security-relevant, redacted settings summaries across environments."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .scanner import KEYS, UNKNOWN, Value, Report


def summarize_settings(state: dict[str, Value]) -> dict[str, dict[str, str]]:
    """Never serialize a source value. Emit only fixed labels, counts or HSTS seconds."""
    result = {}
    boolean_keys = {"DEBUG", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE", "SECURE_SSL_REDIRECT",
                    "CORS_ALLOW_ALL_ORIGINS", "CORS_ORIGIN_ALLOW_ALL", "CORS_ALLOW_CREDENTIALS"}
    for key in sorted(KEYS):
        entry = state.get(key)
        if entry is None:
            result[key] = {"state": "unassigned", "summary": "Not established by the selected source"}
            continue
        value = entry.value
        if value is UNKNOWN:
            result[key] = {"state": "unresolved", "summary": "Dynamic or imported; verify at runtime"}
            continue
        origin = "default" if entry.where.origin == "default" else "source"
        summary = "Statically assigned (value withheld)"
        if key in boolean_keys:
            if isinstance(value, bool):
                summary = "Enabled" if value else "Disabled"
            elif key == "DEBUG":
                summary = "Truthy (non-boolean)" if bool(value) else "Falsy (non-boolean)"
            else:
                summary = "Non-boolean; verify expected type"
        elif key == "SECURE_HSTS_SECONDS":
            # Exact values are not required for the comparison; bucket durations so
            # unusual dynamically injected integers cannot leak source data.
            if type(value) is int:
                summary = ("Disabled or invalid" if value <= 0 else
                           "Enabled (under one day)" if value < 86400 else
                           "Enabled (one day to under one year)" if value < 31536000 else
                           "Enabled (one year or more)")
        elif key == "ALLOWED_HOSTS" and isinstance(value, (list, tuple)):
            summary = "Wildcard present" if "*" in value else ("Explicit host list" if value else "Empty list")
        elif key == "SECRET_KEY":
            summary = "Empty" if value == "" else "Literal source string (redacted)" if isinstance(value, str) else "Assigned (redacted)"
        elif key == "SECRET_KEY_FALLBACKS" and isinstance(value, (list, tuple)):
            summary = "Fallback keys configured (redacted)" if value else "No fallback keys"
        elif key == "MIDDLEWARE" and (isinstance(value, (list, tuple)) or value is None):
            items = value or []
            security = "present" if "django.middleware.security.SecurityMiddleware" in items else "absent"
            csrf = "present" if "django.middleware.csrf.CsrfViewMiddleware" in items else "absent"
            summary = f"SecurityMiddleware {security}; CSRF middleware {csrf}"
        elif key == "REST_FRAMEWORK" and isinstance(value, dict):
            perms = value.get("DEFAULT_PERMISSION_CLASSES", UNKNOWN)
            if isinstance(perms, (list, tuple)):
                summary = ("Global permission list is empty or AllowAny" if not perms or
                           all(p == "rest_framework.permissions.AllowAny" for p in perms) else
                           "Global permission classes configured (names withheld)")
            elif perms is UNKNOWN:
                summary = "Global permission policy omitted; review DRF defaults"
        elif key == "INSTALLED_APPS" and isinstance(value, (list, tuple)):
            summary = "DRF installed" if "rest_framework" in value else "DRF not explicitly listed"
        elif key == "DATABASES":
            summary = "Database configuration assigned (credentials and values withheld)"
        result[key] = {"state": origin, "summary": summary}
    return result


def compare_reports(dev: Report, prod: Report) -> dict:
    rows = []
    for key in sorted(set(dev.settings_summary) | set(prod.settings_summary)):
        left = dev.settings_summary.get(key, {"state": "unassigned", "summary": "Not established"})
        right = prod.settings_summary.get(key, {"state": "unassigned", "summary": "Not established"})
        uncertain = any(x["state"] in {"unresolved", "unassigned"} for x in (left, right))
        rows.append({"setting": key, "development": left, "production": right,
                     "status": "unresolved" if uncertain else "different" if left != right else "same-summary"})
    dc = Counter(f.rule for f in dev.findings)
    pc = Counter(f.rule for f in prod.findings)
    rules = [{"rule": rule, "development": dc[rule], "production": pc[rule],
              "delta": pc[rule] - dc[rule]} for rule in sorted(dc.keys() | pc.keys())]
    return {"schema_version": 1, "kind": "environment-comparison",
            "development": dev.as_dict(), "production": prod.as_dict(),
            "settings": rows, "rule_counts": rules,
            "notes": ["Independent static configuration scans; application/Docker/Git checks are excluded.",
                      "Matching summaries are not proof that the settings are identical. Values such as hostnames and secrets are deliberately withheld.",
                      "Development warnings may be expected. Review production findings and unresolved settings."]}


def compare(root: Path, dev: list[str], prod: list[str], defaults: bool = True) -> tuple[dict, Report]:
    from .scanner import scan
    d = scan(root, dev, defaults=defaults, project=False, git=False)
    p = scan(root, prod, defaults=defaults, project=False, git=False)
    return compare_reports(d, p), p


def comparison_text(data: dict) -> str:
    def safe(s):
        return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in s)
    rows = ["Django DeployLint — environment comparison",
            "Development: " + " -> ".join(map(safe, data["development"]["files"])),
            "Production: " + " -> ".join(map(safe, data["production"]["files"])),
            "Different or uncertain settings:"]
    for row in data["settings"]:
        if row["status"] == "same-summary":
            continue
        a, b = row["development"], row["production"]
        rows.append(f"  {row['setting']} [{row['status']}]: DEV {a['summary']} ({a['state']}) -> PROD {b['summary']} ({b['state']})")
    rows.append("Rule findings (development -> production):")
    rows.extend(f"  {r['rule']}: {r['development']} -> {r['production']} ({r['delta']:+d})" for r in data["rule_counts"])
    rows.extend("Note: " + n for n in data["notes"])
    return "\n".join(rows)
