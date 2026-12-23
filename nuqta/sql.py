"""SQL over every open table, powered by DuckDB."""

from __future__ import annotations

import re
import time
from typing import Any

import pandas as pd

from .core import UserError, table

WRITES = re.compile(r"^\s*(update|delete\s+from|insert\s+into|alter\s+table|merge\s+into)\s+(?:only\s+)?\"?([\w ]+?)\"?(?=[\s(;]|$)", re.I)


def _strip(sql: str) -> str:
    return re.sub(r"/\*.*?\*/", " ", re.sub(r"--[^\n]*", " ", sql), flags=re.S).strip().rstrip(";").strip()


def write_target(query: str) -> str | None:
    """The table a single UPDATE / DELETE / INSERT / ALTER statement changes."""
    m = WRITES.match(_strip(query))
    return m.group(2).strip().lower() if m else None


def connect(frames: dict[str, pd.DataFrame]):
    import duckdb

    con = duckdb.connect(config={"enable_external_access": "false"})  # queries see the open tables, never the disk
    con.execute("SET python_enable_replacements = false")
    for name, df in frames.items():
        con.register(name, df)
    return con


def friendly(err: Exception) -> str:
    text = re.sub(r"\n+LINE \d+:.*", "", str(err), flags=re.S).strip()
    text = re.sub(r"^(\w+ )?Error:\s*", "", text)
    line = re.search(r"LINE (\d+):", str(err))
    return text + (f" (line {line.group(1)})" if line else "")


def run(query: str, frames: dict[str, pd.DataFrame], limit: int | None = 1000) -> dict[str, Any]:
    """Run a read-only query and return up to `limit` rows for the screen."""
    import duckdb

    if not _strip(query):
        raise UserError("Write a query first.")
    start = time.perf_counter()
    con = connect(frames)
    try:
        rel = con.execute(query)
        df = rel.df() if rel.description else pd.DataFrame()
    except duckdb.Error as e:
        raise UserError(friendly(e)) from None
    finally:
        con.close()
    out = table(df, limit)
    out["ms"] = round((time.perf_counter() - start) * 1000, 1)
    out["frame"] = df
    return out


def used_tables(query: str, names: Any) -> list[str]:
    text = _strip(query).lower()
    return [n for n in names if re.search(rf'(?<![\w.]){re.escape(n.lower())}(?!\w)', text)]


def step_code(query: str, name: str, others: dict[str, pd.DataFrame]) -> str:
    """Code that replaces a table with the outcome of a query on it."""
    if not _strip(query):
        raise UserError("Write a query first.")
    lines = ["import duckdb", "con = duckdb.connect(config={'enable_external_access': 'false'})"]
    text = query.strip().rstrip(";")
    body = f'"""\n{text}\n"""' if '"""' not in text and "\\" not in text else repr(text)
    for o in used_tables(query, others):
        lines.append(f"con.register({o!r}, {o})")
    if write_target(query):
        lines += ["con.register('_source', df)", f'con.execute(\'CREATE TABLE "{name}" AS SELECT * FROM _source\')', f"con.execute({body})", f"df = con.table({name!r}).df()"]
    else:
        lines += [f"con.register({name!r}, df)", f"df = con.execute({body}).df()"]
    return "\n".join(lines + ["con.close()"])
