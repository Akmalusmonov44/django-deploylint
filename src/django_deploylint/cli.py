"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import webbrowser

from . import __version__
from .comparison import compare, comparison_text
from .history import history_text, read_history, scope_id, track
from .report import render_comparison, render_html
from .rules import RULES, category, explanation
from .scanner import LEVELS, RULE_IDS, ScanError, scan


def safe_text(value: str) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def render_text(report) -> str:
    out = ["Django DeployLint — deployment source review",
           "Layers: " + " -> ".join(map(safe_text, report.files))]
    statuses = report.history.get("statuses", []) if report.history else []
    for i, f in enumerate(report.findings):
        where = f"{f.path}:{f.line}" if f.line is not None else f.path
        source = f" ({f.origin})" if f.origin != "source" else ""
        status = f" [{statuses[i].upper()}]" if i < len(statuses) else ""
        out.extend([f"[{f.severity.upper()}] {f.rule}{status} {safe_text(where)}{source}: {f.message}",
                    f"  Why: {explanation(f.rule)}", f"  Fix: {f.remediation}"])
    out.extend([f"Findings: {len(report.findings)}",
                f"Additional source files reviewed: {report.scanned_source_files}",
                "Assumed defaults: " + (", ".join(report.defaulted) or "none"),
                "Unresolved settings: " + (", ".join(report.unresolved) or "none"),
                "Coverage: " + ("source scan completed" if report.complete else "partial scan")])
    if report.history:
        h = report.history
        if h["has_baseline"]:
            out.append(f"History: {h['new']} new, {h['persistent']} persistent, {h['no_longer_detected']} no longer detected (same scope)")
        else:
            out.append("History: first comparable baseline saved.")
    out.extend(f"Note: {safe_text(note)}" for note in report.notes)
    return "\n".join(out)


def save_report(output: str, destination: str | None, prefix: str = "deploylint-report") -> Path:
    """Write a new report without overwriting explicit or automatic destinations."""
    if destination is not None:
        path = Path(destination).absolute()
        with path.open("x", encoding="utf-8", newline="\n") as fp:
            fp.write(output + "\n")
        return path
    for number in range(1, 10001):
        name = f"{prefix}.html" if number == 1 else f"{prefix}-{number}.html"
        path = Path(name).absolute()
        try:
            with path.open("x", encoding="utf-8", newline="\n") as fp:
                fp.write(output + "\n")
            return path
        except FileExistsError:
            continue
    raise FileExistsError("All automatically generated report names are in use.")


def output_options(cmd):
    cmd.add_argument("--format", choices=["text", "json", "html"], default="text")
    cmd.add_argument("--html", action="store_true", help="Shortcut for --format html.")
    cmd.add_argument("--output", metavar="FILE", help="Write to a NEW file (no overwrite). Default HTML reports use numbered filenames.")
    cmd.add_argument("--open", action="store_true", dest="open_report",
                     help="Open HTML in the default browser (requires --html or --format html).")
    cmd.add_argument("--fail-on", choices=["low", "medium", "high", "never"], default="high")


def emit(output, fmt, args, total, prefix="deploylint-report") -> int:
    if args.output is not None or fmt == "html":
        try:
            path = save_report(output, args.output, prefix=prefix)
        except (OSError, ValueError):
            print("Report could not be written. Choose a new filename in an existing writable directory.", file=sys.stderr)
            return 2
        print(f"Report saved: {safe_text(str(path))} ({total} findings)")
        if fmt == "html":
            uri = path.as_uri()
            print(f"Open HTML report: {uri}")
            if args.open_report:
                try:
                    opened = webbrowser.open(uri, new=2)
                except (webbrowser.Error, OSError):
                    opened = False
                if not opened:
                    print("Could not launch the browser. Copy the HTML report link above into your browser.", file=sys.stderr)
    else:
        print(output)
    return 0


def threshold(report, level):
    if not report.complete:
        return 2
    return int(level != "never" and any(LEVELS[f.severity] >= LEVELS[level] for f in report.findings))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="django-deploylint", description="Offline Django deployment source linting.")
    parser.add_argument("--version", action="version", version=__version__)
    subs = parser.add_subparsers(dest="command", required=True)
    cmd = subs.add_parser("scan", help="Discover settings and review deployment, source, DRF and Docker patterns.")
    cmd.add_argument("--root", default=".", help="Project root (default: current directory).")
    cmd.add_argument("--settings", action="append", metavar="FILE", help="Settings path within root; repeat in base-to-deployment order. Omit for discovery.")
    output_options(cmd)
    cmd.add_argument("--ignore", action="append", default=[], metavar="RULE", choices=RULE_IDS)
    cmd.add_argument("--no-git", action="store_true", help="Skip tracked-file checks.")
    cmd.add_argument("--no-defaults", action="store_true", help="Do not assume documented core or DRF defaults.")
    cmd.add_argument("--settings-only", action="store_true", help="Skip application, template and container source checks.")
    cmd.add_argument("--track", action="store_true", help="Save findings locally and compare with the last complete scan of the same scope.")

    cmp = subs.add_parser("compare", help="Compare redacted security summaries of independent development and production settings.")
    cmp.add_argument("--root", default=".")
    cmp.add_argument("--dev", action="append", required=True, metavar="FILE", help="Development settings; repeat for ordered layers.")
    cmp.add_argument("--prod", action="append", required=True, metavar="FILE", help="Production settings; repeat for ordered layers.")
    cmp.add_argument("--no-defaults", action="store_true")
    output_options(cmp)

    hist = subs.add_parser("history", help="List opt-in local scan records (no source values).")
    hist.add_argument("--root", default=".")
    hist.add_argument("--format", choices=["text", "json"], default="text")
    hist.add_argument("--limit", type=int, default=10)
    explain = subs.add_parser("explain", help="Explain a specific security rule or list all rules.")
    explain.add_argument("rule", nargs="?", choices=RULE_IDS)
    args = parser.parse_args(argv)

    if args.command == "explain":
        for rule in ([args.rule] if args.rule else RULE_IDS):
            print(f"{rule} | {category(rule)}\n  {explanation(rule)}")
        return 0
    if args.command == "history":
        if not 1 <= args.limit <= 30:
            hist.error("--limit must be between 1 and 30")
        try:
            records = read_history(Path(args.root))[-args.limit:]
        except ScanError as exc:
            print(f"History error: {safe_text(str(exc))}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps({"schema_version": 1, "scans": records}, indent=2))
        else:
            print(history_text(records))
        return 0

    fmt = "html" if args.html else args.format
    if args.open_report and fmt != "html":
        (cmp if args.command == "compare" else cmd).error("--open requires --html or --format html")
    try:
        if args.command == "compare":
            data, production = compare(Path(args.root), args.dev, args.prod, defaults=not args.no_defaults)
            output = json.dumps(data, indent=2) if fmt == "json" else render_comparison(data) if fmt == "html" else comparison_text(data)
            return emit(output, fmt, args, len(production.findings), "deploylint-compare") or threshold(production, args.fail_on)
        report = scan(Path(args.root), args.settings, git=not args.no_git,
                      defaults=not args.no_defaults, project=not args.settings_only)
    except ScanError as exc:
        print(f"Scan error: {safe_text(str(exc))}", file=sys.stderr)
        return 2

    suppressed = set(args.ignore)
    report.findings = [f for f in report.findings if f.rule not in suppressed]
    if suppressed:
        report.notes.append("Suppressed rules: " + ", ".join(sorted(suppressed)))
    track_error = False
    if args.track:
        try:
            scope = scope_id(report, defaults=not args.no_defaults, project=not args.settings_only,
                             git=not args.no_git, ignored=args.ignore)
            report.history = track(Path(args.root), report, scope)
            report.notes.append("Opt-in local history saved to .deploylint/history.json. Ignore .deploylint/ in Git; it contains paths, not configuration values.")
            report.notes.append("No longer detected is not proof of remediation. Only complete scans with the same scope and scanner version are compared.")
        except ScanError as exc:
            report.notes.append("History not saved: " + str(exc))
            track_error = True

    if fmt == "json":
        output = json.dumps({"schema_version": 2, **report.as_dict()}, indent=2)
    elif fmt == "html":
        output = render_html(report)
    else:
        output = render_text(report)
    write_status = emit(output, fmt, args, len(report.findings))
    return write_status or (2 if track_error else threshold(report, args.fail_on))
