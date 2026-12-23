"""Column summaries for the grid and the health check that suggests what to fix."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import numpy as np
import pandas as pd


from .core import cell, human, is_dateonly, kind_of, plural
from .ops.clean import BLANKS, guess_type, number_date_mode

SPARK = 14


def column_profile(s: pd.Series, name: str) -> dict[str, Any]:
    """Everything the UI needs to describe one column."""
    kind, n = kind_of(s), len(s)
    v = s.dropna()
    missing = n - len(v)
    out: dict[str, Any] = {"name": name, "kind": kind, "dtype": str(s.dtype), "missing": missing, "missing_pct": round(missing / n * 100, 2) if n else 0}
    try:
        out["unique"] = int(v.nunique())
    except TypeError:
        out["unique"] = int(v.astype(str).nunique())
    if v.empty:
        out["spark"] = []
        return out

    if kind == "number":
        x = v.astype("float64")
        finite = x[np.isfinite(x)]
        out["infinite"] = len(x) - len(finite)
        x = finite  # one infinite value would make every average useless
        out.update(mean=cell(x.mean()), median=cell(x.median()), min=cell(x.min()), max=cell(x.max()), sum=cell(x.sum()), std=cell(x.std()),
                   q1=cell(x.quantile(0.25)), q3=cell(x.quantile(0.75)), zeros=int((x == 0).sum()), negatives=int((x < 0).sum()),
                   whole=bool((finite % 1 == 0).all()))
        if len(finite) and finite.min() < finite.max():
            counts, edges = np.histogram(finite, bins=SPARK)
            out["spark"], out["edges"] = counts.tolist(), [float(e) for e in edges]
        else:
            out["spark"] = [len(finite)]
        spread = out["q3"] - out["q1"] if len(finite) else 0
        out["outliers"] = int(((x < out["q1"] - 1.5 * spread) | (x > out["q3"] + 1.5 * spread)).sum()) if spread and spread > 0 else 0
    elif kind == "date":
        out.update(min=cell(v.min()), max=cell(v.max()), date_only=is_dateonly(v), days=int((v.max() - v.min()).days))
        if out["date_only"]:
            out["min"], out["max"] = out["min"][:10], out["max"][:10]
        ticks = v.astype("datetime64[s]").astype("int64")
        out["spark"] = np.histogram(ticks, bins=SPARK)[0].tolist() if ticks.min() < ticks.max() else [len(v)]
    elif kind == "bool":
        yes = int(v.astype(bool).sum())
        out.update(true=yes, false=len(v) - yes)
        out["spark"] = [yes, len(v) - yes]
    if kind == "number":  # 31, not 31.0
        top = v.value_counts().head(8)
        top.index = [f"{float(k):.15g}" for k in top.index]
    else:
        top = v.astype(str).value_counts().head(8) if kind != "date" else v.value_counts().head(8)
    out["top"] = [{"value": cell(k)[:10] if kind == "date" and out.get("date_only") else cell(k), "count": int(c)} for k, c in top.items()]
    out["mode"] = out["top"][0]["value"] if out["top"] else None
    if kind == "text":
        length = v.astype(str).str.len()
        out.update(shortest=int(length.min()), longest=int(length.max()))
        out["spark"] = [t["count"] for t in out["top"]]
    return out


def profile(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [column_profile(df[c], c) for c in df.columns]


# ------------------------------------------------------------------ health check


def _fingerprint(v: str) -> str:
    v = unicodedata.normalize("NFKD", v.casefold())
    v = "".join(ch for ch in v if not unicodedata.combining(ch))
    return re.sub(r"[\W_]+", "", v)


def similar_values(s: pd.Series, limit: int = 400) -> list[dict[str, str]]:
    """Spellings that differ only by case, spaces or punctuation, mapped to the most common one."""
    counts = s.dropna().astype(str).value_counts()
    if not 1 < len(counts) <= limit:
        return []
    groups: dict[str, list[str]] = {}
    for value in counts.index:
        key = _fingerprint(value)
        if key:
            groups.setdefault(key, []).append(value)
    pairs = []
    for values in groups.values():
        if len(values) > 1:
            # Prefer the commonest spelling; on a tie, one that looks properly written.
            best = max(values, key=lambda x: (counts[x], x == x.strip(), x == x.title(), x))
            pairs += [{"from": x, "to": best.strip()} for x in values if x != best.strip()]
    return pairs


def health(df: pd.DataFrame, cols: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Problems found in the data, each with a ready-made fix."""
    cols = cols if cols is not None else profile(df)
    n, issues = len(df), []

    def add(id: str, level: str, title: str, detail: str, op: str, params: dict, label: str, safe: bool = False, column: str | None = None, count: int = 0):
        issues.append({"id": id, "level": level, "title": title, "detail": detail, "column": column, "count": count,
                       "fix": {"op": op, "params": params, "label": label}, "safe": safe})

    if n == 0:
        return {"issues": [], "score": 0, "parts": []}

    # -- the whole table
    try:
        dupes = int(df.duplicated().sum())
    except TypeError:
        dupes = int(df.astype(str).duplicated().sum())
    if dupes:
        add("dupes", "high", f"{plural(dupes, 'duplicate row')}", "These rows are exact copies of earlier ones.", "drop_duplicates", {"columns": [], "keep": "first"}, "Remove copies", safe=True, count=dupes)
    messy = [c for c in df.columns if c != c.strip() or re.search(r"\s{2,}|[^\w\s]", c)]
    if messy:
        add("names", "low", f"{plural(len(messy), 'column name')} with spaces or symbols", ", ".join(f"“{c}”" for c in messy[:3]) + (" and more" if len(messy) > 3 else ""), "clean_names", {"style": "snake"}, "Tidy names", safe=False)

    bad_type = 0
    for c in cols:
        name, s = c["name"], df[c["name"]]
        if c["missing"] == n:
            add(f"empty:{name}", "high", f"{name} is completely empty", "No row has a value here.", "drop_columns", {"columns": [name]}, "Remove column", safe=True, column=name, count=n)
            continue
        if c["kind"] == "text":
            v = s.dropna().astype(str)
            low = v.str.strip().str.lower()
            hidden = int(low.isin(BLANKS).sum())
            if hidden:
                shown = ", ".join(f"“{x}”" if x else "blank" for x in v[low.isin(BLANKS)].str.strip().value_counts().index[:3])
                add(f"blank:{name}", "medium", f"{name} hides {plural(hidden, 'gap')}", f"Written as {shown}.", "blanks_to_missing", {"columns": [name], "words": ", ".join(b for b in BLANKS if b)}, "Mark as missing", safe=True, column=name, count=hidden)
            spaces = int((v != v.str.strip()).sum() + v.str.strip().str.contains(r"\s{2,}", regex=True).sum())
            if spaces:
                add(f"space:{name}", "medium", f"{name} has extra spaces", f"{plural(spaces, 'cell')} with spaces around or doubled inside.", "trim_spaces", {"columns": [name], "inner": True}, "Trim", safe=True, column=name, count=spaces)
            real = s.mask(s.astype(str).str.strip().str.lower().isin(BLANKS)) if hidden else s
            better = guess_type(real)
            if better:
                bad_type += 1
                word = {"number": "numbers", "date": "dates", "bool": "yes/no values"}[better]
                add(f"type:{name}", "high", f"{name} is {word} stored as text", f"For example “{v.iloc[0]}”. Charts and totals need real {word}.", "change_type", {"columns": [name], "to": better, "date_order": "auto"}, f"Turn into {word}", safe=True, column=name)
            else:
                pairs = similar_values(s.astype(object).where(s.isna(), s.astype(str).str.strip()))
                if pairs:
                    eg = pairs[0]
                    add(f"similar:{name}", "medium", f"{name} has the same value spelled differently", f"“{eg['from']}” and “{eg['to']}”" + (f", plus {len(pairs) - 1} more." if len(pairs) > 1 else "."), "map_values", {"column": name, "pairs": pairs}, "Merge spellings", safe=True, column=name, count=len(pairs))
        elif c["kind"] == "number" and re.search(r"(^|[_\s])(date|dob|timestamp|datetime)([_\s]|$)", name, re.I) and number_date_mode(s) in ("ymd", "excel", "unix_s", "unix_ms"):
            bad_type += 1
            add(f"type:{name}", "medium", f"{name} is a date stored as a number", f"For example {human(s.dropna().iloc[0])}.", "change_type", {"columns": [name], "to": "date", "date_order": "auto"}, "Turn into dates", column=name)
        if c.get("infinite"):
            add(f"inf:{name}", "high", f"{name} has {plural(c['infinite'], 'infinite value')}", "They usually come from dividing by zero, and they break averages.", "infinite_to_missing", {"columns": [name]}, "Mark as missing", safe=True, column=name, count=c["infinite"])
        if c["missing"]:
            pct = c["missing_pct"]
            if pct > 60:
                add(f"gap:{name}", "high", f"{name} is {pct:.0f}% missing", "Most rows have no value. Filling it would mostly be guessing.", "drop_columns", {"columns": [name]}, "Remove column", column=name, count=c["missing"])
            else:
                method = "median" if c["kind"] == "number" else "mode" if c["kind"] in ("text", "bool") else "ffill"
                add(f"gap:{name}", "high" if pct >= 5 else "medium", f"{name} has {plural(c['missing'], 'missing value')}", f"{pct:g}% of rows.", "fill_missing", {"columns": [name], "method": method}, "Fill", column=name, count=c["missing"])
        if c["unique"] == 1 and c["missing"] == 0 and n > 1:
            add(f"same:{name}", "low", f"{name} is the same in every row", f"Always “{c['top'][0]['value']}”, so it adds nothing to an analysis.", "drop_columns", {"columns": [name]}, "Remove column", column=name)
        if c.get("outliers") and not re.search(r"(^|_|\s)id$", name, re.I) and c["unique"] > 10 and c["outliers"] / n < 0.1:
            add(f"outlier:{name}", "low", f"{name} has {plural(c['outliers'], 'outlier')}", f"Usual range is {human(c['q1'] - 1.5 * (c['q3'] - c['q1']))} to {human(c['q3'] + 1.5 * (c['q3'] - c['q1']))}; the data runs {human(c['min'])} to {human(c['max'])}.", "outliers", {"columns": [name], "method": "iqr", "k": 1.5, "action": "cap"}, "Handle", column=name, count=c["outliers"])

    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: order[i["level"]])
    cells = n * max(1, len(cols))
    gaps = sum(c["missing"] for c in cols) + sum(i["count"] for i in issues if i["id"].startswith("blank:"))
    parts = [{"label": "Cells filled in", "value": round((1 - gaps / cells) * 100, 1)},
             {"label": "Rows that are unique", "value": round((1 - dupes / n) * 100, 1)},
             {"label": "Columns with the right type", "value": round((1 - bad_type / max(1, len(cols))) * 100, 1)}]
    # Floor, so 100 always means nothing is left to fix in these three measures.
    return {"issues": issues, "score": int(sum(p["value"] for p in parts) / 3), "parts": parts}


def quick_kinds(df: pd.DataFrame) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in df.columns:
        k = kind_of(df[c])
        out[k] = out.get(k, 0) + 1
    return out


__all__ = ["column_profile", "health", "profile", "quick_kinds", "similar_values"]
