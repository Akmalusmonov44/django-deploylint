"""Self-contained, escaped HTML dashboards; no network access or external assets."""
from __future__ import annotations

from collections import Counter
from html import escape

from . import __version__
from .rules import category, explanation
from .scanner import Report

STYLE = """
:root{--bg:#f0f4f2;--paper:#fff;--ink:#152c24;--muted:#536d62;--line:#d8e5dc;--green:#176548;--high:#b93c39;--medium:#bf811a;--low:#447ea3}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 system-ui,-apple-system,sans-serif}
header{background:#103c2d;color:white;padding:18px 0;border-bottom:4px solid #66d7a0}header .inner{max-width:1180px;padding:0 24px;margin:auto;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.brand{font-size:20px;font-weight:780;letter-spacing:-.5px}.version{color:#b8ead7;font-size:13px}.headernote{color:#c9e9d8;font-size:12px}
main{max-width:1180px;margin:auto;padding:32px 24px 48px}.intro{display:flex;justify-content:space-between;gap:14px;align-items:start;flex-wrap:wrap}
h1{font-size:clamp(28px,4vw,44px);line-height:1.1;letter-spacing:-1.5px;margin:4px 0 8px}h2{font-size:19px;margin:0 0 14px;letter-spacing:-.3px}h3{font-size:16px;line-height:1.4;margin:9px 0 5px}
p{margin:8px 0}.muted{color:var(--muted)}.small{font-size:12px}.status{background:#deeee4;color:#22543a;border-radius:8px;padding:7px 12px;font-weight:650;font-size:13px}.status.partial{background:#fff1d6;color:#874c00}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0 16px}.metric{background:var(--paper);border:1px solid var(--line);border-top:4px solid #397d61;border-radius:12px;padding:15px 18px;display:flex;flex-direction:column}
.metric span{font-weight:650;color:var(--muted);font-size:13px}.metric strong{font-size:34px;line-height:1.1;margin-top:7px;font-variant-numeric:tabular-nums}.metric.high{border-top-color:var(--high)}.metric.medium{border-top-color:var(--medium)}.metric.low{border-top-color:var(--low)}
.grid{display:grid;grid-template-columns:minmax(0,2.1fr) minmax(255px,1fr);gap:18px;align-items:start}.panel{background:var(--paper);border:1px solid var(--line);padding:19px;border-radius:13px;margin-bottom:16px;min-width:0}
.overview{display:grid;grid-template-columns:1fr 1fr;gap:18px}.chartrow{display:grid;grid-template-columns:minmax(90px,1fr) 2fr 26px;gap:10px;align-items:center;margin:9px 0;font-size:13px}.track{height:9px;background:#e9efeb;display:flex;overflow:hidden;border-radius:6px}.bar{background:#398762;height:9px;border-radius:6px}
.bar.high{background:var(--high)}.bar.medium{background:var(--medium)}.bar.low{background:var(--low)}.trendrow{grid-template-columns:115px 1fr 30px}
.controls{display:flex;gap:9px;flex-wrap:wrap;margin-bottom:12px;align-items:end}.controls label{flex:1;min-width:100px;font-size:12px;color:var(--muted);font-weight:700;display:flex;flex-direction:column;gap:4px}
input,select,button{font:inherit;color:var(--ink);border:1px solid #afc0b5;background:#fff;padding:8px 10px;border-radius:7px;max-width:100%}button{cursor:pointer;font-size:12px;font-weight:650}input:focus,select:focus,button:focus{outline:2px solid #38845f;outline-offset:2px}
.actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:12px}.actions #result-count{margin-right:auto}
.finding{border:1px solid var(--line);border-radius:10px;padding:15px;margin:10px 0;overflow-wrap:anywhere}.findinghead{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pill{font-size:11px;font-weight:800;border-radius:5px;padding:3px 8px}.pill.high{background:#fce7e5;color:#992c28}.pill.medium{background:#fff0cf;color:#805100}.pill.low{background:#e1eef7;color:#225978}
.tag{font-size:11px;font-weight:650;background:#e6f0ea;color:#285e43;padding:3px 7px;border-radius:5px}.tag.new{background:#ffebd1;color:#804a04}.tag.persistent{background:#e7edf1;color:#41586c}
.rule{font:600 12px ui-monospace,monospace;color:#50685c}.origin{font-size:12px;color:var(--muted);margin-left:auto}
code{font-family:ui-monospace,Consolas,monospace;font-size:12px;overflow-wrap:anywhere}details{margin-top:12px;border-top:1px solid var(--line);padding-top:9px}summary{cursor:pointer;color:var(--green);font-size:13px;font-weight:700}details p{font-size:13px}
ul{padding-left:18px;margin:0}li{margin:6px 0;overflow-wrap:anywhere}.note{font-size:12px;color:var(--muted)}
.historymetrics{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.historymetrics div{background:#f1f6f3;border-radius:8px;padding:10px}.historymetrics strong{font-size:22px;display:block}
.tablewrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:10px 8px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}th{color:var(--muted);font-size:12px}td:first-child{font-weight:650}td span{display:block;font-size:11px;color:var(--muted);margin-top:2px}.different{color:#a56b14;font-weight:700}.unresolved{color:#637b8b;font-weight:650}
[hidden]{display:none!important}footer{color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:15px;margin-top:16px}
@media(max-width:780px){.grid,.overview{grid-template-columns:1fr}.metrics{grid-template-columns:1fr 1fr}main{padding:23px 14px}.panel{padding:15px}.headernote{display:none}}
@media print{header{background:white;color:black;border-bottom:1px solid #aaa}.version{color:#555}.controls,.actions button{display:none}.grid,.overview{display:block}.finding{break-inside:avoid}}
"""


def e(value: object) -> str:
    return escape(str(value), quote=True)


def frame(title: str, body: str, script: str = "") -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Django DeployLint — {e(title)}</title><style>{STYLE}</style></head><body>
<header><div class="inner"><div><span class="brand">Django DeployLint</span> <span class="version">v{e(__version__)}</span></div><span class="headernote">Local analysis · no source or secret values uploaded</span></div></header>
<main>{body}<footer>Offline report · Review prompts are not proof of vulnerabilities or security certification. Verify effective deployment settings.</footer></main>
<script>{script}</script></body></html>"""


def items(values, empty="None."):
    return "".join(f"<li>{e(v)}</li>" for v in values) or f"<li>{e(empty)}</li>"


def severity_cards(findings):
    counts = Counter(f.severity for f in findings)
    return '<div class="metrics">' + f'<div class="metric"><span>Total findings</span><strong>{len(findings)}</strong></div>' + "".join(
        f'<div class="metric {level}"><span>{level.capitalize()}</span><strong>{counts[level]}</strong></div>'
        for level in ("high", "medium", "low")) + "</div>"


def category_chart(findings):
    c = Counter(category(f.rule) for f in findings)
    mx = max(c.values(), default=1)
    if not c:
        return '<p class="muted">No findings in the selected checks.</p>'
    return "".join(f'<div class="chartrow"><span>{e(k)}</span><div class="track"><div class="bar" style="width:{100*n/mx:.1f}%"></div></div><strong>{n}</strong></div>'
                   for k, n in sorted(c.items(), key=lambda x: (-x[1], x[0])))


def history_panel(history):
    if not history:
        return '<p class="muted">Run <code>scan --track --html</code> to save a local baseline and compare future complete scans.</p>'
    h = history
    summary = ('<div class="historymetrics">' + "".join(
        f'<div><span class="small">{label}</span><strong>{int(h[key])}</strong></div>'
        for key, label in [("new", "New"), ("persistent", "Persistent"), ("no_longer_detected", "No longer detected")])
        + '</div>') if h["has_baseline"] else '<p class="muted">First complete baseline saved. Repeat with the same options to see changes.</p>'
    trend = h.get("trend", [])
    mx = max((sum(int(r.get(k, 0)) for k in ("high", "medium", "low")) for r in trend), default=1) or 1
    chart = []
    for idx, r in enumerate(trend, 1):
        total = sum(int(r.get(k, 0)) for k in ("high", "medium", "low"))
        segments = "".join(f'<div class="bar {level}" style="width:{100 * int(r.get(level, 0))/mx:.1f}%"></div>'
                           for level in ("high", "medium", "low"))
        # UTC timestamp remains in a native tooltip; compact scan numbers fit mobile.
        chart.append(f'<div class="chartrow trendrow" title="{e(r.get("recorded_at",""))}"><span>Scan {idx} · {e(str(r.get("recorded_at",""))[:10])}</span><div class="track" aria-label="{total} findings">{segments}</div><strong>{total}</strong></div>')
    removed = ""
    if h.get("no_longer_details"):
        removed = '<details><summary>No longer detected — review before treating as fixed</summary><ul>' + "".join(
            f'<li><code>{e(x["rule"])} {e(x["path"])}</code></li>' for x in h["no_longer_details"]) + '</ul></details>'
    return summary + ('<p class="small muted">Comparable scan trend · high / medium / low</p>' + "".join(chart) if chart else "") + removed


SCAN_SCRIPT = """
const severity = document.getElementById("severity"), search = document.getElementById("search");
const cat = document.getElementById("category"), statusFilter = document.getElementById("finding-status"), sorter = document.getElementById("sort");
const container = document.getElementById("findings"), all = Array.from(container.querySelectorAll(".finding"));
const levels = {high: 3, medium: 2, low: 1};
function filter() {
  const query = search.value.trim().toLowerCase();
  let shown = 0;
  const rows = all.slice();
  rows.sort((a,b) => sorter.value === "path" ? a.dataset.path.localeCompare(b.dataset.path) :
    (levels[b.dataset.severity] - levels[a.dataset.severity]) || Number(a.dataset.order) - Number(b.dataset.order));
  for (const item of rows) {
    container.appendChild(item);
    const match = (severity.value === "all" || severity.value === item.dataset.severity) &&
      (cat.value === "all" || cat.value === item.dataset.category) &&
      (statusFilter.value === "all" || statusFilter.value === item.dataset.status) &&
      item.textContent.toLowerCase().includes(query);
    item.hidden = !match;
    if (match) shown++;
  }
  document.getElementById("result-count").textContent = shown + " of " + all.length + " shown";
  document.getElementById("empty").hidden = shown !== 0;
}
for (const control of [severity,cat,statusFilter,sorter]) control.addEventListener("change",filter);
search.addEventListener("input",filter);
document.getElementById("clear").addEventListener("click",()=>{severity.value=cat.value=statusFilter.value="all"; search.value=""; sorter.value="severity"; filter();});
document.getElementById("expand").addEventListener("click",()=>{for(const item of all) if(!item.hidden) item.querySelector("details").open=true;});
document.getElementById("collapse").addEventListener("click",()=>{for(const item of all) item.querySelector("details").open=false;});
"""


def render_html(report: Report) -> str:
    statuses = report.history.get("statuses", []) if report.history else []
    rows = []
    for i, f in enumerate(report.findings):
        location = f.path + (f":{f.line}" if f.line is not None else "")
        cat = category(f.rule)
        change = statuses[i] if i < len(statuses) else "untracked"
        status_tag = f'<span class="tag {e(change)}">{e(change.capitalize())}</span>' if change != "untracked" else ""
        rows.append(f'''<article class="finding" data-severity="{e(f.severity)}" data-category="{e(cat)}" data-status="{e(change)}" data-path="{e(f.path)}" data-order="{i}">
        <div class="findinghead"><span class="pill {e(f.severity)}">{e(f.severity.upper())}</span><span class="rule">{e(f.rule)}</span><span class="tag">{e(cat)}</span>{status_tag}<span class="origin">{e(f.origin)}</span></div>
        <h3>{e(f.message)}</h3><code>{e(location)}</code><p class="muted small">{e(explanation(f.rule))}</p>
        <details open><summary>Recommended action</summary><p>{e(f.remediation)}</p></details></article>''')
    categories = "".join(f'<option value="{e(k)}">{e(k)}</option>' for k in sorted({category(f.rule) for f in report.findings}))
    status_options = "".join(f'<option value="{e(k)}">{e(k.capitalize())}</option>' for k in sorted(set(statuses)))
    scan_status = "Source scan completed" if report.complete else "Partial scan — review coverage notes"
    body = f'''<div class="intro"><div><h1>Security review</h1><p class="muted">{len(report.files)} settings layer(s) · {report.scanned_source_files} additional source file(s) reviewed</p></div><div class="status {'partial' if not report.complete else ''}">{scan_status}</div></div>
    {severity_cards(report.findings)}
    <div class="overview"><section class="panel"><h2>Findings by category</h2>{category_chart(report.findings)}</section><section class="panel"><h2>Scan history</h2>{history_panel(report.history)}</section></div>
    <div class="grid"><section class="panel"><h2>Findings</h2><div class="controls">
    <label>Severity<select id="severity"><option value="all">All severities</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label>
    <label>Category<select id="category"><option value="all">All categories</option>{categories}</select></label>
    <label>History<select id="finding-status"><option value="all">All findings</option>{status_options}</select></label>
    <label>Sort<select id="sort"><option value="severity">Severity</option><option value="path">File path</option></select></label>
    <label style="flex:2;min-width:180px">Search<input type="search" id="search" placeholder="Rule, file or message" autocomplete="off"></label></div>
    <div class="actions"><span class="note" id="result-count" aria-live="polite">{len(rows)} shown</span><button id="clear">Reset filters</button><button id="expand">Expand actions</button><button id="collapse">Collapse actions</button></div>
    <div id="findings">{''.join(rows)}</div><p id="empty" {'hidden' if rows else ''}>{'No findings match this filter.' if rows else 'No selected checks triggered. This is not a security certification.'}</p></section>
    <aside><section class="panel"><h2>Settings layers</h2><ul>{items(report.files)}</ul></section>
    <section class="panel"><h2>Unresolved settings ({len(report.unresolved)})</h2><p class="note">Dynamic or not established by source; verify at runtime.</p><ul>{items(report.unresolved)}</ul></section>
    <section class="panel"><h2>Assumed defaults ({len(report.defaulted)})</h2><ul>{items(report.defaulted)}</ul></section>
    <section class="panel"><h2>Coverage notes</h2><ul class="note">{items(report.notes)}</ul></section></aside></div>'''
    return frame("Security review", body, SCAN_SCRIPT)


COMPARE_SCRIPT = """
const mode = document.getElementById("compare-filter"), query = document.getElementById("compare-search");
const rows = Array.from(document.querySelectorAll("[data-compare-status]"));
function filter() {
 const q=query.value.trim().toLowerCase();
 let shown=0;
 for(const row of rows) {
  const match=(mode.value==="all" || row.dataset.compareStatus===mode.value) && row.textContent.toLowerCase().includes(q);
  row.hidden=!match;if(match)shown++;
 }
 document.getElementById("compare-count").textContent=shown+" of "+rows.length+" settings shown";
}
mode.addEventListener("change",filter);query.addEventListener("input",filter);filter();
"""


def render_comparison(data: dict) -> str:
    rows = data["settings"]
    table = []
    for r in rows:
        a, b = r["development"], r["production"]
        stat = r["status"]
        table.append(f'<tr data-compare-status="{e(stat)}"><td><code>{e(r["setting"])}</code></td><td>{e(a["summary"])}<span>{e(a["state"])}</span></td><td>{e(b["summary"])}<span>{e(b["state"])}</span></td><td class="{e(stat)}">{e(stat.replace("-"," "))}</td></tr>')
    found = data["rule_counts"]
    rule_rows = "".join(f'<tr><td>{e(r["rule"])}</td><td>{r["development"]}</td><td>{r["production"]}</td><td>{r["delta"]:+d}</td></tr>' for r in found)
    dev, prod = data["development"], data["production"]
    different = sum(r["status"] == "different" for r in rows)
    unknown = sum(r["status"] == "unresolved" for r in rows)
    body = f'''<div class="intro"><div><h1>Environment comparison</h1><p class="muted">Independent source analysis · values redacted</p></div></div>
    <div class="metrics"><div class="metric"><span>Development findings</span><strong>{len(dev["findings"])}</strong></div><div class="metric"><span>Production findings</span><strong>{len(prod["findings"])}</strong></div><div class="metric medium"><span>Different summaries</span><strong>{different}</strong></div><div class="metric low"><span>Unresolved comparisons</span><strong>{unknown}</strong></div></div>
    <div class="overview"><section class="panel"><h2>Development layers</h2><ul>{items(dev["files"])}</ul></section><section class="panel"><h2>Production layers</h2><ul>{items(prod["files"])}</ul></section></div>
    <section class="panel"><h2>Security-relevant settings</h2><div class="controls"><label>Show<select id="compare-filter"><option value="all">All settings</option><option value="different">Different</option><option value="unresolved">Unresolved</option><option value="same-summary">Same summary</option></select></label><label>Search<input type="search" id="compare-search" placeholder="Setting name"></label></div><p class="note" id="compare-count" aria-live="polite"></p>
    <div class="tablewrap"><table><thead><tr><th>Setting</th><th>Development</th><th>Production</th><th>Comparison</th></tr></thead><tbody>{''.join(table)}</tbody></table></div></section>
    <section class="panel"><h2>Rule counts</h2><p class="muted small">Counts show detections, not proof of remediation or exploitation.</p><div class="tablewrap"><table><thead><tr><th>Rule</th><th>Development</th><th>Production</th><th>Production − development</th></tr></thead><tbody>{rule_rows or '<tr><td colspan="4">No selected rules triggered.</td></tr>'}</tbody></table></div></section>
    <section class="panel"><h2>Production review prompts</h2><ul>{items([f"{f['rule']} [{f['severity'].upper()}]: {f['message']} — {f['remediation']}" for f in prod["findings"]], "No selected rules triggered.")}</ul></section>
    <section class="panel"><h2>Comparison notes</h2><ul class="note">{items(data["notes"])}</ul></section>'''
    return frame("Environment comparison", body, COMPARE_SCRIPT)
