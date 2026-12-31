"""Static Django REST Framework review hints; never imports DRF."""
from __future__ import annotations

import ast
from .scanner import Finding, Value, UNKNOWN


def drf_settings_findings(state: dict[str, Value], last_path: str, defaults: bool) -> list[Finding]:
    config = state.get("REST_FRAMEWORK")
    installed = state.get("INSTALLED_APPS")
    active = bool(config) or (installed is not None and isinstance(installed.value, (list, tuple)) and
                              "rest_framework" in installed.value)
    if not active:
        return []
    if config is not None and not isinstance(config.value, dict):
        return []  # dynamic or invalid config: do not assume default
    settings = config.value if config is not None else {}
    where = config.where if config is not None else None
    out = []

    def flag(rule, message, fix, severity="medium", assumed=False):
        if assumed:
            message = "DRF documented default assumed: " + message
        out.append(Finding(rule, severity, where.path if where else last_path,
                           where.line if where and not assumed else None, message, fix,
                           "default" if assumed else "drf"))

    permissions = settings.get("DEFAULT_PERMISSION_CLASSES", UNKNOWN)
    if isinstance(permissions, (list, tuple)) and (not permissions or all(p == "rest_framework.permissions.AllowAny" for p in permissions)):
        flag("DDL034", "Global DRF permissions allow anonymous access.",
             "Review intended public endpoints and use explicit least-privilege permissions.")
    elif permissions is UNKNOWN and defaults:
        flag("DDL034", "Global DRF permission policy defaults to AllowAny.",
             "Review intended public endpoints and use explicit least-privilege permissions.", assumed=True)
    for key, rule, label, fix, severity in [
        ("DEFAULT_AUTHENTICATION_CLASSES", "DDL037", "authentication", "Verify the trusted authentication design.", "medium"),
        ("DEFAULT_THROTTLE_CLASSES", "DDL038", "throttling", "Review rate limits and upstream abuse protection.", "low"),
    ]:
        val = settings.get(key, UNKNOWN)
        if isinstance(val, (list, tuple)) and not val:
            flag(rule, f"Global DRF {label} classes are explicitly empty.", fix, severity)
    return out


def drf_python_findings(tree: ast.Module, label: str, resolved) -> list[Finding]:
    out: set[Finding] = set()

    def flag(rule, line, message, fix, severity="medium"):
        out.add(Finding(rule, severity, label, line, message, fix, "drf"))

    def assign(node):
        if isinstance(node, ast.Assign):
            return [t.id for t in node.targets if isinstance(t, ast.Name)], node.value
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            return [node.target.id], node.value
        return [], None

    def review(name, val, line):
        if not isinstance(val, (ast.List, ast.Tuple)):
            return
        if name == "permission_classes" and (not val.elts or all(resolved(x) == "rest_framework.permissions.AllowAny" for x in val.elts)):
            flag("DDL035", line, "Explicit DRF view permissions allow anonymous access.",
                 "Verify the route is intentionally public or apply appropriate permissions.")
        elif name == "authentication_classes" and not val.elts:
            flag("DDL037", line, "DRF authentication classes are explicitly empty.",
                 "Verify the endpoint uses a suitable trusted authentication design.")
        elif name == "throttle_classes" and not val.elts:
            flag("DDL038", line, "DRF throttle classes are explicitly empty.",
                 "Review request rate limiting for this endpoint.", "low")

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            bases = [resolved(x) for x in node.bases]
            view = any(b.startswith(("rest_framework.views.", "rest_framework.generics.", "rest_framework.viewsets.")) for b in bases)
            model_serializer = any(b in {"rest_framework.serializers.ModelSerializer", "rest_framework.serializers.HyperlinkedModelSerializer"} for b in bases)
            if view:
                for stmt in node.body:
                    names, val = assign(stmt)
                    for name in names:
                        review(name, val, stmt.lineno)
            if model_serializer:
                for meta in node.body:
                    if not isinstance(meta, ast.ClassDef) or meta.name != "Meta":
                        continue
                    for stmt in meta.body:
                        names, val = assign(stmt)
                        if ("fields" in names and isinstance(val, ast.Constant) and val.value == "__all__") or "exclude" in names:
                            flag("DDL036", stmt.lineno, "ModelSerializer exposes all fields or uses an exclusion list.",
                                 "Prefer an explicit allowlist of fields intended for the API.")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call):
                    name = resolved(dec.func)
                    if name.startswith("rest_framework.decorators.") and dec.args:
                        review(name.rsplit(".", 1)[-1], dec.args[0], dec.lineno)
    return sorted(out, key=lambda f: (f.line or 0, f.rule, f.message))
