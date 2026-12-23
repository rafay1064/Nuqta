"""Shared building blocks: errors, column kinds, literals, code execution, JSON cells.

The central idea of the app lives here. Every button builds a small piece of
pandas code and that exact code is what runs. The script a user exports is
therefore the script that produced their data, not a reconstruction of it.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import warnings
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as pt

if int(pd.__version__.split(".")[0]) < 3:
    # Undo history keeps many frames alive; copy-on-write lets them share columns.
    pd.options.mode.copy_on_write = True


class UserError(Exception):
    """A problem the user can fix. The message is shown as it is written."""


# --------------------------------------------------------------------------- kinds


def kind_of(s: pd.Series) -> str:
    """The plain-language type of a column: number, text, date, bool or duration."""
    t = s.dtype
    if isinstance(t, pd.CategoricalDtype):
        return "text"
    if pt.is_bool_dtype(t):
        return "bool"
    if pt.is_datetime64_any_dtype(t):
        return "date"
    if pt.is_timedelta64_dtype(t):
        return "duration"
    if pt.is_numeric_dtype(t):
        return "number"
    if pt.is_object_dtype(t) and len(s) and pt.infer_dtype(s, skipna=True) == "boolean":
        return "bool"
    return "text"


def cols_of(df: pd.DataFrame, *kinds: str) -> list[str]:
    return [c for c in df.columns if kind_of(df[c]) in kinds]


KIND_WORDS = {"number": "numbers", "text": "text", "date": "dates", "bool": "yes/no values", "duration": "durations"}


def need(df: pd.DataFrame, cols: Any, *kinds: str, label: str = "column") -> list[str]:
    """Check that the picked columns exist (and have the right kind)."""
    names = [cols] if isinstance(cols, str) else list(cols or [])
    names = [c for c in names if c != ""]
    if not names:
        raise UserError("Choose at least one column." if label == "columns" else f"Choose the {label}." if label.startswith(("first", "second", "start", "end")) else f"Choose a {label} first.")
    for c in names:
        if c not in df.columns:
            raise UserError(f"There is no column called “{c}” in this data.")
        if kinds and kind_of(df[c]) not in kinds:
            want = " or ".join(KIND_WORDS[k] for k in kinds)
            raise UserError(f"“{c}” holds {KIND_WORDS[kind_of(df[c])]}, but this needs {want}. Change its type first.")
    return names


# ------------------------------------------------------------------------ literals


def lit(v: Any) -> str:
    """Write a value as Python source."""
    if isinstance(v, np.generic):
        v = v.item()
    if v is None:
        return "None"
    if isinstance(v, pd.Timestamp):
        text = str(v)
        return f"pd.Timestamp({text.removesuffix(' 00:00:00')!r})"
    if isinstance(v, float):
        if math.isnan(v):
            return "np.nan"
        if math.isinf(v):
            return "np.inf" if v > 0 else "-np.inf"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(lit(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{lit(k)}: {lit(x)}" for k, x in v.items()) + "}"
    return repr(v)


def ref(col: str, frame: str = "df") -> str:
    return f"{frame}[{col!r}]"


def number(value: Any, what: str = "value") -> int | float:
    """Read a number the way people type them: 1,200 or 12.5 or -3."""
    if isinstance(value, bool) or value is None or value == "":
        raise UserError(f"Type a number for {what}.")
    if isinstance(value, (int, float)):
        f = float(value)
    else:
        try:
            f = float(str(value).replace(",", "").replace(" ", ""))
        except ValueError:
            raise UserError(f"“{value}” is not a number.") from None
    if math.isnan(f) or math.isinf(f):
        raise UserError(f"“{value}” is not a usable number.")
    if f.is_integer() and abs(f) < 2**53 and "." not in str(value) and "e" not in str(value).lower():
        return int(f)
    return f


def whole(value: Any, what: str = "value", low: int | None = None, high: int | None = None) -> int:
    n = number(value, what)
    if float(n) != int(n):
        raise UserError(f"{what[:1].upper() + what[1:]} must be a whole number.")
    n = int(n)
    if low is not None and n < low:
        raise UserError(f"{what[:1].upper() + what[1:]} must be at least {low}.")
    if high is not None and n > high:
        raise UserError(f"{what[:1].upper() + what[1:]} can be at most {high:,}.")
    return n


TRUE_WORDS = {"true", "yes", "y", "t", "1", "on"}
FALSE_WORDS = {"false", "no", "n", "f", "0", "off"}


def typed(value: Any, s: pd.Series, col: str) -> Any:
    """Turn something the user typed into a value that fits the column."""
    kind = kind_of(s)
    if kind == "number":
        try:
            return number(value, f"“{col}”")
        except UserError:
            raise UserError(f"“{col}” holds numbers, so “{value}” does not fit. Type a number, or change the column to text first.") from None
    if kind == "date":
        try:
            stamp = pd.Timestamp(str(value))
        except (ValueError, TypeError):
            raise UserError(f"“{col}” holds dates, so “{value}” does not fit. Use a date such as 2024-03-31.") from None
        if stamp is pd.NaT:
            raise UserError(f"Type a date for “{col}”, such as 2024-03-31.")
        return stamp
    if kind == "bool":
        word = str(value).strip().lower()
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
        raise UserError(f"“{col}” holds yes/no values. Type true or false.")
    if kind == "duration":
        try:
            return pd.Timedelta(str(value))
        except ValueError:
            raise UserError(f"“{value}” is not a duration.") from None
    return "" if value is None else str(value)


def unique_name(taken: Any, name: str) -> str:
    """A column name that does not collide with an existing one."""
    names = set(map(str, taken))
    name = str(name).strip() or "column"
    if name not in names:
        return name
    n = 2
    while f"{name}_{n}" in names:
        n += 1
    return f"{name}_{n}"


def identifier(name: str, taken: Any = ()) -> str:
    """A safe variable / SQL table name made from a file name."""
    import keyword

    base = re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower() or "data"
    if base[0].isdigit():
        base = f"data_{base}"
    if keyword.iskeyword(base) or base in RESERVED:
        base = f"{base}_data"
    base = base[:48]
    out, n = base, 2
    while out in set(taken):
        out, n = f"{base}_{n}", n + 1
    return out


RESERVED = {
    "df", "pd", "np", "plt", "sns", "stats", "duckdb", "con", "fig", "ax", "print", "len", "list", "dict", "str",
    "table", "select", "from", "where", "group", "order", "by", "join", "union", "all", "user", "column", "values",
    "index", "date", "time", "timestamp", "data", "case", "when", "then", "else", "end", "limit", "json", "re", "sample",
    "min", "max", "sum", "range", "set", "map", "filter", "sorted", "abs", "round", "type", "id", "int", "float", "bool",
}


# ----------------------------------------------------------------------- execution


def run_code(code: str, df: pd.DataFrame | None, others: dict[str, pd.DataFrame] | None = None) -> dict[str, Any]:
    """Run generated code and return its namespace. `df` is never changed in place."""
    ns: dict[str, Any] = {"pd": pd, "np": np}
    for name, frame in (others or {}).items():
        ns[name] = frame.copy(deep=False)
    if df is not None:
        ns["df"] = df.copy(deep=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        exec(compile(code, "<nuqta step>", "exec"), ns)
    return ns


def explain(err: BaseException) -> str:
    """Turn a pandas error into something a person can act on."""
    if isinstance(err, UserError):
        return str(err)
    text = str(err).strip().split("\n")[0]
    if isinstance(err, MemoryError):
        return "There is not enough memory for this. Try it on fewer rows or columns."
    if isinstance(err, KeyError):
        return f"Could not find {text}. The column may have been renamed or removed."
    if "not supported between instances" in text:
        return "This column mixes text and numbers, so it cannot be compared or sorted. Change its type first."
    if isinstance(err, re.error):
        return f"The pattern is not valid: {text}."
    return text or err.__class__.__name__


def tidy(df: Any) -> tuple[pd.DataFrame, str]:
    """Bring a result back to a flat table; returns the code that was needed to do so."""
    extra: list[str] = []
    if isinstance(df, pd.Series):
        df = df.to_frame(name=df.name if df.name is not None else "value")
        extra.append("df = df.to_frame(name=df.name if df.name is not None else 'value')")
    if not isinstance(df, pd.DataFrame):
        raise UserError("The result is not a table. `df` must be a DataFrame at the end.")
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy(deep=False)
        df.columns = ["_".join(str(p) for p in col if str(p) != "") for col in df.columns]
        extra.append("df.columns = ['_'.join(str(p) for p in col if str(p) != '') for col in df.columns]")
    if not (isinstance(df.index, pd.RangeIndex) and df.index.start == 0 and df.index.step == 1 and df.index.name is None):
        named = any(n is not None for n in df.index.names)
        clash = named and any(n in df.columns for n in df.index.names)
        drop = not named or clash
        df = df.reset_index(drop=drop)
        extra.append(f"df = df.reset_index({'drop=True' if drop else ''})")
    if df.columns.name is not None:
        df = df.rename_axis(columns=None)
        extra.append("df = df.rename_axis(columns=None)")
    names = [str(c).strip() if not (isinstance(c, float) and math.isnan(c)) else "" for c in df.columns]
    clean: list[str] = []
    seen: set[str] = set()
    for i, n in enumerate(names):
        n = n or f"column_{i + 1}"
        if n in seen:
            k = 2
            while f"{n}_{k}" in seen or f"{n}_{k}" in names:
                k += 1
            n = f"{n}_{k}"
        seen.add(n)
        clean.append(n)
    if clean != list(df.columns):
        df = df.copy(deep=False)
        df.columns = clean
        extra.append(f"df.columns = {clean!r}")
    return df, "\n".join(extra)


# ---------------------------------------------------------------------- JSON cells

MAX_CELL = 2000


def cell(v: Any) -> Any:
    """One value, ready for JSON."""
    if v is None or v is pd.NaT or v is pd.NA:
        return None
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v if abs(v) < 2**53 else str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return None
        if math.isinf(v):
            return "∞" if v > 0 else "-∞"
        return v
    if isinstance(v, str):
        return v if len(v) <= MAX_CELL else v[:MAX_CELL] + "…"
    if isinstance(v, (pd.Timestamp, dt.datetime)):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, (dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, pd.Timedelta):
        return str(v)
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, bytes):
        return f"<{len(v)} bytes>"
    if isinstance(v, np.ndarray):
        return cell(json.dumps(v.tolist(), default=str))
    if isinstance(v, (list, dict, tuple, set)):
        return cell(json.dumps(list(v) if isinstance(v, set) else v, default=str, ensure_ascii=False))
    return cell(str(v))


def is_dateonly(s: pd.Series) -> bool:
    """True when a date column carries no time of day."""
    if not pt.is_datetime64_any_dtype(s.dtype):
        return False
    v = s.dropna()
    return bool((v == v.dt.normalize()).all()) if len(v) else True


def table(df: pd.DataFrame, limit: int | None = None) -> dict[str, Any]:
    """A frame as column descriptions plus rows."""
    head = df if limit is None else df.head(limit)
    columns, data = [], []
    for i, name in enumerate(df.columns):
        s = head.iloc[:, i]
        kind = kind_of(s)
        values = [cell(v) for v in s.tolist()]
        if kind == "date" and is_dateonly(s):
            values = [v[:10] if isinstance(v, str) else v for v in values]
        columns.append({"name": str(name), "kind": kind})
        data.append(values)
    rows = [list(r) for r in zip(*data)] if data else []
    return {"columns": columns, "rows": rows, "total": int(len(df))}


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n:,} {word if n == 1 else (many or word + 's')}"


def human(v: Any) -> str:
    """A number for a sentence: 1,234.5 rather than 1234.5000000001."""
    if v is None or v is pd.NaT or (isinstance(v, float) and math.isnan(v)):
        return "–"
    if isinstance(v, (pd.Timestamp, dt.datetime)):
        return str(v).removesuffix(" 00:00:00")
    if isinstance(v, (bool, np.bool_)):
        return "true" if v else "false"
    if isinstance(v, (int, np.integer)):
        return f"{int(v):,}"
    if isinstance(v, (float, np.floating)):
        f = float(v)
        if math.isinf(f):
            return "∞"
        if f.is_integer() and abs(f) < 1e15:
            return f"{int(f):,}"
        if abs(f) >= 1000:
            return f"{f:,.1f}"
        if abs(f) >= 1:
            return f"{f:,.2f}"
        return f"{f:.3g}"
    return str(v)
