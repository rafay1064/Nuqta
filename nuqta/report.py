"""One-file HTML reports: an automatic data report and an export of the board."""

from __future__ import annotations

import base64
import time
from html import escape
from pathlib import Path
from typing import Any

import pandas as pd

from . import charts
from .core import UserError, human, plural, table
from .workspace import Dataset, Workspace

CSS = """
:root{--ink:#141c33;--soft:#4b5672;--line:#d9dfea;--neel:#22356f;--gold:#b87708;--bad:#b02a3c;--ground:#f3f5f9}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--ink);font:15px/1.6 "Segoe UI",system-ui,-apple-system,sans-serif}
main{max-width:1080px;margin:0 auto;padding:48px 28px 80px}header{display:flex;gap:16px;align-items:center;margin-bottom:32px}header svg{width:52px;height:52px;flex:none}
h1{font-size:30px;line-height:1.2;margin:0}h2{font-size:20px;margin:44px 0 14px}p{margin:0 0 10px;max-width:70ch}.soft{color:var(--soft)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden}.facts div{background:#fff;padding:16px 18px}.facts b{display:block;font-size:24px;font-variant-numeric:tabular-nums;line-height:1.25}
.wrap{overflow:auto;background:#fff;border:1px solid var(--line);border-radius:12px}table{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}th,td{padding:8px 14px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}th{color:var(--soft);font-weight:600}tr:last-child td{border:0}td.n{text-align:right}
figure{margin:0 0 20px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px}figure img{width:100%;height:auto;display:block}.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}.two figure{margin:0}
.bar{height:6px;width:90px;background:#e4e9f3;border-radius:3px;overflow:hidden;display:inline-block;vertical-align:middle;margin-left:8px}.bar i{display:block;height:100%;background:var(--bad)}
li{margin:0 0 6px}pre{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;overflow:auto;font:12.5px/1.55 ui-monospace,Consolas,monospace}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:16px;margin-bottom:20px}.kpi{background:#fff;border:1px solid var(--line);border-radius:12px;padding:18px 20px}.kpi b{font-size:30px;line-height:1.2;display:block;font-variant-numeric:tabular-nums}
@media(max-width:520px){.two{grid-template-columns:1fr}}@media print{body{background:#fff}figure,.wrap{break-inside:avoid}}
"""


def logo() -> str:
    path = Path(__file__).parent / "web" / "logo.svg"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def page(title: str, sub: str, body: str) -> str:
    return (f"<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{escape(title)}</title><style>{CSS}</style>"
            f"<main><header>{logo()}<div><h1>{escape(title)}</h1><div class='soft'>{escape(sub)}</div></div></header>{body}</main></html>")


def html_table(df: pd.DataFrame, limit: int = 30) -> str:
    t = table(df, limit)
    head = "".join(f"<th>{escape(c['name'])}</th>" for c in t["columns"])
    rows = "".join("<tr>" + "".join(f"<td class='{'n' if isinstance(v, (int, float)) and not isinstance(v, bool) else ''}'>{'' if v is None else escape(human(v))}</td>" for v in r) + "</tr>" for r in t["rows"])
    return f"<div class='wrap'><table><tr>{head}</tr>{rows}</table></div>"


def picture(kind: str, params: dict[str, Any], ds: Dataset, lock: Any) -> str:
    png = charts.draw(charts.build(kind, params, ds.df), ds.df, lock, dpi=130)
    title = charts.title_of(kind, params, ds.df)
    return f"<figure><img alt='{escape(title, quote=True)}' src='data:image/png;base64,{base64.b64encode(png).decode()}'></figure>"


def data_report(ws: Workspace, ds: Dataset) -> str:
    df, cols, h = ds.df, ds.profile(), ds.health()
    if df.empty:
        raise UserError("This table has no rows to report on.")
    gaps = sum(c["missing"] for c in cols)
    facts = [("Rows", f"{len(df):,}"), ("Columns", f"{df.shape[1]:,}"), ("Missing cells", f"{gaps:,}"), ("Duplicate rows", f"{int(df.astype(str).duplicated().sum()):,}"), ("Data health", f"{h['score']}%")]
    body = "<section class='facts'>" + "".join(f"<div><b>{v}</b><span class='soft'>{k}</span></div>" for k, v in facts) + "</section>"
    if h["issues"]:
        body += "<h2>What to fix</h2><ul>" + "".join(f"<li><b>{escape(i['title'])}.</b> <span class='soft'>{escape(i['detail'])}</span></li>" for i in h["issues"][:20]) + "</ul>"
    body += "<h2>Columns</h2><div class='wrap'><table><tr><th>Name</th><th>Type</th><th>Missing</th><th>Different values</th><th>In short</th></tr>"
    for c in cols:
        if c["kind"] == "number" and c.get("median") is not None:
            short = f"{human(c['min'])} to {human(c['max'])}, middle {human(c['median'])}"
        elif c["kind"] == "date" and c.get("min"):
            short = f"{c['min']} to {c['max']}"
        else:
            short = ", ".join(str(t["value"]) for t in c.get("top", [])[:3])
        body += (f"<tr><td><b>{escape(c['name'])}</b></td><td>{dict(bool='yes/no').get(c['kind'], c['kind'])}</td><td>{c['missing']:,}<span class='bar'><i style='width:{c['missing_pct']}%'></i></span></td><td>{c['unique']:,}</td><td>{escape(short[:90])}</td></tr>")
    body += "</table></div>"
    pics = []
    for s in charts.suggest(df, 8):
        try:
            pics.append(picture(s["type"], s["params"], ds, ws.plot_lock))
        except UserError:
            continue
    if pics:
        body += "<h2>Charts</h2><div class='two'>" + "".join(pics) + "</div>"
    body += "<h2>First rows</h2>" + html_table(df, 12)
    steps = ds.steps[: ds.cursor]
    if steps:
        body += "<h2>How the data was prepared</h2><ol>" + "".join(f"<li>{escape(s.title)}</li>" for s in steps) + "</ol>"
        code = "\n\n".join(f"# {' '.join(t.split())}\n{c}" for t, c in ws.script(ds))
        body += f"<pre>{escape(code)}</pre>"
    return page(ds.name, f"Data report, {time.strftime('%d %B %Y')}. {plural(len(df), 'row')} from {ds.source.shown}.", body)


KPI = {"sum": "Total", "mean": "Average", "median": "Median", "min": "Smallest", "max": "Largest", "count": "Rows", "nunique": "Different"}


def kpi(df: pd.DataFrame, p: dict[str, Any]) -> dict[str, Any]:
    from .core import cell, need

    how, c = p.get("how") or "count", p.get("column")
    if how not in KPI:
        raise UserError("Choose what to show.")
    if how == "count" and not c:
        return {"value": len(df), "label": "Rows"}
    c = need(df, c or "", *(() if how in ("count", "nunique") else ("number",)))[0]
    v = df[c].agg(how)
    label = {"count": f"Rows with {c}", "nunique": f"Different {c}"}.get(how, f"{KPI[how]} {c}")
    return {"value": cell(v), "label": label}


def board_report(ws: Workspace, title: str) -> str:
    if not ws.board:
        raise UserError("The dashboard is empty. Add a chart or a number first.")
    kpis, pics = "", ""
    for b in ws.board:
        try:
            ds = ws.get(b["dataset"])
            if b["kind"] == "kpi":
                k = kpi(ds.df, b["params"])
                kpis += f"<div class='kpi'><b>{escape(human(k['value']))}</b><span class='soft'>{escape(b.get('title') or k['label'])}</span></div>"
            else:
                pics += picture(b["type"], b["params"], ds, ws.plot_lock)
        except UserError as e:
            pics += f"<figure><p class='soft'>{escape(b.get('title') or 'Chart')}: {escape(str(e))}</p></figure>"
    return page(title or "Dashboard", time.strftime("%d %B %Y"), (f"<div class='kpis'>{kpis}</div>" if kpis else "") + f"<div class='two'>{pics}</div>")
