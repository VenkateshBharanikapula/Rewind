"""Exporters: HTML (self-contained, escaped), JSON, CSV. PDF lives in reports/pdf.py (needs PySide6)."""
from __future__ import annotations

import csv
import io
import json
from html import escape
from pathlib import Path

_CSS = """
body{font-family:Segoe UI,Arial,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#1b1f24;background:#fff}
h1{margin-bottom:.2rem} .sub{color:#57606a} table{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}
th,td{border:1px solid #d0d7de;padding:.4rem .6rem;text-align:left;vertical-align:top} th{background:#f6f8fa}
.tag{display:inline-block;padding:0 .5rem;border:1px solid #57606a;border-radius:4px;font-size:.8rem}
.note{background:#fff8c5;border:1px solid #d4a72c;padding:.7rem 1rem;border-radius:6px}
@media (prefers-color-scheme: dark){body{background:#0d1117;color:#e6edf3}th{background:#161b22}
th,td{border-color:#30363d}.note{background:#3a2f00;border-color:#9e6a03}.sub{color:#9da7b3}}
"""


def _list(items) -> str:
    return "<ul>" + "".join(f"<li>{escape(str(i))}</li>" for i in items) + "</ul>" if items else "<p>None.</p>"


def to_html(report: dict) -> str:
    e = escape
    inv, cmpd = report["investigation"], report["comparison"]
    rows = "".join(
        f"<tr><td>{e(c['category'])}</td><td>{c['before']}</td><td>{c['after']}</td></tr>" for c in cmpd["counts"]
    )
    majors = "".join(
        f"<tr><td>{e(m['time'])}</td><td>{e(m['summary'])}<br><small>{e(m['group'] or '')}</small></td>"
        f"<td><span class='tag'>{e(m['significance'])}</span></td><td>{m['score']}/100<br>{e(m['classification'])}</td>"
        f"<td>{_list(m['why'])}</td></tr>" for m in report["major_changes"]
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(report['title'])}</title>
<style>{_CSS}</style></head><body>
<h1>{e(report['title'])}</h1>
<div class="sub">Generated {e(report['generated_at'])} by {e(report['generator'])}</div>
<h2>Investigation</h2>
<p><b>Problem:</b> {e(inv['problem'])}<br><b>Selected time:</b> {e(inv['selected_time_local'])}
(looking back {inv['lookback_minutes']} minutes)</p>
<p><b>Assessment:</b> {e(report['headline'])}</p>
{f"<p class='note'>{e(report['coverage_note'])}</p>" if report['coverage_note'] else ''}
<h2>Before / after ({e(cmpd['before'])} → {e(cmpd['after'])})</h2>
<table><tr><th>Category</th><th>Before</th><th>After</th></tr>{rows}</table>
<h3>New</h3>{_list(cmpd['new'])}<h3>Modified</h3>{_list(cmpd['modified'])}<h3>Removed</h3>{_list(cmpd['removed'])}
<h2>Major changes</h2>
<table><tr><th>Time</th><th>Change</th><th>Significance</th><th>Correlation</th><th>Why</th></tr>{majors}</table>
<h2>Observed system behaviour</h2>{_list(report['observed_behaviour'])}
<h2>Limitations</h2><p class="note">{'<br>'.join(e(x) for x in report['limitations'])}</p>
</body></html>"""


def to_json(report: dict) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False)


def to_csv(report: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "change", "significance", "correlation_score", "classification", "group", "reasons"])
    for m in report["major_changes"]:
        w.writerow([m["time"], m["summary"], m["significance"], m["score"], m["classification"],
                    m["group"] or "", " | ".join(m["why"])])
    return buf.getvalue()


def write_report(report: dict, fmt: str, path: Path) -> Path:
    path = Path(path)
    fmt = fmt.lower()
    if fmt == "html":
        path.write_text(to_html(report), encoding="utf-8")
    elif fmt == "json":
        path.write_text(to_json(report), encoding="utf-8")
    elif fmt == "csv":
        path.write_text(to_csv(report), encoding="utf-8", newline="")
    elif fmt == "pdf":
        from rewind.reports.pdf import html_to_pdf

        html_to_pdf(to_html(report), path)
    else:
        raise ValueError(f"unsupported report format {fmt!r}")
    return path
