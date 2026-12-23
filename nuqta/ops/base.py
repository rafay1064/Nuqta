"""The registry of data-changing buttons, the form fields they use, and shared code helpers.

An operation is a list of form fields (the UI draws them) and a function that
turns the filled-in form into pandas code. Add a new button by adding a function.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd
from pandas.api import types as pt

from ..core import UserError, kind_of, lit, need, ref, typed, unique_name

Params = dict[str, Any]


@dataclass
class Op:
    id: str
    title: str
    area: str  # clean or shape
    group: str
    icon: str
    blurb: str
    fields: list[dict[str, Any]]
    build: Callable[..., str]
    keywords: str = ""
    hidden: bool = False
    describe: Callable[[Params], str] | None = None
    new_table: bool = False  # the UI offers to save the result as a separate table

    def spec(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("id", "title", "area", "group", "icon", "blurb", "fields", "keywords", "new_table")}


OPS: dict[str, Op] = {}


def op(id: str, title: str, where: str, icon: str, blurb: str, fields: list[dict], keywords: str = "", **kw: Any):
    area, group = where.split("/")

    def wrap(fn: Callable[..., str]) -> Callable[..., str]:
        OPS[id] = Op(id, title, area, group, icon, blurb, fields, fn, keywords, **kw)
        return fn

    return wrap


# ------------------------------------------------------------------- form fields


def f(type: str, name: str, label: str, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"type": type, "name": name, "label": label}
    if isinstance(kw.get("kinds"), str):
        kw["kinds"] = kw["kinds"].split()
    if "options" in kw:
        kw["options"] = [o if isinstance(o, dict) else dict(zip(("value", "label", "hint", "kinds"), o)) for o in kw["options"]]
    out.update(kw)
    return out


def column(name="column", label="Column", **kw):
    return f("column", name, label, **kw)


def columns(name="columns", label="Columns", **kw):
    return f("columns", name, label, **kw)


def choice(name, label, options, **kw):
    kw.setdefault("default", options[0]["value"] if isinstance(options[0], dict) else options[0][0])
    return f("choice", name, label, options=options, **kw)


def new_name(label="New column name", name="name", **kw):
    kw.setdefault("placeholder", "Named for you if left empty")
    kw.setdefault("optional", True)
    return f("text", name, label, **kw)


AGGS = [("sum", "Total"), ("mean", "Average"), ("median", "Median"), ("min", "Smallest"), ("max", "Largest"),
        ("count", "Count of values"), ("nunique", "Count of different values"), ("std", "Standard deviation"),
        ("first", "First"), ("last", "Last")]
AGG_WORDS = dict(AGGS)
AGG_ANY = {"count", "nunique", "first", "last", "min", "max"}
NEW_OR_REPLACE = choice("into", "Put the result in", [("new", "A new column"), ("replace", "The same column")], style="segment")


# ------------------------------------------------------------------ code helpers


def loop(cols: list[str], body: str) -> str:
    """`body` uses `df[col]`. One column is written plainly, several become a loop."""
    if len(cols) == 1 and "{col}" not in body:
        return body.replace("[col]", f"[{cols[0]!r}]").replace(", col]", f", {cols[0]!r}]")
    lines = "\n".join("    " + ln for ln in body.split("\n"))
    return f"for col in {cols!r}:\n{lines}"


def as_text(df: pd.DataFrame, cols: list[str]) -> str:
    """Columns mixing text and numbers lose values under `.str`; make them text first."""
    mixed = [c for c in cols
             if (pt.is_object_dtype(df[c].dtype) and pt.infer_dtype(df[c], skipna=True) not in ("string", "empty"))
             or isinstance(df[c].dtype, pd.CategoricalDtype)]
    return loop(mixed, "df[col] = df[col].astype(str).where(df[col].notna())") + "\n" if mixed else ""


def target(df: pd.DataFrame, p: Params, col: str, suffix: str) -> str:
    if p.get("into") == "replace":
        return col
    return unique_name(df.columns, (p.get("name") or "").strip() or f"{col}_{suffix}")


def ordered(p: Params, df: pd.DataFrame) -> tuple[str, str]:
    """Run a row-order calculation in date/number order without re-sorting the table."""
    if p.get("order_by"):
        need(df, p["order_by"])
        return f"ordered = df.sort_values({p['order_by']!r}, kind='stable')\n", "ordered"
    return "", "df"


def by(df: pd.DataFrame, p: Params, name: str = "group_by") -> list[str]:
    g = p.get(name) or []
    g = [c for c in ([g] if isinstance(g, str) else g) if c]
    return need(df, g, label="columns") if g else []


def gb(groups: list[str]) -> str:
    return f".groupby({(groups if len(groups) > 1 else groups[0])!r}, dropna=False, observed=True)"


def names(cols: Any, most: int = 3) -> str:
    cols = [cols] if isinstance(cols, str) else [str(c) for c in (cols or [])]
    return ", ".join(cols[:most]) + (f" and {len(cols) - most} more" if len(cols) > most else "")


# ------------------------------------------------------------------- conditions

KIND_OPS = {
    "text": ["eq", "ne", "contains", "not_contains", "starts", "ends", "in", "not_in", "regex", "missing", "present"],
    "number": ["eq", "ne", "gt", "ge", "lt", "le", "between", "in", "not_in", "missing", "present"],
    "date": ["eq", "ne", "gt", "ge", "lt", "le", "between", "missing", "present"],
    "bool": ["eq", "missing", "present"],
    "duration": ["gt", "lt", "missing", "present"],
}
OP_WORDS = {"eq": "is", "ne": "is not", "gt": "is more than", "ge": "is at least", "lt": "is less than", "le": "is at most",
            "between": "is between", "contains": "contains", "not_contains": "does not contain", "starts": "starts with",
            "ends": "ends with", "in": "is one of", "not_in": "is none of", "regex": "matches the pattern",
            "missing": "is missing", "present": "is filled in"}


def split_list(v: Any) -> list[str]:
    parts = v if isinstance(v, list) else str(v or "").split(",")
    return [str(x).strip() for x in parts if str(x).strip()]


def one_condition(c: dict[str, Any], df: pd.DataFrame, frame: str = "df") -> str:
    col = need(df, c.get("column") or "", label="column for the condition")[0]
    s, o, v = df[col], c.get("op") or "eq", c.get("value")
    kind, x = kind_of(s), ref(col, frame)
    if o not in KIND_OPS[kind]:
        raise UserError(f"“{OP_WORDS.get(o, o)}” does not work on “{col}”, which holds {'yes/no values' if kind == 'bool' else kind}.")
    if o == "missing":
        return f"{x}.isna()"
    if o == "present":
        return f"{x}.notna()"
    if kind == "text":
        t = x if isinstance(s.dtype, pd.StringDtype) else f"{x}.astype(str)"
        text = "" if v is None else str(v)
        if o in ("contains", "not_contains", "starts", "ends", "regex") and text == "":
            raise UserError("Type the text to look for.")
        if o == "contains":
            return f"{t}.str.contains({text!r}, case=False, regex=False, na=False)"
        if o == "not_contains":
            return f"~{t}.str.contains({text!r}, case=False, regex=False, na=False)"
        if o == "starts":
            return f"{t}.str.startswith({text!r}, na=False)"
        if o == "ends":
            return f"{t}.str.endswith({text!r}, na=False)"
        if o == "regex":
            re.compile(text)
            return f"{t}.str.contains({text!r}, regex=True, na=False)"
    if o in ("in", "not_in"):
        values = [typed(i, s, col) for i in split_list(v)]
        if not values:
            raise UserError("Type the values, separated by commas.")
        return f"{'~' if o == 'not_in' else ''}{x}.isin({lit(values)})"
    if v is None or str(v) == "":
        raise UserError(f"Type a value to compare “{col}” with.")
    if o == "between":
        lo, hi = typed(v, s, col), typed(c.get("value2"), s, col)
        if lo > hi:
            lo, hi = hi, lo
        if kind == "date" and hi == hi.normalize():
            return f"({x} >= {lit(lo)}) & ({x} < {lit(hi + pd.Timedelta(days=1))})"
        return f"{x}.between({lit(lo)}, {lit(hi)})"
    val = typed(v, s, col)
    if kind == "date" and val == val.normalize():
        # A plain day means the whole day, whatever the time of day in the data.
        after = lit(val + pd.Timedelta(days=1))
        if o == "eq":
            return f"{x}.dt.normalize() == {lit(val)}"
        if o == "ne":
            return f"{x}.dt.normalize() != {lit(val)}"
        if o == "gt":
            return f"{x} >= {after}"
        if o == "le":
            return f"{x} < {after}"
    sign = {"eq": "==", "ne": "!=", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}[o]
    return f"{x} {sign} {lit(val)}"


def mask(conds: Any, df: pd.DataFrame, match: str = "all", frame: str = "df") -> str:
    rows = [c for c in (conds or []) if c.get("column")]
    if not rows:
        raise UserError("Add at least one condition.")
    parts = [one_condition(c, df, frame) for c in rows]
    if len(parts) == 1:
        return parts[0]
    return (" | " if match == "any" else " & ").join(f"({x})" for x in parts)


def say_conditions(conds: Any, match: str = "all") -> str:
    out = []
    for c in conds or []:
        if not c.get("column"):
            continue
        o = c.get("op") or "eq"
        tail = "" if o in ("missing", "present") else f" {c.get('value', '')}"
        if o == "between":
            tail += f" and {c.get('value2', '')}"
        out.append(f"{c['column']} {OP_WORDS.get(o, 'is')}{tail}")
    return (" or " if match == "any" else " and ").join(out)


# ----------------------------------------------------------------- aggregation


def agg_parts(df: pd.DataFrame, rows: Any, keys: list[str]) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    for a in rows or []:
        if not a.get("column"):
            continue
        c, how = need(df, a["column"])[0], a.get("how") or "sum"
        if how not in AGG_WORDS:
            raise UserError("Choose how to combine the values.")
        if how not in AGG_ANY:
            need(df, c, "number", *(["bool"] if how in ("sum", "mean") else []))
        out[unique_name([*keys, *out], a.get("name") or f"{c}_{how}")] = (c, how)
    return out


def agg_code(parts: dict[str, tuple[str, str]]) -> str:
    if all(k.isidentifier() for k in parts):
        return ", ".join(f"{k}={v!r}" for k, v in parts.items())
    return "**{" + ", ".join(f"{k!r}: {v!r}" for k, v in parts.items()) + "}"
