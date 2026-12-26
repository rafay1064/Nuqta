"""Save tables, scripts, notebooks and recipes to files."""

from __future__ import annotations

import json
import re
import sqlite3
import time
from html import escape
from pathlib import Path

import pandas as pd
from pandas.api import types as pt

from .core import UserError, kind_of
from .workspace import Dataset, Workspace

FORMATS = {
    "csv": ("CSV", ".csv"), "xlsx": ("Excel", ".xlsx"), "tsv": ("Tab separated", ".tsv"), "json": ("JSON", ".json"), "jsonl": ("JSON lines", ".jsonl"),
    "parquet": ("Parquet", ".parquet"), "feather": ("Feather", ".feather"), "sqlite": ("SQLite database", ".sqlite"), "sql": ("SQL script", ".sql"),
    "dta": ("Stata", ".dta"), "html": ("Web page", ".html"), "md": ("Markdown", ".md"),
}


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .")[:80] or "data"


def _plain(df: pd.DataFrame) -> pd.DataFrame:
    """Types that older formats cannot hold are written as text."""
    out = df.copy(deep=False)
    for c in out.columns:
        s = out[c]
        if isinstance(s.dtype, pd.CategoricalDtype) or pt.is_timedelta64_dtype(s.dtype):
            out[c] = s.astype(str).where(s.notna())
        elif isinstance(s.dtype, pd.DatetimeTZDtype):
            out[c] = s.dt.tz_localize(None)
    return out


def write_xlsx(sheets: dict[str, pd.DataFrame], path: Path) -> None:
    taken: set[str] = set()
    with pd.ExcelWriter(path, engine="xlsxwriter", datetime_format="yyyy-mm-dd hh:mm", engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False, "nan_inf_to_errors": True}}) as book:
        for name, df in sheets.items():
            if len(df) >= 1_048_576 or df.shape[1] > 16_384:
                raise UserError("Excel holds at most 1,048,575 rows and 16,384 columns. Save this as CSV or Parquet instead.")
            base = re.sub(r"[\[\]:*?/\\']+", " ", name).strip()[:28] or "Sheet"
            title, n = base, 2
            while title.lower() in taken:
                title, n = f"{base} {n}", n + 1
            taken.add(title.lower())
            plain = _plain(df)
            plain.to_excel(book, sheet_name=title, index=False)
            sheet = book.sheets[title]
            head = book.book.add_format({"bold": True, "bg_color": "#22356F", "font_color": "#FFFFFF", "align": "left"})
            for i, c in enumerate(plain.columns):
                sheet.write(0, i, c, head)
                width = plain[c].head(200).astype(str).str.len().quantile(0.9) if len(plain) else 0
                sheet.set_column(i, i, float(min(48, max(len(str(c)) + 2, (width if width == width else 0) + 2))))
            sheet.freeze_panes(1, 0)
            sheet.autofilter(0, 0, max(1, len(plain)), len(plain.columns) - 1)


def _sql_script(df: pd.DataFrame, table: str) -> str:
    types = {"number": "DOUBLE PRECISION", "date": "TIMESTAMP", "bool": "BOOLEAN"}
    name = lambda c: '"' + c.replace('"', '""') + '"'  # noqa: E731

    def value(v) -> str:
        if pd.isna(v):
            return "NULL"
        if isinstance(v, bool):
            return "TRUE" if v else "FALSE"
        if isinstance(v, (int, float)):
            return repr(v)
        return "'" + str(v).replace("'", "''") + "'"

    lines = [f"CREATE TABLE {name(table)} (", ",\n".join(f"  {name(c)} {types.get(kind_of(df[c]), 'TEXT')}" for c in df.columns), ");"]
    rows = [f"({', '.join(value(v) for v in r)})" for r in zip(*(df[c].tolist() for c in df.columns))]
    for i in range(0, len(rows), 500):
        lines.append(f"INSERT INTO {name(table)} VALUES\n" + ",\n".join(rows[i : i + 500]) + ";")
    return "\n".join(lines) + "\n"


def write(df: pd.DataFrame, fmt: str, path: Path, table: str) -> None:
    try:
        if fmt == "csv":
            df.to_csv(path, index=False, encoding="utf-8-sig")  # the mark lets Excel read Urdu and accents correctly
        elif fmt == "tsv":
            df.to_csv(path, index=False, sep="\t")
        elif fmt == "xlsx":
            write_xlsx({table: df}, path)
        elif fmt == "json":
            df.to_json(path, orient="records", date_format="iso", force_ascii=False, indent=2)
        elif fmt == "jsonl":
            df.to_json(path, orient="records", date_format="iso", force_ascii=False, lines=True)
        elif fmt == "parquet":
            df.to_parquet(path, index=False)
        elif fmt == "feather":
            df.to_feather(path)
        elif fmt == "sqlite":
            con = sqlite3.connect(path)
            try:
                _plain(df).to_sql(table, con, index=False)
            finally:
                con.close()
        elif fmt == "sql":
            path.write_text(_sql_script(_plain(df), table), encoding="utf-8")
        elif fmt == "dta":
            out = _plain(df)
            out.columns = [re.sub(r"\W+", "_", c, flags=re.ASCII)[:32] or f"v{i}" for i, c in enumerate(out.columns)]
            for c in out.columns:
                if kind_of(out[c]) == "text":
                    out[c] = out[c].astype(object).where(out[c].notna(), "").astype(str)
            out.to_stata(path, write_index=False, version=118)
        elif fmt == "html":
            if len(df) > 20_000:
                raise UserError("A web page is too slow above 20,000 rows. Use CSV or Excel for this table.")
            body = df.to_html(index=False, border=0, na_rep="")
            path.write_text(f"<!doctype html><meta charset='utf-8'><title>{escape(table)}</title><style>body{{font:14px system-ui;margin:32px}}table{{border-collapse:collapse}}th,td{{padding:6px 12px;border-bottom:1px solid #d9dfea;text-align:left}}th{{position:sticky;top:0;background:#22356f;color:#fff}}</style>{body}", encoding="utf-8")
        elif fmt == "md":
            path.write_text(df.to_markdown(index=False) + "\n", encoding="utf-8")
        else:
            raise UserError("This format is not supported.")
    except UserError:
        raise
    except Exception as e:
        raise UserError(f"The table could not be saved as {FORMATS.get(fmt, (fmt,))[0]}. ({str(e).splitlines()[0]})") from None


def script_text(ws: Workspace, ds: Dataset) -> str:
    head = f'"""{ds.name}: cleaned and shaped with Nuqta on {time.strftime("%d %B %Y")}.\n\nRun this next to your data files: python {safe_name(ds.var)}.py\nNeeds: pip install pandas numpy openpyxl duckdb scikit-learn\n"""\n\nimport numpy as np\nimport pandas as pd\n'
    parts = [f"\n# {' '.join(t.split())}\n{c}\n" for t, c in ws.script(ds)]
    return head + "".join(parts) + f"\n# Save the result\ndf.to_csv({ds.var + '_clean.csv'!r}, index=False)\nprint(df.shape)\n"


def notebook(ws: Workspace, ds: Dataset) -> str:
    def md(t: str) -> dict:
        return {"cell_type": "markdown", "metadata": {}, "source": t}

    def code(t: str) -> dict:
        return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t}

    cells = [md(f"# {ds.name}\nMade with Nuqta."), code("import matplotlib.pyplot as plt\nimport numpy as np\nimport pandas as pd\nimport seaborn as sns")]
    for title, body in ws.script(ds):
        cells += [md(f"### {' '.join(title.split())}"), code(body)]
    cells.append(code("df.head()"))
    for i, c in enumerate(cells):
        c["id"] = f"cell-{i}"
    return json.dumps({"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}, indent=1)


def recipe(ds: Dataset) -> str:
    return json.dumps({"nuqta": "recipe", "version": 1, "name": ds.name, "steps": [{"op": s.op, "params": s.params, "title": s.title} for s in ds.steps[: ds.cursor]]}, indent=2, ensure_ascii=False, default=str)
