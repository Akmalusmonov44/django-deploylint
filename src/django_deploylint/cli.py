"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import webbrowser

from . import __version__
from .report import render_html
from .scanner import LEVELS, RULE_IDS, ScanError, scan


def safe_text(value: str) -> str:
    # Prevent terminal control sequences and invisible formatting from filenames.
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def render_text(report) -> str:
    out = ["Django DeployLint — deployment source review",
           "Layers: " + " -> ".join(map(safe_text, report.files))]
    for f in report.findings:
        where = f"{f.path}:{f.line}" if f.line is not None else f.path
        source = f" ({f.origin})" if f.origin != "source" else ""
        out.extend([f"[{f.severity.upper()}] {f.rule} {safe_text(where)}{source}: {f.message}",
                    f"  Fix: {f.remediation}"])
    out.extend([f"Findings: {len(report.findings)}",
                f"Additional source files reviewed: {report.scanned_source_files}",
                "Assumed defaults: " + (", ".join(report.defaulted) or "none"),
                "Unresolved settings: " + (", ".join(report.unresolved) or "none"),
                "Coverage: " + ("source scan completed" if report.complete else "partial scan")])
    out.extend(f"Note: {safe_text(note)}" for note in report.notes)
    return "\n".join(out)


def save_report(output: str, destination: str | None) -> Path:
    """Write a new report, avoiding races and preserving previous default reports."""
    if destination is not None:
        path = Path(destination).absolute()
        with path.open("x", encoding="utf-8", newline="\n") as fp:
            fp.write(output + "\n")
        return path

    # Only automatically generated names can be advanced. Explicit output
    # paths always preserve the earlier no-overwrite behavior.
    for number in range(1, 10001):
        name = "deploylint-report.html" if number == 1 else f"deploylint-report-{number}.html"
        path = Path(name).absolute()
        try:
            with path.open("x", encoding="utf-8", newline="\n") as fp:
                fp.write(output + "\n")
            return path
        except FileExistsError:
            continue
    raise FileExistsError("All automatically generated report names are in use.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="django-deploylint", description="Offline Django deployment source linting.")
    parser.add_argument("--version", action="version", version=__version__)
    subs = parser.add_subparsers(dest="command", required=True)
    cmd = subs.add_parser("scan", help="Discover settings or scan explicitly selected deployment layers.")
    cmd.add_argument("--root", default=".", help="Project root (default: current directory).")
    cmd.add_argument("--settings", action="append", metavar="FILE",
                     help="Settings path within root; repeat in base-to-deployment order. Omit for discovery.")
    cmd.add_argument("--format", choices=["text", "json", "html"], default="text")
    cmd.add_argument("--html", action="store_true", help="Shortcut for --format html.")
    cmd.add_argument("--output", metavar="FILE", help="Write report to a NEW file (no overwrite). Default HTML reports use numbered filenames if needed.")
    cmd.add_argument("--open", action="store_true", dest="open_report",
                     help="Open a generated HTML report in the default browser (requires --html or --format html).")
    cmd.add_argument("--fail-on", choices=["low", "medium", "high", "never"], default="high")
    cmd.add_argument("--ignore", action="append", default=[], metavar="RULE",
                     choices=RULE_IDS, help="Suppress a rule; repeat as needed.")
    cmd.add_argument("--no-git", action="store_true", help="Skip tracked-file checks.")
    cmd.add_argument("--no-defaults", action="store_true", help="Do not assume documented Django core defaults.")
    cmd.add_argument("--settings-only", action="store_true", help="Skip application-source checks (Git checks remain enabled unless --no-git).")
    args = parser.parse_args(argv)
    fmt = "html" if args.html else args.format
    if args.open_report and fmt != "html":
        cmd.error("--open requires --html or --format html")
    try:
        report = scan(Path(args.root), args.settings, git=not args.no_git,
                      defaults=not args.no_defaults, project=not args.settings_only)
    except ScanError as exc:
        print(f"Scan error: {safe_text(str(exc))}", file=sys.stderr)
        return 2
    suppressed = set(args.ignore)
    report.findings = [f for f in report.findings if f.rule not in suppressed]
    if suppressed:
        report.notes.append("Suppressed rules: " + ", ".join(sorted(suppressed)))
    if fmt == "json":
        output = json.dumps({"schema_version": 2, **report.as_dict()}, indent=2)
    elif fmt == "html":
        output = render_html(report)
    else:
        output = render_text(report)
    if args.output is not None or fmt == "html":
        try:
            path = save_report(output, args.output)
        except (OSError, ValueError):
            print("Report could not be written. Choose a new filename in an existing writable directory.", file=sys.stderr)
            return 2
        print(f"Report saved: {safe_text(str(path))} ({len(report.findings)} findings)")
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
    if not report.complete:
        return 2
    return int(args.fail_on != "never" and any(LEVELS[f.severity] >= LEVELS[args.fail_on]
                                                for f in report.findings))
