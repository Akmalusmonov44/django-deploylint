"""Self-contained, offline HTML reports. All project-controlled strings are escaped."""
from __future__ import annotations

from html import escape

from . import __version__
from .scanner import Report


def render_html(report: Report) -> str:
    def e(value: object) -> str:
        return escape(str(value), quote=True)

    counts = {level: sum(f.severity == level for f in report.findings) for level in ("high", "medium", "low")}
    rows = []
    for finding in report.findings:
        location = finding.path + (f":{finding.line}" if finding.line is not None else "")
        rows.append(f'''<article class="finding" data-severity="{e(finding.severity)}">
          <div class="findinghead"><span class="pill {e(finding.severity)}">{e(finding.severity.upper())}</span>
          <span class="rule">{e(finding.rule)}</span><span class="origin">{e(finding.origin)}</span></div>
          <h3>{e(finding.message)}</h3><code>{e(location)}</code>
          <details open><summary>Recommended action</summary><p>{e(finding.remediation)}</p></details>
        </article>''')
    layers = "".join(f"<li><code>{e(path)}</code></li>" for path in report.files)
    notes = "".join(f"<li>{e(note)}</li>" for note in report.notes)
    unresolved = "".join(f"<li><code>{e(key)}</code></li>" for key in report.unresolved) or "<li>None tracked by this scanner.</li>"
    defaulted = "".join(f"<li><code>{e(key)}</code></li>" for key in report.defaulted) or "<li>None.</li>"
    cards = "".join(f'<div class="metric {level}"><span>{level.capitalize()}</span><strong>{counts[level]}</strong></div>'
                    for level in ("high", "medium", "low"))
    status = "Source scan completed" if report.complete else "Partial scan — review coverage notes"
    findings = "\n".join(rows)
    empty = "No selected checks triggered. This is not a security certification." if not rows else "No findings match this filter."
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Django DeployLint — Security review</title>
<style>
:root {{--bg:#f1f5f3;--ink:#172c26;--muted:#5c7068;--line:#dce7df;--paper:#fff;--green:#176548}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,sans-serif}}
header{{background:#103c2d;color:white;padding:23px max(24px,calc((100% - 1080px)/2));border-bottom:4px solid #5ad4a0}}
.brand{{font-size:21px;font-weight:750;letter-spacing:-.5px;white-space:nowrap}} .version{{color:#b8ead7;font-size:13px;margin-left:12px}}
main{{max-width:1128px;margin:auto;padding:32px 24px 48px}} .eyebrow{{font-size:12px;text-transform:uppercase;letter-spacing:1px;color:var(--green);font-weight:750}}
h1{{font-size:clamp(29px,4vw,42px);line-height:1.1;margin:7px 0 12px;letter-spacing:-1.3px}} h2{{font-size:20px;margin:0 0 14px}} p{{margin:8px 0}}
.intro{{display:flex;justify-content:space-between;gap:14px;align-items:start;flex-wrap:wrap}} .status{{background:#deeee4;color:#22543a;padding:8px 13px;border-radius:8px;font-weight:650;font-size:13px}}
.status.partial{{background:#fff1d6;color:#874c00}} .muted{{color:var(--muted)}} .metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:13px;margin:24px 0}}
.metric{{background:var(--paper);border:1px solid var(--line);border-top:4px solid #397d61;border-radius:12px;padding:15px 18px;display:flex;flex-direction:column}}
.metric span{{font-size:13px;font-weight:650;color:var(--muted)}} .metric strong{{font-size:35px;line-height:1.1;margin-top:7px;font-variant-numeric:tabular-nums}}
.metric.high{{border-top-color:#bf4542}} .metric.medium{{border-top-color:#d18c20}} .metric.low{{border-top-color:#5589ac}}
.grid{{display:grid;grid-template-columns:minmax(0,2fr) minmax(230px,1fr);gap:18px;align-items:start}}
.panel{{background:var(--paper);border:1px solid var(--line);border-radius:13px;padding:20px;margin-bottom:16px;min-width:0}}
.controls{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px;align-items:end}} label{{font-size:12px;color:var(--muted);font-weight:700;display:flex;flex-direction:column;gap:5px}}
input,select{{font:inherit;color:var(--ink);background:white;border:1px solid #a9bbb0;padding:9px;border-radius:7px;max-width:100%}} input:focus,select:focus{{outline:2px solid #38845f;outline-offset:2px}}
.finding{{border:1px solid var(--line);border-radius:9px;padding:15px;margin:10px 0;overflow-wrap:anywhere}} .findinghead{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.pill{{font-size:11px;font-weight:800;border-radius:5px;padding:3px 8px}} .pill.high{{background:#fce7e5;color:#992c28}} .pill.medium{{background:#fff0cf;color:#805100}} .pill.low{{background:#e1eef7;color:#225978}}
.rule{{font:600 12px ui-monospace,monospace;color:#50685c}} .origin{{font-size:12px;color:var(--muted);margin-left:auto}}
h3{{font-size:16px;line-height:1.4;margin:10px 0 4px}} code{{font-family:ui-monospace,Consolas,monospace;font-size:12px;overflow-wrap:anywhere}}
details{{margin-top:12px;border-top:1px solid var(--line);padding-top:8px}} summary{{cursor:pointer;color:var(--green);font-size:13px;font-weight:700}} details p{{font-size:14px}}
ul{{padding-left:19px;margin:0}} li{{margin:5px 0;overflow-wrap:anywhere}} .note{{font-size:13px;color:var(--muted)}}
[hidden]{{display:none!important}} footer{{color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:15px;margin-top:16px}}
@media(max-width:760px){{.grid{{grid-template-columns:1fr}}.metrics{{grid-template-columns:1fr 1fr}}main{{padding:24px 14px}}.panel{{padding:15px}}}}
@media print{{header{{background:white;color:black;border-bottom:1px solid #aaa}} .version{{color:#555}} .controls{{display:none}} .grid{{display:block}} .finding{{break-inside:avoid}}}}
</style></head>
<body><header><span class="brand">◆ Django DeployLint</span><span class="version">v{e(__version__)}</span></header>
<main><div class="intro"><div><div class="eyebrow">Deployment source analysis</div><h1>Security review</h1>
<p class="muted">{len(report.files)} settings layer(s) · {report.scanned_source_files} additional source file(s) reviewed</p></div>
<div class="status {'partial' if not report.complete else ''}">{e(status)}</div></div>
<div class="metrics"><div class="metric"><span>Total findings</span><strong>{len(report.findings)}</strong></div>{cards}</div>
<div class="grid"><section class="panel"><h2>Findings</h2>
<div class="controls"><label>Severity<select id="severity"><option value="all">All severities</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label>
<label style="flex:1;min-width:160px">Search findings<input id="search" type="search" placeholder="Rule, path or message" autocomplete="off"></label></div>
<p class="muted note" id="result-count" aria-live="polite">{len(report.findings)} shown</p>
<div id="findings">{findings}</div><p id="empty" {'hidden' if rows else ''}>{e(empty)}</p></section>
<aside><section class="panel"><h2>Settings layers</h2><ul>{layers}</ul></section>
<section class="panel"><h2>Unresolved settings ({len(report.unresolved)})</h2><p class="note">These are dynamic, inherited, or not covered by the default model.</p><ul>{unresolved}</ul></section>
<section class="panel"><h2>Assumed defaults ({len(report.defaulted)})</h2><ul>{defaulted}</ul></section>
<section class="panel"><h2>Coverage notes</h2><ul class="note">{notes}</ul></section></aside></div>
<footer>Offline report · Source patterns are review prompts, not proof of vulnerabilities. Verify effective settings before deploying.</footer></main>
<script>
const severity = document.getElementById("severity"), search = document.getElementById("search");
const items = Array.from(document.querySelectorAll(".finding"));
function filter() {{
  const query = search.value.trim().toLowerCase();
  let shown = 0;
  for (const item of items) {{
    const match = (severity.value === "all" || severity.value === item.dataset.severity) && item.textContent.toLowerCase().includes(query);
    item.hidden = !match;
    if (match) shown++;
  }}
  document.getElementById("result-count").textContent = shown + " of " + items.length + " shown";
  document.getElementById("empty").hidden = shown !== 0;
}}
severity.addEventListener("change", filter); search.addEventListener("input", filter);
</script></body></html>'''
