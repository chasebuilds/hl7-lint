"""Self-contained HTML report: inline SVG charts, tabs, light and dark, no external assets."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from html import escape

from hl7_lint import __version__
from hl7_lint.analysis import Analysis
from hl7_lint.parser import Segment
from hl7_lint.reports import NOTE
from hl7_lint.rules import RULES
from hl7_lint.util import num

CSS = """

:root{--ink:#2b1d16;--muted:#6f5648;--panel:rgba(255,250,244,.58);--edge:rgba(255,255,255,.7);
--shadow:0 10px 40px rgba(120,60,20,.18);--accent:#c2551f;--accent2:#e08a2c;--ok:#4f8a4b;
--warn:#c98a12;--bad:#b8322a;--blue:#3b6ea5;--track:rgba(80,40,20,.12);
--pill:rgba(255,255,255,.55);--pill-on:#2b1d16;--pill-on-ink:#fff7ef;
--bg:radial-gradient(1200px 700px at 8% 0%,#ffd3a8 0,transparent 60%),
radial-gradient(900px 600px at 95% 10%,#ffb3a1 0,transparent 55%),
radial-gradient(1000px 800px at 60% 100%,#ffe2a6 0,transparent 60%),
radial-gradient(700px 500px at 0% 90%,#f7b7c8 0,transparent 55%),#fbe9da}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--ink:#f6e8dc;--muted:#c9ab98;
--panel:rgba(40,24,22,.55);--edge:rgba(255,220,190,.14);--shadow:0 10px 40px rgba(0,0,0,.45);
--accent:#ff9a5c;--accent2:#ffc36b;--ok:#8fd28a;--warn:#ffcf5c;--bad:#ff7a6e;--blue:#7fb2e5;
--track:rgba(255,230,210,.12);--pill:rgba(255,235,220,.08);--pill-on:#ffe3cc;
--pill-on-ink:#2b1d16;
--bg:radial-gradient(1200px 700px at 8% 0%,#5a2a1c 0,transparent 60%),
radial-gradient(900px 600px at 95% 10%,#4a1f33 0,transparent 55%),
radial-gradient(1000px 800px at 60% 100%,#55361a 0,transparent 60%),#1d1210}}
:root[data-theme=dark]{--ink:#f6e8dc;--muted:#c9ab98;--panel:rgba(40,24,22,.55);
--edge:rgba(255,220,190,.14);--shadow:0 10px 40px rgba(0,0,0,.45);--accent:#ff9a5c;
--accent2:#ffc36b;--ok:#8fd28a;--warn:#ffcf5c;--bad:#ff7a6e;--blue:#7fb2e5;
--track:rgba(255,230,210,.12);--pill:rgba(255,235,220,.08);--pill-on:#ffe3cc;
--pill-on-ink:#2b1d16;
--bg:radial-gradient(1200px 700px at 8% 0%,#5a2a1c 0,transparent 60%),
radial-gradient(900px 600px at 95% 10%,#4a1f33 0,transparent 55%),
radial-gradient(1000px 800px at 60% 100%,#55361a 0,transparent 60%),#1d1210}
*{box-sizing:border-box}
html{background:var(--bg);background-attachment:fixed;min-height:100%}
body{margin:0;min-height:100vh;color:var(--ink);background:transparent;
font:15px/1.5 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:24px 16px 48px}
header{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;justify-content:space-between;
margin-bottom:18px}
h1{font-size:26px;margin:0;letter-spacing:-.01em}
h2{font-size:18px;margin:0 0 12px}
.sub{color:var(--muted);font-size:13px}
nav{display:flex;flex-wrap:wrap;gap:6px;padding:6px;border-radius:999px;background:var(--panel);
border:1px solid var(--edge);backdrop-filter:blur(16px) saturate(140%);
-webkit-backdrop-filter:blur(16px) saturate(140%);box-shadow:var(--shadow)}
nav a,nav button{border:0;font:inherit;font-size:13px;padding:6px 14px;border-radius:999px;
color:var(--ink);background:transparent;text-decoration:none;cursor:pointer}
nav a.on{background:var(--pill-on);color:var(--pill-on-ink)}
.panel{background:var(--panel);border:1px solid var(--edge);border-radius:22px;padding:20px;
margin-bottom:18px;backdrop-filter:blur(18px) saturate(140%);
-webkit-backdrop-filter:blur(18px) saturate(140%);box-shadow:var(--shadow)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.tile{padding:14px 16px;border-radius:18px;background:var(--pill);border:1px solid var(--edge)}
.tile .k{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.tile .v{font-size:22px;font-weight:650;margin-top:2px;font-variant-numeric:tabular-nums}
.tile.hi .v{color:var(--accent)}
.scroll{overflow-x:auto}
.chart{overflow-x:auto}.chart svg{min-width:640px;display:block}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 8px;text-align:left;border-bottom:1px solid var(--track);vertical-align:top}
th{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.sev{display:inline-block;padding:1px 9px;border-radius:999px;font-size:11px;font-weight:600;
color:#fff}
.sev.error{background:var(--bad)}.sev.warning{background:var(--warn);color:#2b1d16}
.bad{color:var(--bad);font-weight:600}.good{color:var(--ok);font-weight:600}
.note{color:var(--muted);font-size:13px;margin:0 0 10px}
.story{border-left:4px solid var(--accent);padding:6px 14px;margin:0 0 12px;font-size:14px}
.mono{font-family:Consolas,"Cascadia Mono",ui-monospace,monospace;font-size:12px}
.filters{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.filters button{border:1px solid var(--edge);background:var(--pill);color:var(--ink);
border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
.filters button.on{background:var(--pill-on);color:var(--pill-on-ink)}
svg text{fill:var(--ink);font:12px "Segoe UI",system-ui,sans-serif}
svg .muted{fill:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--muted);margin-top:8px}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;
vertical-align:-1px}
footer{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}
@media (max-width:640px){h1{font-size:21px}.tile .v{font-size:20px}}
.axis{stroke:var(--track);stroke-width:1}
.tgt{stroke:var(--bad);stroke-width:1.2;stroke-dasharray:5 3}
.ln{fill:none;stroke-width:2}
.l0{stroke:var(--accent)}.l1{stroke:var(--blue)}.l2{stroke:var(--ok)}.l3{stroke:var(--warn)}
.f0{fill:var(--accent)}.f1{fill:var(--blue)}.f2{fill:var(--ok)}.f3{fill:var(--warn)}
.f4{fill:var(--muted)}
.sw.f0{background:var(--accent)}.sw.f1{background:var(--blue)}.sw.f2{background:var(--ok)}
.sw.f3{background:var(--warn)}.sw.f4{background:var(--muted)}
.chartbox{margin-bottom:14px}
.chartbox h3{font-size:14px;margin:0 0 4px}
.seg{font-family:Consolas,"Cascadia Mono",ui-monospace,monospace;font-size:12.5px;padding:3px 6px;
border-radius:8px;word-break:break-all}
.seg:nth-child(odd){background:var(--pill)}
.seg .no{color:var(--muted);display:inline-block;width:2em}
.seg .sn{font-weight:700;color:var(--accent)}
.seg .sep{color:var(--muted)}
.seg .fld.bad{background:var(--bad);color:#fff;border-radius:5px;padding:0 3px;font-weight:600}
.seg .fld.warn{background:var(--warn);color:#2b1d16;border-radius:5px;padding:0 3px;font-weight:600;
outline:2px dashed var(--ink);outline-offset:1px}
.seg .fld.bad{outline:2px solid var(--ink);outline-offset:1px}
.split{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:16px}
@media (max-width:860px){.split{grid-template-columns:1fr}}
.bar{fill:var(--accent)}.bar.b1{fill:var(--blue)}.bar.b2{fill:var(--ok)}.bar.b3{fill:var(--warn)}
.bar.b4{fill:var(--bad)}.bar.b5{fill:var(--muted)}
.sw.b0{background:var(--accent)}.sw.b1{background:var(--blue)}.sw.b2{background:var(--ok)}
.sw.b3{background:var(--warn)}.sw.b4{background:var(--bad)}.sw.b5{background:var(--muted)}
"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=['overview','types','rules','viewer','observations'];
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[href="#'+x+'"]');if(a)a.classList.toggle('on',x===id);});}
window.addEventListener('hashchange',function(){show(location.hash.slice(1));});
show(location.hash.slice(1));window.scrollTo(0,0);
setTimeout(function(){window.scrollTo(0,0);},0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
document.querySelectorAll('#rfilter button').forEach(function(b){
b.addEventListener('click',function(){var r=b.getAttribute('data-k');
document.querySelectorAll('#rfilter button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll('#issuetable tbody tr').forEach(function(tr){
tr.hidden=!(r==='all'||tr.getAttribute('data-rule')===r);});});});
})();
"""

VIEWER_RULE = "HL011"
LOW, HIGH = ("L", "LL", "<"), ("H", "HH", ">")


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _tile(k: str, v: str, hi: bool = False) -> str:
    return (f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
            f'<div class="v">{_e(v)}</div></div>')


def _table(headers: list[str], rows: list[list[str]], left: int = 1, ids: list[str] | None = None,
           table_id: str = "") -> str:
    head = "".join(f'<th scope="col" class="{"" if i < left else "n"}">{_e(h)}</th>'
                   for i, h in enumerate(headers))
    body = []
    for k, r in enumerate(rows):
        cells = "".join(f'<td class="{"" if i < left else "n"}">{_e(c)}</td>'
                        for i, c in enumerate(r))
        attr = f' data-rule="{_e(ids[k])}"' if ids else ""
        body.append(f"<tr{attr}>{cells}</tr>")
    tid = f' id="{table_id}"' if table_id else ""
    return (f'<div class="scroll"><table{tid}><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def legend(items: list[tuple[str, int]]) -> str:
    return '<div class="legend">' + "".join(
        f'<span><span class="sw b{c}"></span>{_e(n)}</span>' for n, c in items) + "</div>"


def _left(labels: Iterable[str]) -> int:
    """Room for the longest bar label, so labels such as '(unusable delimiters)' are not cut."""
    return max(92, 16 + round(6.6 * max((len(x) for x in labels), default=0)))


def hbar(items: list[tuple[str, int, int]], aria: str) -> str:
    """Horizontal bars from zero. Each item is (label, value, color index)."""
    if not items or max(v for _, v, _ in items) == 0:
        return '<p class="note">Nothing to show.</p>'
    w, left, right, row = 560, _left(label for label, _, _ in items), 44, 24
    h = 8 + row * len(items)
    top = max(v for _, v, _ in items)
    p = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(aria)}" '
         'xmlns="http://www.w3.org/2000/svg">']
    for i, (label, v, c) in enumerate(items):
        y = 4 + row * i
        bw = (w - left - right) * v / top
        p.append(f'<text class="muted" x="{left - 8}" y="{y + 15}" text-anchor="end">'
                 f"{_e(label)}</text><rect class=\"bar b{c}\" x=\"{left}\" y=\"{y + 3}\" "
                 f'width="{max(bw, 1.5):.1f}" height="{row - 8}" rx="4"><title>{_e(label)}: {v}'
                 f'</title></rect><text x="{left + bw + 6:.1f}" y="{y + 15}">{v}</text>')
    return '<div class="chart">' + "".join(p) + "</svg></div>"


def stacked(rows: list[tuple[str, list[int]]], aria: str) -> str:
    """Horizontal stacked bars, one row per label, segments colored by index."""
    tot = max((sum(v) for _, v in rows), default=0)
    if not tot:
        return '<p class="note">Nothing to show.</p>'
    w, left, right, row = 560, _left(label for label, _ in rows), 40, 24
    h = 8 + row * len(rows)
    p = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{_e(aria)}" '
         'xmlns="http://www.w3.org/2000/svg">']
    for i, (label, vals) in enumerate(rows):
        y = 4 + row * i
        x = float(left)
        p.append(f'<text class="muted" x="{left - 8}" y="{y + 15}" text-anchor="end">'
                 f"{_e(label)}</text>")
        for c, v in enumerate(vals):
            bw = (w - left - right) * v / tot
            if v:
                p.append(f'<rect class="bar b{c + 1}" x="{x:.1f}" y="{y + 3}" width="{bw:.1f}" '
                         f'height="{row - 8}"><title>{_e(label)}: {v}</title></rect>')
            x += bw
        p.append(f'<text x="{x + 6:.1f}" y="{y + 15}">{sum(vals)}</text>')
    return '<div class="chart">' + "".join(p) + "</svg></div>"


def viewer_key(an: Analysis, rule: str = VIEWER_RULE) -> tuple[str, int] | None:
    for i in an.issues:
        if i.rule == rule and i.message:
            return i.file, i.message
    return next(((i.file, i.message) for i in an.issues if i.message), None)


def _segment_html(seg: Segment, marks: dict[int, str]) -> str:
    start = 2 if seg.is_header else 1
    parts = [f'<span class="no">{seg.index}</span><span class="sn">{_e(seg.name)}</span>']
    for n in range(start, len(seg.fields) + 1):
        cls = marks.get(n, "")
        raw = _e(seg.raw(n))
        sev = "error" if cls == "bad" else "warning"
        txt = (f'<span class="fld {cls}" title="{_e(seg.name)}-{n}, {sev}">{raw}</span>'
               if cls else raw)
        parts.append(f'<span class="sep">{_e(seg.delims.field)}</span>{txt}')
    return f'<div class="seg">{"".join(parts)}</div>'


def viewer_html(an: Analysis) -> str:
    key = viewer_key(an)
    if not key:
        return '<p class="note">No flagged message in this input.</p>'
    name, no = key
    msg = next(m for n, m in an.messages if n == name and m.number == no)
    issues = an.by_message[key]
    marks: dict[int, dict[int, str]] = {}
    for i in issues:
        if i.seg_no and i.field:
            marks.setdefault(i.seg_no, {})[i.field] = "bad" if i.severity == "error" else "warn"
    lines = "".join(_segment_html(s, marks.get(s.index, {})) for s in msg.segments)
    rows = [[i.rule, i.severity, i.where or "-", i.text] for i in issues]
    return (f'<p class="note">{_e(name)}, message {no}, control id {_e(msg.control_id or "-")}, '
            f"type {_e(msg.type_label)}. Highlighted fields are the ones a rule "
            "flagged: solid outline for an error, dashed for a warning."
            f'</p><div class="split"><div class="panel" style="margin:0">{lines}</div>'
            f'<div class="panel" style="margin:0"><h2>Findings</h2>'
            f'{_table(["Rule", "Severity", "Where", "Text"], rows, 4)}</div></div>')


def to_html(an: Analysis) -> str:
    t = an.totals
    tiles = "".join([
        _tile("Files", str(t["files"])), _tile("Messages", num(t["messages"])),
        _tile("Segments", num(t["segments"])), _tile("Patients", str(t["patients"])),
        _tile("Visits", str(t["visits"])), _tile("Observations", num(t["observations"])),
        _tile("Findings, all", str(t["issues"]), True),
        _tile("Envelope findings", str(t["envelope"])),
        _tile("Flagged messages", str(t["flagged"]), True),
        _tile("Clean messages", str(t["clean"])),
    ])
    acks = hbar([("AA accept", t["AA"], 2), ("AE error", t["AE"], 3), ("AR reject", t["AR"], 4)],
                "ACK outcome counts")
    types = sorted(an.type_counts.items())
    type_chart = hbar([(k, v, 1) for k, v in types], "Messages by type")
    flagged_by_type: Counter[str] = Counter()
    for (fname, no), _ in an.by_message.items():
        m = next(mm for n, mm in an.messages if n == fname and mm.number == no)
        flagged_by_type[m.type_label] += 1
    type_rows = [[k, str(v), str(flagged_by_type[k]), str(v - flagged_by_type[k])]
                 for k, v in types]
    rule_chart = hbar([(r, an.rule_counts[r], 4 if RULES[r].severity == "error" else 3)
                       for r in RULES], "Findings by rule")
    rule_rows = [[r.id, r.severity, r.title, str(an.rule_counts[r.id])] for r in RULES.values()]
    filt = '<button class="on" data-k="all">all</button>' + "".join(
        f'<button data-k="{r}">{r}</button>' for r in RULES if an.rule_counts[r])
    issue_rows = [[i.file, str(i.message or "-"), i.control_id or "-", i.rule, i.where or "-",
                   i.text] for i in an.issues]
    obs = an.tables["observations"][1]
    per_test: dict[str, list[int]] = {}
    for r in obs:
        if r[8] != "NM":
            continue
        v = per_test.setdefault(r[7], [0, 0, 0])
        v[0 if r[13] in LOW else 2 if r[13] in HIGH else 1] += 1
    obs_chart = stacked([(k, [v[0], v[1], v[2]]) for k, v in sorted(per_test.items())],
                        "Numeric results by test, low, normal and high")
    test_rows = [[k, str(v[0]), str(v[1]), str(v[2])] for k, v in sorted(per_test.items())]
    abn = sum(v[0] + v[2] for v in per_test.values())
    num_n = sum(sum(v) for v in per_test.values())
    obs_rows = [[r[0], r[1], r[3], r[7], r[9], r[11], r[12], r[13], r[14]] for r in obs[:30]]
    head = ('<header><div><h1>hl7-lint report</h1><div class="sub">Synthetic HL7 v2-style '
            f'messages, hl7-lint {__version__}</div></div><nav>'
            + "".join(f'<a href="#{k}">{v}</a>' for k, v in (
                ("overview", "Overview"), ("types", "Message types"), ("rules", "Rules"),
                ("viewer", "Message viewer"), ("observations", "Observations")))
            + '<button id="theme" type="button">Theme</button></nav></header>')
    sections = f"""
<section id="overview"><div class="panel"><h2>Overview</h2><div class="tiles">{tiles}</div></div>
<div class="panel"><h2>What the ACKs would say</h2>
<p class="note">One ACK per message: AA accept, AE application error, AR reject.</p>{acks}</div>
<div class="panel"><h2>Messages by type</h2>{type_chart}</div></section>
<section id="types" hidden><div class="panel"><h2>Message types</h2>{type_chart}
{_table(["Type", "Messages", "Flagged", "Clean"], type_rows)}</div></section>
<section id="rules" hidden><div class="panel"><h2>Findings by rule</h2>{rule_chart}
{legend([("Error", 4), ("Warning", 3)])}
{_table(["Rule", "Severity", "Title", "Count"], rule_rows, 3)}</div>
<div class="panel"><h2>Every finding</h2><div class="filters" id="rfilter">{filt}</div>
{_table(["File", "Msg", "Control id", "Rule", "Where", "Text"], issue_rows, 6,
        [i.rule for i in an.issues], "issuetable")}</div></section>
<section id="viewer" hidden><div class="panel"><h2>Message viewer</h2>{viewer_html(an)}
</div></section>
<section id="observations" hidden><div class="panel"><h2>Observations</h2>
<p class="note">{num(num_n)} numeric results, {abn} flagged low or high by the sender.</p>
{obs_chart}{legend([("Low", 1), ("Normal", 2), ("High", 3)])}
{_table(["Test", "Low", "Normal", "High"], test_rows)}
{_table(["File", "Msg", "MRN", "Test", "Value", "Units", "Ref range", "Flag", "Status"],
        obs_rows, 4)}</div></section>"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>hl7-lint report</title><style>{CSS}</style></head><body>"
            f'<div class="wrap">{head}{sections}<footer>{_e(NOTE)}</footer></div>'
            f"<script>{JS}</script></body></html>\n")
