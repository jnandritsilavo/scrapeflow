"""HTML and Markdown reports for one run of a job."""

from __future__ import annotations

import html
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .exporters import columns_of, flat
from .extract import now_iso
from .store import RunSummary

MAX_ROWS = 500
MAX_CELL = 220
LABEL_FIELDS = ("title", "name", "product_name", "h1", "headline", "text", "url")


def _label(item: Dict[str, Any]) -> str:
    for f in LABEL_FIELDS:
        if item.get(f):
            return str(item[f])
    for v in item.values():
        if isinstance(v, str) and v:
            return v
    return "(item)"


def numeric_stats(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    stats = []
    for col in columns_of(items):
        values = [v for v in (i.get(col) for i in items) if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if not values or len(values) < max(1, len([i for i in items if i.get(col) is not None]) // 2):
            continue
        stats.append(
            {"field": col, "count": len(values), "min": min(values), "mean": statistics.fmean(values), "max": max(values)}
        )
    return stats


def keyword_counts(items: Sequence[Dict[str, Any]]) -> List[tuple]:
    counter: Counter = Counter()
    for item in items:
        for k in item.get("matched_keywords") or []:
            counter[k] += 1
    return counter.most_common()


def _num(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1e15 else str(v)
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def _duration(run: Optional[RunSummary]) -> str:
    if not run or run.duration is None:
        return "-"
    s = int(run.duration)
    return f"{s // 60} min {s % 60} s" if s >= 60 else f"{s} s"


def build_context(job, run, items, changes, item_lookup) -> Dict[str, Any]:
    new = [c for c in changes if c["kind"] == "new"]
    changed = [c for c in changes if c["kind"] == "changed"]
    return {
        "job": job,
        "run": run,
        "items": list(items),
        "columns": columns_of(items),
        "stats": numeric_stats(items),
        "keywords": keyword_counts(items),
        "new": new,
        "changed": changed,
        "lookup": item_lookup,
        "generated_at": now_iso(),
    }


# -- HTML ----------------------------------------------------------------------------------

CSS = """
:root{--bg:#fff;--fg:#1d2330;--muted:#5b6475;--line:#e3e6ec;--card:#f6f7f9;--accent:#2557d6;--up:#b42318;--down:#067647}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--fg:#e8eaee;--muted:#9aa3b2;--line:#2a2f38;--card:#1c2027;--accent:#7ea2ff;--up:#ff8a80;--down:#6fdc9a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1200px;margin:0 auto;padding:32px 20px 60px}h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:36px 0 12px}
.muted{color:var(--muted)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin-top:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}.card b{display:block;font-size:24px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
th{position:sticky;top:0;background:var(--card);font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}a{color:var(--accent)}.old{color:var(--up);text-decoration:line-through}.new{color:var(--down)}
.err{color:var(--up)}footer{margin-top:40px;font-size:13px}
"""


def _e(v: Any) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def _cell_html(value: Any) -> str:
    value = flat(value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return _e(_num(value))
    text = "" if value is None else str(value)
    if text.startswith(("http://", "https://")) and " " not in text:
        short = text if len(text) <= 60 else text[:57] + "…"
        return f'<a href="{_e(text)}" rel="noopener noreferrer">{_e(short)}</a>'
    if len(text) > MAX_CELL:
        text = text[:MAX_CELL] + "…"
    return _e(text)


def _link_label(item: Optional[Dict[str, Any]], key: str) -> str:
    label = _label(item) if item else key
    url = (item or {}).get("url") or (key if key.startswith(("http://", "https://")) else None)
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        return f'<a href="{_e(url)}" rel="noopener noreferrer">{_e(label[:120])}</a>'
    return _e(label[:120])


def render_html(ctx: Dict[str, Any]) -> str:
    job, run, items = ctx["job"], ctx["run"], ctx["items"]
    cols = ctx["columns"]
    p: List[str] = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>{_e(job.name)} - scrapeflow report</title><style>{CSS}</style></head><body><main>",
        f"<h1>{_e(job.name)}</h1>",
    ]
    if job.description:
        p.append(f'<p class="muted">{_e(job.description)}</p>')
    when = run.finished_at or run.started_at if run else ctx["generated_at"]
    p.append(f'<p class="muted">Run of {_e(when)} · {_e(job.type)} job · sources: '
             + ", ".join(f'<a href="{_e(u)}" rel="noopener noreferrer">{_e(u)}</a>' for u in job.start_urls[:5])
             + ("…" if len(job.start_urls) > 5 else "") + "</p>")
    cards = [
        ("Items", len(items)),
        ("New", run.new_items if run else "-"),
        ("Changed", run.changed_items if run else "-"),
        ("Pages", run.pages if run else "-"),
        ("Errors", len(run.errors) if run else "-"),
        ("Duration", _duration(run)),
    ]
    p.append('<div class="cards">' + "".join(f'<div class="card"><span class="muted">{_e(k)}</span><b>{_e(_num(v))}</b></div>' for k, v in cards) + "</div>")

    if ctx["stats"]:
        p.append("<h2>Figures</h2><div class=\"wrap\"><table><tr><th>Field</th><th>Values</th><th>Min</th><th>Average</th><th>Max</th></tr>")
        for s in ctx["stats"]:
            p.append(f"<tr><td>{_e(s['field'])}</td>" + "".join(f'<td class="n">{_e(_num(s[k]))}</td>' for k in ("count", "min", "mean", "max")) + "</tr>")
        p.append("</table></div>")

    if ctx["keywords"]:
        p.append("<h2>Keywords</h2><div class=\"wrap\"><table><tr><th>Keyword</th><th>Matching items</th></tr>")
        for k, n in ctx["keywords"]:
            p.append(f'<tr><td>{_e(k)}</td><td class="n">{n}</td></tr>')
        p.append("</table></div>")

    lookup = ctx["lookup"]
    if ctx["changed"]:
        p.append(f"<h2>Changes since the previous run ({len(ctx['changed'])})</h2><div class=\"wrap\"><table><tr><th>Item</th><th>Field</th><th>Before</th><th>Now</th></tr>")
        for c in ctx["changed"][:MAX_ROWS]:
            p.append(
                f"<tr><td>{_link_label(lookup(c['item_key']), c['item_key'])}</td><td>{_e(c['field'])}</td>"
                f'<td class="old">{_e((c["old_value"] or "")[:MAX_CELL])}</td><td class="new">{_e((c["new_value"] or "")[:MAX_CELL])}</td></tr>'
            )
        p.append("</table></div>")
    if ctx["new"] and run and run.new_items != len(items):
        p.append(f"<h2>New items ({len(ctx['new'])})</h2><ul>")
        for c in ctx["new"][:MAX_ROWS]:
            p.append(f"<li>{_link_label(lookup(c['item_key']), c['item_key'])}</li>")
        p.append("</ul>")

    p.append(f"<h2>Items ({len(items)})</h2>")
    if items:
        shown = items[:MAX_ROWS]
        numeric = {s["field"] for s in ctx["stats"]}
        p.append('<div class="wrap"><table><tr>' + "".join(f"<th>{_e(c)}</th>" for c in cols) + "</tr>")
        for item in shown:
            p.append("<tr>" + "".join(
                f'<td class="n">{_cell_html(item.get(c))}</td>' if c in numeric else f"<td>{_cell_html(item.get(c))}</td>" for c in cols
            ) + "</tr>")
        p.append("</table></div>")
        if len(items) > MAX_ROWS:
            p.append(f'<p class="muted">First {MAX_ROWS} items shown; the CSV, JSON or SQL export has all of them.</p>')
    else:
        p.append('<p class="muted">No items in this run.</p>')

    if run and run.errors:
        p.append(f"<h2>Problems ({len(run.errors)})</h2><ul>" + "".join(f'<li class="err">{_e(e)}</li>' for e in run.errors[:100]) + "</ul>")
    p.append(f'<footer class="muted">Generated {_e(ctx["generated_at"])} by scrapeflow {__version__}.</footer>')
    p.append("</main></body></html>")
    return "\n".join(p)


# -- Markdown ----------------------------------------------------------------------------------


def _md(v: Any, limit: int = 120) -> str:
    v = flat(v)
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float)):
        return _num(v)
    text = "" if v is None else str(v)
    text = text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
    return text[:limit] + ("…" if len(text) > limit else "")


def render_markdown(ctx: Dict[str, Any]) -> str:
    job, run, items = ctx["job"], ctx["run"], ctx["items"]
    out = [f"# {job.name}", ""]
    if job.description:
        out += [job.description, ""]
    when = (run.finished_at or run.started_at) if run else ctx["generated_at"]
    out += [
        f"Run of {when} · {job.type} job · {len(job.start_urls)} source(s)",
        "",
        "| Items | New | Changed | Pages | Errors | Duration |",
        "|---:|---:|---:|---:|---:|---:|",
        f"| {len(items)} | {run.new_items if run else '-'} | {run.changed_items if run else '-'} | "
        f"{run.pages if run else '-'} | {len(run.errors) if run else '-'} | {_duration(run)} |",
        "",
    ]
    if ctx["stats"]:
        out += ["## Figures", "", "| Field | Values | Min | Average | Max |", "|---|---:|---:|---:|---:|"]
        out += [f"| {_md(s['field'])} | {s['count']} | {_num(s['min'])} | {_num(s['mean'])} | {_num(s['max'])} |" for s in ctx["stats"]]
        out.append("")
    if ctx["keywords"]:
        out += ["## Keywords", "", "| Keyword | Matching items |", "|---|---:|"]
        out += [f"| {_md(k)} | {n} |" for k, n in ctx["keywords"]]
        out.append("")
    if ctx["changed"]:
        out += [f"## Changes since the previous run ({len(ctx['changed'])})", "", "| Item | Field | Before | Now |", "|---|---|---|---|"]
        for c in ctx["changed"][:MAX_ROWS]:
            item = ctx["lookup"](c["item_key"])
            out.append(f"| {_md(_label(item) if item else c['item_key'], 60)} | {_md(c['field'])} | {_md(c['old_value'])} | {_md(c['new_value'])} |")
        out.append("")
    out += [f"## Items ({len(items)})", ""]
    cols = ctx["columns"]
    if items:
        out += ["| " + " | ".join(_md(c) for c in cols) + " |", "|" + "---|" * len(cols)]
        out += ["| " + " | ".join(_md(i.get(c)) for c in cols) + " |" for i in items[:MAX_ROWS]]
        if len(items) > MAX_ROWS:
            out += ["", f"_First {MAX_ROWS} items shown; the CSV, JSON or SQL export has all of them._"]
    else:
        out.append("_No items in this run._")
    out.append("")
    if run and run.errors:
        out += [f"## Problems ({len(run.errors)})", ""] + [f"- {_md(e, 300)}" for e in run.errors[:100]] + [""]
    out.append(f"_Generated {ctx['generated_at']} by scrapeflow {__version__}._")
    return "\n".join(out) + "\n"


def write_report(path: Path, fmt: str, ctx: Dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = render_html(ctx) if fmt == "html" else render_markdown(ctx)
    path.write_text(text, encoding="utf-8")
    return path
