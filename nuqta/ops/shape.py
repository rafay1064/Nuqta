"""Shaping: columns, rows, calculations, dates, encoding, reshaping and joins."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ..core import UserError, human, kind_of, lit, need, number, ref, unique_name, whole
from .base import (AGG_WORDS, AGGS, NEW_OR_REPLACE, agg_code, agg_parts, as_text, by, choice, column, columns, f, gb, loop, mask, names,
                   new_name, op, ordered, say_conditions, split_list, target)

# ======================================================================= columns


@op("rename_columns", "Rename columns", "shape/Columns", "PencilLine", "Give columns better names",
    [f("pairs", "pairs", "New names", left="Column", right="New name", left_columns=True)], "rename header title",
    describe=lambda p: "Rename " + names([x.get("from") for x in p.get("pairs") or []]))
def rename_columns(p, df):
    pairs = {x["from"]: str(x.get("to") or "").strip() for x in (p.get("pairs") or []) if x.get("from")}
    pairs = {k: v for k, v in pairs.items() if v and v != k}
    if not pairs:
        raise UserError("Type a new name for at least one column.")
    need(df, list(pairs), label="columns")
    after = [pairs.get(c, c) for c in df.columns]
    if len(set(after)) != len(after):
        twice = next(c for c in after if after.count(c) > 1)
        raise UserError(f"Two columns would be called “{twice}”. Pick a different name.")
    return f"df = df.rename(columns={pairs!r})"


@op("drop_columns", "Remove columns", "shape/Columns", "Trash2", "Delete columns you do not need", [columns()], "delete drop",
    describe=lambda p: f"Remove {names(p.get('columns'))}")
def drop_columns(p, df):
    cols = need(df, p.get("columns"), label="columns")
    if len(set(cols)) == df.shape[1]:
        raise UserError("That would remove every column.")
    return f"df = df.drop(columns={cols!r})"


@op("keep_columns", "Keep only some columns", "shape/Columns", "ListChecks", "Choose columns and their order", [columns(ordered=True)], "select reorder order",
    describe=lambda p: f"Keep {names(p.get('columns'))}")
def keep_columns(p, df):
    return f"df = df[{need(df, p.get('columns'), label='columns')!r}]"


@op("move_column", "Move a column", "shape/Columns", "ArrowLeftRight", "To the front, the end, or next to another",
    [columns(ordered=True), choice("to", "Move to", [("first", "The front"), ("last", "The end"), ("after", "After a column")], style="segment"),
     column("anchor", "After", show={"to": ["after"]})],
    "reorder order position", describe=lambda p: f"Move {names(p.get('columns'))}")
def move_column(p, df):
    cols, to = need(df, p.get("columns"), label="columns"), p.get("to") or "first"
    rest = [c for c in df.columns if c not in cols]
    if to == "first":
        order = cols + rest
    elif to == "last":
        order = rest + cols
    else:
        a = need(df, p.get("anchor") or "", label="column to place it after")[0]
        if a in cols:
            raise UserError("Pick a different column to place it after.")
        i = rest.index(a) + 1
        order = rest[:i] + cols + rest[i:]
    return f"df = df[{order!r}]"


@op("copy_column", "Copy a column", "shape/Columns", "CopyPlus", "Make a second copy to work on", [column(), new_name()], "duplicate",
    describe=lambda p: f"Copy {p.get('column')}")
def copy_column(p, df):
    c = need(df, p.get("column") or "")[0]
    return f"df.insert(df.columns.get_loc({c!r}) + 1, {unique_name(df.columns, p.get('name') or f'{c}_copy')!r}, {ref(c)})"


@op("row_number", "Add row numbers", "shape/Columns", "ListOrdered", "1, 2, 3… for the table or within each group",
    [new_name(default="row_no"), columns("group_by", "Restart for each", optional=True, default="none")], "id index sequence", describe=lambda p: "Add row numbers")
def row_number(p, df):
    g = by(df, p)
    value = f"df{gb(g)}.cumcount() + 1" if g else "range(1, len(df) + 1)"
    return f"df.insert(0, {unique_name(df.columns, p.get('name') or 'row_no')!r}, {value})"


# ========================================================================== rows


@op("filter_rows", "Filter rows", "shape/Rows", "ListFilter", "Keep or remove rows that match your conditions",
    [choice("action", "What to do", [("keep", "Keep matching rows"), ("remove", "Remove matching rows")], style="segment"), f("conditions", "conditions", "Conditions"),
     choice("match", "Rows must match", [("all", "All conditions"), ("any", "Any condition")], style="segment")],
    "where query subset condition",
    describe=lambda p: ("Remove" if p.get("action") == "remove" else "Keep") + f" rows where {say_conditions(p.get('conditions'), p.get('match') or 'all')}")
def filter_rows(p, df):
    m = mask(p.get("conditions"), df, p.get("match") or "all")
    return f"df = df[{'~(' + m + ')' if p.get('action') == 'remove' else m}].reset_index(drop=True)"


@op("sort_rows", "Sort rows", "shape/Rows", "ArrowDownWideNarrow", "By one or more columns", [f("sorts", "sorts", "Sort by")], "order arrange",
    describe=lambda p: f"Sort by {names([s.get('column') for s in p.get('sorts') or [] if s.get('column')])}")
def sort_rows(p, df):
    rows = [s for s in (p.get("sorts") or []) if s.get("column")]
    cols = need(df, [s["column"] for s in rows], label="columns")
    up = [not s.get("desc") for s in rows]
    return f"df = df.sort_values({(cols if len(cols) > 1 else cols[0])!r}, ascending={(up if len(up) > 1 else up[0])!r}, kind='stable').reset_index(drop=True)"


@op("top_n", "Top or bottom rows", "shape/Rows", "Trophy", "The 10 largest, or the best 3 in each city",
    [f("number", "n", "How many", default=10, min=1), choice("side", "Take the", [("top", "Largest"), ("bottom", "Smallest")], style="segment"),
     column("column", "Measured by", kinds="number date"), columns("group_by", "In each", optional=True, default="none")],
    "largest smallest rank best limit", describe=lambda p: f"{'Bottom' if p.get('side') == 'bottom' else 'Top'} {p.get('n', 10)} by {p.get('column')}")
def top_n(p, df):
    c, n, g = need(df, p.get("column") or "", "number", "date")[0], whole(p.get("n", 10), "the count", 1), by(df, p)
    return f"df = df.sort_values({c!r}, ascending={p.get('side') == 'bottom'}, kind='stable'){gb(g) if g else ''}.head({n}).reset_index(drop=True)"


@op("sample_rows", "Take a sample", "shape/Rows", "Dices", "Random rows, or the first or last ones",
    [choice("how", "Take", [("random", "Random rows"), ("share", "Random percent"), ("first", "First rows"), ("last", "Last rows")], style="segment"),
     f("number", "n", "How many", default=100, min=1, show={"how": ["random", "first", "last"]}),
     f("slider", "share", "Percent", min=1, max=100, step=1, default=10, unit="%", show={"how": ["share"]})],
    "random head tail subset", describe=lambda p: "Take a sample")
def sample_rows(p, df):
    how, n = p.get("how") or "random", whole(p.get("n", 100), "the count", 1)
    if how == "share":
        return f"df = df.sample(frac={number(p.get('share', 10)) / 100:g}, random_state=0).sort_index().reset_index(drop=True)"
    return {"random": f"df = df.sample(n=min({n}, len(df)), random_state=0).sort_index().reset_index(drop=True)",
            "first": f"df = df.head({n})", "last": f"df = df.tail({n}).reset_index(drop=True)"}[how]


@op("row_range", "Keep a row range", "shape/Rows", "Rows3", "Cut off title rows, totals or notes",
    [f("number", "start", "First row to keep", default=1, min=1), f("number", "end", "Last row to keep", optional=True, min=1, placeholder="To the end")],
    "slice skip crop", describe=lambda p: f"Keep rows {p.get('start') or 1} to {p.get('end') or 'the end'}")
def row_range(p, df):
    a = whole(p.get("start") or 1, "the first row", 1)
    b = whole(p["end"], "the last row", 1) if p.get("end") not in (None, "") else None
    if b is not None and b < a:
        raise UserError("The last row comes before the first row.")
    return f"df = df.iloc[{a - 1}:{b if b is not None else ''}].reset_index(drop=True)"


@op("shuffle_rows", "Shuffle rows", "shape/Rows", "Shuffle", "Put rows in random order", [], "random order", describe=lambda p: "Shuffle rows")
def shuffle_rows(p, df):
    return "df = df.sample(frac=1, random_state=0).reset_index(drop=True)"


@op("header_from_row", "Use a row as headers", "shape/Rows", "PanelTop", "When the real column names are inside the data",
    [f("number", "row", "Row with the names", default=1, min=1)], "promote header first row", describe=lambda p: f"Use row {p.get('row', 1)} as headers")
def header_from_row(p, df):
    r = whole(p.get("row", 1), "the row", 1, max(1, len(df)))
    return f"df.columns = df.iloc[{r - 1}].astype(str).str.strip().tolist()\ndf = df.iloc[{r}:].reset_index(drop=True)"


# ===================================================================== calculate

MATH = [("add", "A + B", "Add"), ("sub", "A − B", "Subtract"), ("mul", "A × B", "Multiply"), ("div", "A ÷ B", "Divide"), ("pct_of", "A as % of B", "Share or margin"), ("change", "% change", "From B to A"),
        ("pow", "A to the power B", "Exponent"), ("mod", "Remainder", "Left over after dividing"), ("larger", "Larger", "The bigger of the two"), ("smaller", "Smaller", "The lesser of the two")]


@op("math_columns", "Calculate with columns", "shape/Calculate", "Calculator", "price × quantity, profit ÷ sales, and so on",
    [column("a", "Column A", kinds="number"), choice("how", "Do", MATH, style="cards"),
     choice("with", "B is", [("column", "Another column"), ("number", "A number")], style="segment"), column("b", "Column B", kinds="number", show={"with": ["column"]}),
     f("number", "n", "Number", show={"with": ["number"]}, default=1), new_name()],
    "add subtract multiply divide percent arithmetic", describe=lambda p: f"Calculate {p.get('name') or 'a new column'} from {p.get('a')}")
def math_columns(p, df):
    a, how = need(df, p.get("a") or "", "number", label="first column")[0], p.get("how") or "add"
    if (p.get("with") or "column") == "column":
        b = need(df, p.get("b") or "", "number", label="second column")[0]
        y, bn = ref(b), b
    else:
        y = bn = lit(number(p.get("n"), "the number"))
        if how in ("div", "pct_of", "change", "mod") and float(y) == 0:
            raise UserError("Dividing by zero is not possible.")
        y = f"({y})" if y.startswith("-") else y
    x = ref(a)
    word = {"add": "plus", "sub": "minus", "mul": "times", "div": "per", "pct_of": "pct_of", "change": "change_from", "pow": "power", "mod": "mod", "larger": "max", "smaller": "min"}[how]
    name = unique_name(df.columns, p.get("name") or f"{a}_{word}_{bn}")
    expr = {"add": f"{x} + {y}", "sub": f"{x} - {y}", "mul": f"{x} * {y}", "div": f"{x} / {y}", "pct_of": f"{x} / {y} * 100", "change": f"({x} - {y}) / {y} * 100",
            "pow": f"{x}.astype('float64') ** {y}", "mod": f"{x} % {y}", "larger": f"np.maximum({x}, {y})", "smaller": f"np.minimum({x}, {y})"}[how]
    if how in ("div", "pct_of", "change", "mod", "pow"):
        expr = f"({expr}).replace([np.inf, -np.inf], np.nan)"
    return f"{ref(name)} = {expr}"


@op("formula", "Write a formula", "shape/Calculate", "SquareFunction", "Any calculation, such as price * qty - discount",
    [f("formula", "expr", "Formula", placeholder="price * quantity", help="Click a column to insert it. Works with + − * / ** ( ) and sqrt, log, abs, exp."), new_name(placeholder="total")],
    "expression eval computed custom", describe=lambda p: f"{p.get('name') or 'result'} = {p.get('expr')}")
def formula(p, df):
    expr = str(p.get("expr") or "").strip().replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    if not expr:
        raise UserError("Write a formula first.")
    if "@" in expr or "__" in expr or "\n" in expr:
        raise UserError("Use only column names, numbers and math signs in a formula.")
    if re.search(r"(?<![=!<>])=(?!=)", expr):
        raise UserError("Leave out the “=”. Write only the calculation, and put the name in the box below.")
    try:
        df.head(5).eval(expr, engine="python")
    except SyntaxError:
        raise UserError("This formula is not complete. Check the signs and brackets.") from None
    except pd.errors.UndefinedVariableError as e:
        raise UserError(f"{str(e)[:1].upper()}{str(e)[1:]}. Names with spaces need `backticks` around them; click a column to insert it correctly.") from None
    return f"{ref(unique_name(df.columns, p.get('name') or 'result'))} = df.eval({expr!r}, engine='python')"


def _num(v):
    try:
        return number(v)
    except UserError:
        return None


@op("if_column", "IF column", "shape/Calculate", "GitBranch", "If amount is over 1000 then “High”, else “Low”",
    [f("conditions", "conditions", "If"), choice("match", "Must match", [("all", "All conditions"), ("any", "Any condition")], style="segment"),
     f("text", "then", "Then", placeholder="High"), f("text", "other", "Otherwise", placeholder="Low", help="Leave empty for missing.", optional=True), new_name(placeholder="level")],
    "conditional case when else label", describe=lambda p: f"{p.get('name') or 'label'}: “{p.get('then')}” if {say_conditions(p.get('conditions'), p.get('match') or 'all')}")
def if_column(p, df):
    m = mask(p.get("conditions"), df, p.get("match") or "all")
    a, b = p.get("then"), p.get("other")
    if a in (None, ""):
        raise UserError("Type the value to use when the condition is true.")
    na, nb, empty = _num(a), _num(b), b in (None, "")
    name = unique_name(df.columns, p.get("name") or "label")
    if na is not None and (nb is not None or empty):
        return f"{ref(name)} = np.where({m}, {lit(na)}, {'np.nan' if empty else lit(nb)})"
    return f"{ref(name)} = pd.Series(np.where({m}, {str(a)!r}, {'None' if empty else repr(str(b))}), index=df.index)"


FUNCS = [("log", "Log", "Pulls in long tails"), ("log1p", "Log (x + 1)", "Works with zeros"), ("sqrt", "Square root", "Softer than log"), ("square", "Square", "x times x"),
         ("abs", "Without sign", "−5 becomes 5"), ("neg", "Flip the sign", "5 becomes −5"), ("exp", "Exponent", "Undoes a log"), ("inv", "1 ÷ x", "Reciprocal")]
FUNC_WORDS = {k: t for k, t, _ in FUNCS}


@op("transform_number", "Transform numbers", "shape/Calculate", "Sigma", "Log, square root, absolute value and more",
    [columns(kinds="number"), choice("fn", "Apply", FUNCS, style="cards"), NEW_OR_REPLACE], "log sqrt abs power skew",
    describe=lambda p: f"{FUNC_WORDS.get(p.get('fn') or 'log')} of {names(p.get('columns'))}")
def transform_number(p, df):
    cols, fn = need(df, p.get("columns"), "number", label="columns"), p.get("fn") or "log"
    e = {"log": "np.log(df[col].where(df[col] > 0))", "log1p": "np.log1p(df[col].where(df[col] > -1))", "sqrt": "np.sqrt(df[col].where(df[col] >= 0))", "square": "df[col] ** 2", "abs": "df[col].abs()",
         "neg": "-df[col]", "exp": "np.exp(df[col])", "inv": "1 / df[col].replace(0, np.nan)"}[fn]
    return loop(cols, f"df[col] = {e}" if p.get("into") == "replace" else f"df[f'{{col}}_{fn}'] = {e}")


SCALES = [("standard", "Standard", "Average 0, spread 1"), ("minmax", "0 to 1", "Lowest is 0, highest is 1"), ("robust", "Robust", "Uses the median; safe with outliers"), ("maxabs", "−1 to 1", "Divides by the largest size")]


@op("scale", "Scale numbers", "shape/Calculate", "Scaling", "Put columns on the same scale to compare or for ML",
    [columns(kinds="number"), choice("method", "Scale to", SCALES, style="cards"), NEW_OR_REPLACE], "normalize standardize zscore minmax", describe=lambda p: f"Scale {names(p.get('columns'))}")
def scale(p, df):
    cols, m = need(df, p.get("columns"), "number", label="columns"), p.get("method") or "standard"
    for c in cols:
        if df[c].nunique() < 2:
            raise UserError(f"“{c}” has only one value, so it cannot be scaled.")
        if m == "robust" and df[c].quantile(0.75) == df[c].quantile(0.25):
            raise UserError(f"The middle half of “{c}” is all one value, so robust scaling cannot work. Use Standard instead.")
    e = {"standard": "(df[col] - df[col].mean()) / df[col].std()", "minmax": "(df[col] - df[col].min()) / (df[col].max() - df[col].min())",
         "robust": "(df[col] - df[col].median()) / (df[col].quantile(0.75) - df[col].quantile(0.25))", "maxabs": "df[col] / df[col].abs().max()"}[m]
    return loop(cols, f"df[col] = {e}" if p.get("into") == "replace" else f"df[f'{{col}}_scaled'] = {e}")


@op("bin_numbers", "Group numbers into ranges", "shape/Calculate", "Boxes", "Ages into 0–18, 18–35, 35–60",
    [column(kinds="number"), choice("how", "Make ranges", [("width", "Equal width"), ("count", "Equal row counts"), ("custom", "My own limits")], style="segment"),
     f("number", "bins", "How many ranges", default=4, min=2, max=50, show={"how": ["width", "count"]}), f("text", "edges", "Limits", show={"how": ["custom"]}, placeholder="18, 35, 60"),
     f("text", "labels", "Names for the ranges", optional=True, placeholder="Child, Young, Adult, Senior", help="Optional. Separate with commas."), new_name()],
    "bucket bin cut quantile segment band age", describe=lambda p: f"Group {p.get('column')} into ranges")
def bin_numbers(p, df):
    c, how = need(df, p.get("column") or "", "number")[0], p.get("how") or "width"
    if df[c].nunique() < 2:
        raise UserError(f"“{c}” does not have enough different values to group.")
    name, x = unique_name(df.columns, p.get("name") or f"{c}_group"), ref(c)
    labels = split_list(p.get("labels"))
    if how == "custom":
        edges = sorted({number(e, "each limit") for e in split_list(p.get("edges"))})
        if not edges:
            raise UserError("Type the limits, such as 18, 35, 60.")
        auto = [f"Under {human(edges[0])}"] + [f"{human(a)}–{human(b)}" for a, b in zip(edges, edges[1:])] + [f"{human(edges[-1])}+"]
        if labels and len(labels) != len(auto):
            raise UserError(f"These limits make {len(auto)} ranges, so type {len(auto)} names.")
        return f"{ref(name)} = pd.cut({x}, bins={lit([-np.inf, *edges, np.inf])}, right=False, labels={(labels or auto)!r})"
    k = whole(p.get("bins", 4), "the number of ranges", 2, 50)
    if labels and len(labels) != k:
        raise UserError(f"Type {k} names, one for each range.")
    if how == "count":
        got = len(np.unique(df[c].quantile(np.linspace(0, 1, k + 1)))) - 1
        if got < 1:
            raise UserError("Too many rows share the same value to make equal groups. Try equal width.")
        if labels and got != k:
            raise UserError(f"Many rows share the same value, so only {got} equal groups are possible. Type {got} names.")
        code = f"edges = np.unique({x}.quantile(np.linspace(0, 1, {k + 1})))\n"
    else:
        code = f"edges = np.linspace({x}.min(), {x}.max(), {k + 1})\n"
    code += f"labels = {labels!r}\n" if labels else "labels = [f'{a:,.6g}–{b:,.6g}' for a, b in zip(edges[:-1], edges[1:])]\n"
    return code + f"{ref(name)} = pd.cut({x}, bins=edges, labels=labels, include_lowest=True)"


@op("rank", "Rank", "shape/Calculate", "Medal", "1st, 2nd, 3rd, overall or in each group",
    [column(kinds="number date"), choice("side", "First place is the", [("top", "Largest"), ("bottom", "Smallest")], style="segment"), columns("group_by", "In each", optional=True, default="none"), new_name()],
    "position order dense", describe=lambda p: f"Rank by {p.get('column')}")
def rank(p, df):
    c, g = need(df, p.get("column") or "", "number", "date")[0], by(df, p)
    return f"{ref(unique_name(df.columns, p.get('name') or f'{c}_rank'))} = df{gb(g) if g else ''}[{c!r}].rank(method='min', ascending={p.get('side') == 'bottom'})"


RUN_WORDS = {"cumsum": "running_total", "cummax": "running_max", "cummin": "running_min", "cumcount": "running_count"}


@op("running", "Running total", "shape/Calculate", "TrendingUp", "Add up as you go, by date or group",
    [column(kinds="number"), choice("how", "Keep a running", [("cumsum", "Total"), ("cummax", "Highest"), ("cummin", "Lowest"), ("cumcount", "Count")], style="segment"),
     column("order_by", "In the order of", optional=True), columns("group_by", "Restart for each", optional=True, default="none"), new_name()],
    "cumulative cumsum accumulate", describe=lambda p: f"Running total of {p.get('column')}")
def running(p, df):
    c, g, how = need(df, p.get("column") or "", "number")[0], by(df, p), p.get("how") or "cumsum"
    pre, o = ordered(p, df)
    name = unique_name(df.columns, p.get("name") or f"{c}_{RUN_WORDS[how]}")
    base = f"{o}{gb(g) if g else ''}"
    if how == "cumcount":
        return pre + f"{ref(name)} = " + (f"{base}.cumcount() + 1" if g else f"pd.Series(range(1, len(df) + 1), index={o}.index)")
    return pre + f"{ref(name)} = {base}[{c!r}].{how}()"


@op("rolling", "Moving average", "shape/Calculate", "Waves", "Smooth a series over the last N rows",
    [column(kinds="number"), f("number", "window", "Rows to look back", default=7, min=2),
     choice("how", "Calculate the", [("mean", "Average"), ("sum", "Total"), ("median", "Median"), ("min", "Lowest"), ("max", "Highest"), ("std", "Spread")], style="segment"),
     column("order_by", "In the order of", optional=True), columns("group_by", "Restart for each", optional=True, default="none"), new_name()],
    "rolling window smooth", describe=lambda p: f"Moving {p.get('how') or 'mean'} of {p.get('column')} over {p.get('window', 7)} rows")
def rolling(p, df):
    c, g, w, how = need(df, p.get("column") or "", "number")[0], by(df, p), whole(p.get("window", 7), "the window", 2), p.get("how") or "mean"
    pre, o = ordered(p, df)
    name = unique_name(df.columns, p.get("name") or f"{c}_{how}_{w}")
    if g:
        return pre + f"{ref(name)} = {o}{gb(g)}[{c!r}].transform(lambda s: s.rolling({w}, min_periods=1).{how}())"
    return pre + f"{ref(name)} = {o}[{c!r}].rolling({w}, min_periods=1).{how}()"


STEP_WORDS = {"diff": "change", "pct": "pct_change", "lag": "previous", "lead": "next"}


@op("compare_rows", "Compare with previous row", "shape/Calculate", "GitCompareArrows", "Change since last month, growth, previous value",
    [column(kinds="number"), choice("how", "Show the", [("diff", "Difference"), ("pct", "Percent change"), ("lag", "Previous value"), ("lead", "Next value")], style="segment"),
     f("number", "n", "Rows back", default=1, min=1), column("order_by", "In the order of", optional=True), columns("group_by", "Within each", optional=True, default="none"), new_name()],
    "lag lead shift diff growth pct_change mom yoy", describe=lambda p: f"Compare {p.get('column')} with the previous row")
def compare_rows(p, df):
    c, g, n, how = need(df, p.get("column") or "", "number")[0], by(df, p), whole(p.get("n", 1), "rows back", 1), p.get("how") or "diff"
    pre, o = ordered(p, df)
    name = unique_name(df.columns, p.get("name") or f"{c}_{STEP_WORDS[how]}")
    base = f"{o}{gb(g) if g else ''}[{c!r}]"
    e = {"diff": f"{base}.diff({n})", "pct": f"({base}.pct_change({n}, fill_method=None) * 100).replace([np.inf, -np.inf], np.nan)", "lag": f"{base}.shift({n})", "lead": f"{base}.shift(-{n})"}[how]
    return pre + f"{ref(name)} = {e}"


@op("share_of_total", "Percent of total", "shape/Calculate", "Percent", "Each row as a share of everything or of its group",
    [column(kinds="number"), columns("group_by", "Total for each", optional=True, default="none"), new_name()], "share proportion contribution", describe=lambda p: f"{p.get('column')} as percent of total")
def share_of_total(p, df):
    c, g = need(df, p.get("column") or "", "number")[0], by(df, p)
    total = f"df{gb(g)}[{c!r}].transform('sum')" if g else f"{ref(c)}.sum()"
    return f"{ref(unique_name(df.columns, p.get('name') or f'{c}_share'))} = {ref(c)} / {total} * 100"


@op("group_value", "Add a group figure to each row", "shape/Calculate", "Group", "Put the city average next to every order",
    [columns("group_by", "For each"), column(kinds="number", label="Calculate from"), choice("how", "Add its", AGGS[:8], default="mean"), new_name()], "transform window groupby broadcast",
    describe=lambda p: f"Add {AGG_WORDS.get(p.get('how') or 'mean', '').lower()} of {p.get('column')} per {names(p.get('group_by'))}")
def group_value(p, df):
    g, c, how = need(df, p.get("group_by"), label="columns"), need(df, p.get("column") or "", "number")[0], p.get("how") or "mean"
    return f"{ref(unique_name(df.columns, p.get('name') or f'{c}_{how}_by_{g[0]}'))} = df{gb(g)}[{c!r}].transform({how!r})"


@op("row_stats", "Add across columns", "shape/Calculate", "ArrowRightToLine", "Total or average of several columns in each row",
    [columns(kinds="number"), choice("how", "Calculate the", [("sum", "Total"), ("mean", "Average"), ("min", "Smallest"), ("max", "Largest"), ("median", "Median"), ("std", "Spread")], style="segment"), new_name()],
    "sum row horizontal", describe=lambda p: f"Row {p.get('how') or 'sum'} of {names(p.get('columns'))}")
def row_stats(p, df):
    cols, how = need(df, p.get("columns"), "number", label="columns"), p.get("how") or "sum"
    return f"{ref(unique_name(df.columns, p.get('name') or f'row_{how}'))} = df[{cols!r}].{how}(axis=1)"


@op("clusters", "Find natural groups", "shape/Calculate", "Orbit", "K-means puts similar rows in the same group",
    [columns(kinds="number"), f("number", "k", "How many groups", default=3, min=2, max=20), new_name(default="group")], "kmeans cluster segment machine learning", describe=lambda p: f"Find {p.get('k', 3)} groups")
def clusters(p, df):
    cols, k = need(df, p.get("columns"), "number", label="columns"), whole(p.get("k", 3), "the number of groups", 2, 20)
    if len(df[cols].dropna().drop_duplicates()) < k:
        raise UserError("There are not enough complete rows to make that many groups.")
    return (f"from sklearn.cluster import KMeans\nfrom sklearn.preprocessing import StandardScaler\ncomplete = df[{cols!r}].dropna()\n"
            f"model = KMeans(n_clusters={k}, n_init=10, random_state=0).fit(StandardScaler().fit_transform(complete))\n"
            f"{ref(unique_name(df.columns, p.get('name') or 'group'))} = pd.Series(model.labels_ + 1, index=complete.index).map('Group {{}}'.format).reindex(df.index)")


# ========================================================================= dates

PARTS = {"year": ("Year", ".dt.year"), "quarter": ("Quarter", ".dt.quarter"), "month": ("Month number", ".dt.month"), "month_name": ("Month name", ".dt.month_name()"), "year_month": ("Year and month", ".dt.strftime('%Y-%m')"),
         "week": ("Week of year", ".dt.isocalendar().week.astype('float64')"), "day": ("Day of month", ".dt.day"), "weekday": ("Day name", ".dt.day_name()"), "is_weekend": ("Is it a weekend", ".dt.day_of_week >= 5"),
         "hour": ("Hour", ".dt.hour"), "minute": ("Minute", ".dt.minute"), "date_only": ("Date without time", ".dt.normalize()")}


@op("date_parts", "Pull parts from a date", "shape/Dates", "CalendarDays", "Year, month, weekday, quarter, hour",
    [column(kinds="date"), f("multi", "parts", "Add columns for", options=[(k, t) for k, (t, _) in PARTS.items()], default=["year", "month_name"])], "extract year month day weekday quarter hour",
    describe=lambda p: f"Add {names([str(x).replace('_', ' ') for x in p.get('parts') or []])} from {p.get('column')}")
def date_parts(p, df):
    c = need(df, p.get("column") or "", "date")[0]
    parts = [x for x in (p.get("parts") or []) if x in PARTS]
    if not parts:
        raise UserError("Choose at least one part.")
    return "\n".join(f"{ref(unique_name(df.columns, f'{c}_{x}'))} = {ref(c)}{PARTS[x][1]}" for x in parts)


@op("date_gap", "Time between dates", "shape/Dates", "CalendarRange", "Days to deliver, age in years",
    [column("start", "From", kinds="date"), choice("until", "To", [("column", "Another date column"), ("today", "Today")], style="segment"), column("end", "End date", kinds="date", show={"until": ["column"]}),
     choice("unit", "In", [("days", "Days"), ("hours", "Hours"), ("weeks", "Weeks"), ("months", "Months"), ("years", "Years")], style="segment"), new_name()],
    "difference duration age datediff", describe=lambda p: f"{str(p.get('unit') or 'days').title()} since {p.get('start')}")
def date_gap(p, df):
    a, unit = need(df, p.get("start") or "", "date", label="start date")[0], p.get("unit") or "days"
    end = "pd.Timestamp.today().normalize()" if p.get("until") == "today" else ref(need(df, p.get("end") or "", "date", label="end date")[0])
    tail = {"days": ".dt.days", "hours": ".dt.total_seconds() / 3600", "weeks": ".dt.days / 7", "months": ".dt.days / 30.4375", "years": ".dt.days / 365.25"}[unit]
    e = f"({end} - {ref(a)}){tail}"
    return f"{ref(unique_name(df.columns, p.get('name') or f'{unit}_since_{a}'))} = " + (f"({e}).round(2)" if unit in ("months", "years", "weeks") else e)


@op("date_shift", "Move dates", "shape/Dates", "CalendarPlus", "Add or take away days, months or years",
    [column(kinds="date"), f("number", "n", "Add", default=30, help="Use a minus sign to go back."),
     choice("unit", "Unit", [("days", "Days"), ("weeks", "Weeks"), ("months", "Months"), ("years", "Years"), ("hours", "Hours")], style="segment"), NEW_OR_REPLACE, new_name(show={"into": ["new"]})],
    "add days due deadline", describe=lambda p: f"Move {p.get('column')} by {p.get('n', 30)} {p.get('unit') or 'days'}")
def date_shift(p, df):
    c, unit = need(df, p.get("column") or "", "date")[0], p.get("unit") or "days"
    if unit not in ("days", "weeks", "months", "years", "hours"):
        raise UserError("Choose a unit.")
    return f"{ref(target(df, p, c, 'moved'))} = {ref(c)} + pd.DateOffset({unit}={whole(p.get('n', 30), 'the amount')})"


DATE_FORMATS = [("%d/%m/%Y", "31/12/2024"), ("%Y-%m-%d", "2024-12-31"), ("%d %b %Y", "31 Dec 2024"), ("%d %B %Y", "31 December 2024"), ("%b %Y", "Dec 2024"), ("%m/%d/%Y", "12/31/2024"), ("%A", "Tuesday"), ("custom", "My own pattern")]


@op("date_text", "Write dates another way", "shape/Dates", "CalendarCog", "2024-12-31 as 31 Dec 2024",
    [column(kinds="date"), choice("format", "Write as", DATE_FORMATS), f("text", "custom", "Pattern", show={"format": ["custom"]}, placeholder="%d-%m-%y"), NEW_OR_REPLACE, new_name(show={"into": ["new"]})],
    "format strftime display", describe=lambda p: f"Write {p.get('column')} as text")
def date_text(p, df):
    c, fmt = need(df, p.get("column") or "", "date")[0], p.get("format") or "%d/%m/%Y"
    if fmt == "custom":
        fmt = p.get("custom")
        if not fmt:
            raise UserError("Type a pattern, such as %d-%m-%y.")
    return f"{ref(target(df, p, c, 'text'))} = {ref(c)}.dt.strftime({fmt!r})"


# ======================================================================== encode


@op("one_hot", "Categories to 0/1 columns", "shape/Encode", "Binary", "One column per category, for machine learning",
    [columns(kinds="text bool"), f("flag", "drop_first", "Leave out the first category", default=False)], "dummy onehot encode", describe=lambda p: f"0/1 columns from {names(p.get('columns'))}")
def one_hot(p, df):
    cols = need(df, p.get("columns"), "text", "bool", label="columns")
    for c in cols:
        if df[c].nunique() > 60:
            raise UserError(f"“{c}” has {df[c].nunique():,} different values and would make that many columns. Merge or group them first.")
    return f"df = pd.get_dummies(df, columns={cols!r}, dtype=int{', drop_first=True' if p.get('drop_first') else ''})"


@op("label_encode", "Categories to numbers", "shape/Encode", "Hash", "Give each category a number",
    [columns(kinds="text bool"), choice("how", "Number them by", [("code", "Alphabet (0, 1, 2…)"), ("count", "How often they appear")], style="segment")], "label ordinal encode frequency",
    describe=lambda p: f"Number the categories in {names(p.get('columns'))}")
def label_encode(p, df):
    cols = need(df, p.get("columns"), "text", "bool", label="columns")
    if p.get("how") == "count":
        return loop(cols, "df[f'{col}_count'] = df.groupby(col, observed=True)[col].transform('size')")
    return loop(cols, "df[f'{col}_code'] = df[col].astype('category').cat.codes.astype('float64').replace(-1, np.nan)")


# ======================================================================= reshape


@op("group_by", "Group and summarise", "shape/Reshape", "Layers", "Total sales per city, average age per team",
    [columns("keys", "One row for each"), f("aggs", "aggs", "Calculate"), f("flag", "sort", "Largest first", default=True)], "groupby aggregate sum average pivot summary", new_table=True,
    describe=lambda p: f"Summarise by {names(p.get('keys'))}")
def group_by(p, df):
    keys = need(df, p.get("keys"), label="columns")
    parts = agg_parts(df, p.get("aggs"), keys)
    g = f"df = df.groupby({keys!r}, dropna=False, observed=True)"
    first = next(iter(parts)) if parts else unique_name(keys, "rows")
    code = g + (f".agg({agg_code(parts)}).reset_index()" if parts else f".size().reset_index(name={first!r})")
    return code + (f"\ndf = df.sort_values({first!r}, ascending=False, kind='stable').reset_index(drop=True)" if p.get("sort", True) else "")


@op("pivot", "Pivot table", "shape/Reshape", "Table2", "Cities down the side, months across the top",
    [columns("index", "Rows"), column("across", "Columns"), column("values", "Values", kinds="number"), choice("how", "Show the", AGGS[:8]),
     f("flag", "fill", "Show 0 instead of missing", default=True), f("flag", "totals", "Add totals", default=False)],
    "crosstab excel wide", new_table=True, describe=lambda p: f"Pivot {p.get('values')} by {names(p.get('index'))} and {p.get('across')}")
def pivot(p, df):
    idx, how = need(df, p.get("index"), label="columns"), p.get("how") or "sum"
    across, val = need(df, p.get("across") or "", label="column to spread across")[0], need(df, p.get("values") or "", "number", label="column of values")[0]
    if across in idx or val in idx or val == across:
        raise UserError("Rows, columns and values must be different columns.")
    if df[across].nunique() > 200:
        raise UserError(f"“{across}” has {df[across].nunique():,} different values and would make that many columns. Group it first, for example by month.")
    extra = (", fill_value=0" if p.get("fill", True) else "") + (", margins=True, margins_name='Total'" if p.get("totals") else "")
    label = "str(c).removesuffix(' 00:00:00')" if kind_of(df[across]) == "date" else "str(c)"
    return (f"df = df.pivot_table(index={idx!r}, columns={across!r}, values={val!r}, aggfunc={how!r}, observed=True{extra}).reset_index()\n"
            f"df.columns = [{label} for c in df.columns]")


@op("unpivot", "Unpivot (wide to long)", "shape/Reshape", "Rows4", "Turn Jan, Feb, Mar columns into rows",
    [columns("spread", "Turn these into rows"), columns("keep", "Keep these columns", optional=True, default="none"),
     f("text", "var", "Name for the old headers", default="name"), f("text", "val", "Name for the values", default="value")],
    "melt stack long tidy", new_table=True, describe=lambda p: f"Unpivot {names(p.get('spread'))}")
def unpivot(p, df):
    spread = need(df, p.get("spread"), label="columns")
    keep = [c for c in (p.get("keep") or []) if c not in spread]
    if keep:
        need(df, keep)
    a = unique_name(keep, p.get("var") or "name")
    return f"df = df.melt(id_vars={keep!r}, value_vars={spread!r}, var_name={a!r}, value_name={unique_name([*keep, a], p.get('val') or 'value')!r})"


@op("transpose", "Swap rows and columns", "shape/Reshape", "FlipVertical2", "Turn the table on its side", [column(label="Use as the new headers")], "transpose rotate flip", new_table=True, describe=lambda p: "Swap rows and columns")
def transpose(p, df):
    c = need(df, p.get("column") or "")[0]
    if len(df) > 1000:
        raise UserError("This would make a column for every row. It works on tables with up to 1,000 rows.")
    return f"df = df.set_index({c!r}).T.rename_axis(index='field', columns=None).reset_index()"


PERIODS = [("D", "Day"), ("W", "Week"), ("MS", "Month"), ("QS", "Quarter"), ("YS", "Year"), ("h", "Hour")]
PERIOD_WORDS = dict(PERIODS)


@op("by_period", "Summarise by time", "shape/Reshape", "CalendarClock", "Daily orders into monthly totals",
    [column("date", "Date column", kinds="date"), choice("period", "One row per", PERIODS, style="segment", default="MS"), f("aggs", "aggs", "Calculate"), columns("group_by", "Also split by", optional=True, default="none")],
    "resample monthly weekly daily groupby date", new_table=True, describe=lambda p: f"Summarise by {PERIOD_WORDS.get(p.get('period') or 'MS', '').lower()}")
def by_period(p, df):
    d, period = need(df, p.get("date") or "", "date", label="date column")[0], p.get("period") or "MS"
    if period not in PERIOD_WORDS:
        raise UserError("Choose a period.")
    g = [x for x in by(df, p) if x != d]
    parts = agg_parts(df, p.get("aggs"), [d, *g])
    keys = f"[pd.Grouper(key={d!r}, freq={period!r})" + "".join(f", {x!r}" for x in g) + "]"
    head = f"df = df.dropna(subset=[{d!r}]).groupby({keys}, observed=True)"
    return head + (f".agg({agg_code(parts)}).reset_index()" if parts else f".size().reset_index(name={unique_name([d, *g], 'rows')!r})")


@op("explode", "One row per item in a list", "shape/Reshape", "SeparatorHorizontal", "“red, blue” becomes two rows",
    [column(kinds="text"), f("text", "sep", "Items are separated by", default=",", keep_spaces=True)], "split rows list tags", describe=lambda p: f"One row per item in {p.get('column')}")
def explode(p, df):
    c, sep = need(df, p.get("column") or "", "text")[0], p.get("sep") or ","
    return as_text(df, [c]) + f"{ref(c)} = {ref(c)}.astype(object).str.split({sep!r}, regex=False)\ndf = df.explode({c!r}, ignore_index=True)\n{ref(c)} = {ref(c)}.astype(object).str.strip()"


# ======================================================================= combine

JOINS = [("left", "Keep all my rows", "Add what matches from the other table"), ("inner", "Only matching rows", "Rows found in both tables"), ("outer", "Everything", "All rows from both tables"),
         ("right", "All of the other table", "And what matches from mine"), ("anti", "Only rows with no match", "Find what the other table lacks")]


@op("merge", "Join another table", "shape/Combine", "Merge", "Look up customer names from a second file",
    [f("dataset", "other", "Other table"), f("joinkeys", "keys", "Match where", other="other"), choice("how", "Keep", JOINS, style="cards")], "vlookup join merge lookup sql", new_table=True,
    describe=lambda p: f"Join {p.get('other')}")
def merge(p, df, others=None):
    name = p.get("other") or ""
    if name not in (others or {}):
        raise UserError("Choose the table to join. If you only have one, open a second file first.")
    o = others[name]
    keys = [k for k in (p.get("keys") or []) if k.get("left") and k.get("right")]
    if not keys:
        raise UserError("Choose which columns have to match.")
    left, right, pre, other = need(df, [k["left"] for k in keys]), need(o, [k["right"] for k in keys]), "", name
    for a, b in zip(left, right):
        ka, kb = kind_of(df[a]), kind_of(o[b])
        if ka == kb:
            continue
        if {ka, kb} != {"text", "number"}:
            raise UserError(f"“{a}” holds {ka} and “{b}” holds {kb}. Give them the same type first.")
        t = df[a] if ka == "text" else o[b]
        if pd.to_numeric(t.astype(str).str.strip(), errors="coerce").notna().sum() < 0.8 * max(1, t.notna().sum()):
            raise UserError(f"“{a}” and “{b}” do not hold the same kind of value, so they cannot be matched.")
        if ka == "text":
            pre += f"{ref(a)} = pd.to_numeric({ref(a)}, errors='coerce')\n"
        else:
            pre += f"other = {other}.assign(**{{{b!r}: pd.to_numeric({other}[{b!r}], errors='coerce')}})\n"
            other = "other"
    if not pre:
        lc, rc = df.groupby(left, observed=True).size(), o.groupby(right, observed=True).size()
        rc.index.names = lc.index.names
        rows = int((lc.astype("float64") * rc).sum())
        if rows > 5_000_000:
            raise UserError(f"The same key appears many times in both tables, so the join would make {rows:,} rows. Remove duplicate keys first.")
    on = f"on={(left if len(left) > 1 else left[0])!r}" if left == right else f"left_on={left!r}, right_on={right!r}"
    how = p.get("how") or "left"
    if how == "anti":
        extra = [c for c in right if c not in df.columns]
        return pre + (f"df = df.merge({other}[{right!r}].drop_duplicates(), how='left', {on}, indicator='_found')\n"
                      f"df = df[df['_found'] == 'left_only'].drop(columns={['_found', *extra]!r}).reset_index(drop=True)")
    return pre + f"df = df.merge({other}, how={how!r}, {on}, suffixes=('', '_{name}'))"


@op("append", "Stack another table", "shape/Combine", "BetweenHorizontalEnd", "Put January and February in one table",
    [f("datasets", "others", "Tables to add below"), f("flag", "source", "Add a column saying where each row came from", default=False)], "concat union append combine files", new_table=True,
    describe=lambda p: f"Stack {names(p.get('others'))}")
def append(p, df, others=None):
    pick = [o for o in (p.get("others") or []) if o in (others or {})]
    if not pick:
        raise UserError("Choose at least one table to add. If you only have one, open a second file first.")
    parts = ["df", *pick]
    if p.get("source"):
        n = unique_name(df.columns, "source")
        parts = [f"{o}.assign(**{{{n!r}: {(str(p.get('_self') or 'first') if o == 'df' else o)!r}}})" for o in parts]
    return f"df = pd.concat([{', '.join(parts)}], ignore_index=True)"
