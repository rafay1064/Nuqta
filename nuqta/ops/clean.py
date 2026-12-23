"""Cleaning: missing values, duplicates, text, types, outliers and cell edits."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from pandas.api import types as pt

from ..core import UserError, kind_of, lit, need, number, plural, ref, typed, unique_name, whole
from .base import as_text, choice, column, columns, f, loop, names, new_name, op, split_list

# ======================================================================= missing

FILL = [
    ("mean", "Average", "The mean of the column", ["number", "date"]),
    ("median", "Median", "The middle value; safe with outliers", ["number", "date"]),
    ("mode", "Most common", "The value that appears most", None),
    ("zero", "Zero", "Fill with 0", ["number"]),
    ("ffill", "Value above", "Copy the last known value down", None),
    ("bfill", "Value below", "Copy the next known value up", None),
    ("interpolate", "In between", "A straight line across the gap", ["number"]),
    ("group_mean", "Average of its group", "Such as the average for the same city", ["number"]),
    ("group_median", "Median of its group", "Like above, safe with outliers", ["number"]),
    ("group_mode", "Most common in its group", "The usual value for the same group", None),
    ("min", "Smallest", "The lowest value in the column", ["number", "date"]),
    ("max", "Largest", "The highest value in the column", ["number", "date"]),
    ("random", "Random existing value", "Keeps the spread of the data", None),
    ("unknown", "“Unknown”", "Label the gaps", ["text"]),
    ("value", "A specific value", "Type your own, such as 300", None),
]
FILL_WORDS = {"mean": "the average", "median": "the median", "mode": "the most common value", "zero": "zero", "ffill": "the value above",
              "bfill": "the value below", "interpolate": "values in between", "group_mean": "the group average", "group_median": "the group median",
              "group_mode": "the group's most common value", "min": "the smallest value", "max": "the largest value",
              "random": "random existing values", "unknown": "“Unknown”"}


@op("fill_missing", "Fill missing values", "clean/Missing values", "PaintBucket", "Average, median, most common, or a value you type",
    [columns(default="missing_same", only_missing=True),
     choice("method", "Fill the gaps with", FILL, style="cards", of="columns"),
     f("value", "value", "Your value", show={"method": ["value"]}, placeholder="300", of="columns"),
     column("group_by", "Group by", show={"method": ["group_mean", "group_median", "group_mode"]})],
    "null nan empty blank impute replace na mean median mode constant 300",
    describe=lambda p: f"Fill {names(p.get('columns'))} with "
                       + (f"“{p.get('value')}”" if p.get("method") == "value" else FILL_WORDS.get(p.get("method") or "mean", "")))
def fill_missing(p, df):
    m = p.get("method") or "mean"
    cols = need(df, p.get("columns"), label="columns")
    kinds = {k: ks for k, _, _, ks in FILL}[m]
    if kinds:
        need(df, cols, *kinds)
    if m not in ("value", "zero", "unknown"):
        for c in cols:
            if df[c].isna().all():
                raise UserError(f"“{c}” is completely empty, so there is nothing to learn from. Fill it with a specific value or remove it.")
    pre = ""
    ints = [c for c in cols if pt.is_extension_array_dtype(df[c].dtype) and pt.is_integer_dtype(df[c].dtype)]
    if ints:
        pre += loop(ints, "df[col] = df[col].astype('float64')") + "\n"
    bools = [c for c in cols if kind_of(df[c]) == "bool"]
    post = ("\n" + loop(bools, "df[col] = df[col].astype(bool)")) if bools and m in ("mode", "value", "random") else ""

    if m in ("value", "unknown", "zero"):
        raw = {"value": p.get("value"), "unknown": "Unknown", "zero": 0}[m]
        if raw is None or str(raw) == "":
            raise UserError("Type the value to fill with.")
        same: dict[str, list[str]] = {}
        for c in cols:
            if isinstance(df[c].dtype, pd.CategoricalDtype):
                pre += f"{ref(c)} = {ref(c)}.astype(str).where({ref(c)}.notna())\n"
            same.setdefault(lit(typed(raw, df[c], c)), []).append(c)
        return pre + "\n".join(loop(cs, f"df[col] = df[col].fillna({v})") for v, cs in same.items()) + post
    if m.startswith("group_"):
        g = need(df, p.get("group_by") or "", label="column to group by")[0]
        cols = [c for c in cols if c != g]
        if not cols:
            raise UserError("The column to fill and the column to group by must be different.")
        how = m.removeprefix("group_")
        agg = repr(how) if how != "mode" else "lambda s: s.mode().iloc[0] if s.notna().any() else np.nan"
        return pre + loop(cols, f"df[col] = df[col].fillna(df.groupby({g!r}, dropna=False, observed=True)[col].transform({agg}))") + post
    if m == "random":
        body = "gaps = df[col].isna()\ndf.loc[gaps, col] = rng.choice(df[col].dropna().to_numpy(), gaps.sum())"
        return pre + "rng = np.random.default_rng(0)\n" + loop(cols, body) + post
    expr = {"mean": "df[col].fillna(df[col].mean())", "median": "df[col].fillna(df[col].median())", "mode": "df[col].fillna(df[col].mode().iloc[0])",
            "min": "df[col].fillna(df[col].min())", "max": "df[col].fillna(df[col].max())", "ffill": "df[col].ffill()", "bfill": "df[col].bfill()",
            "interpolate": "df[col].interpolate(limit_direction='both')"}[m]
    return pre + loop(cols, f"df[col] = {expr}") + post


@op("drop_missing_rows", "Remove rows with gaps", "clean/Missing values", "ListX", "Delete rows where chosen columns are empty",
    [columns(default="missing", only_missing=True, label="Look for gaps in"),
     choice("how", "Remove a row when", [("any", "Any of these is missing"), ("all", "All of these are missing")], style="segment")],
    "null nan dropna delete empty", describe=lambda p: f"Remove rows missing {names(p.get('columns'))}")
def drop_missing_rows(p, df):
    cols = need(df, p.get("columns"), label="columns")
    return f"df = df.dropna(subset={cols!r}, how={(p.get('how') or 'any')!r}).reset_index(drop=True)"


@op("drop_missing_cols", "Remove mostly empty columns", "clean/Missing values", "Columns3", "Drop columns above a share of missing values",
    [f("slider", "share", "Remove a column when more than this share is missing", min=0, max=95, step=5, default=50, unit="%")],
    "null nan dropna empty", describe=lambda p: f"Remove columns more than {p.get('share', 50)}% empty")
def drop_missing_cols(p, df):
    share = number(p.get("share", 50)) / 100
    if (df.isna().mean() > share).all():
        raise UserError("Every column is above that limit, so nothing would be left.")
    return f"df = df.loc[:, df.isna().mean() <= {share}]"


@op("flag_missing", "Mark missing values", "clean/Missing values", "Flag", "Add a yes/no column showing where gaps were",
    [columns(default="missing", only_missing=True)], "indicator null", describe=lambda p: f"Mark gaps in {names(p.get('columns'))}")
def flag_missing(p, df):
    return loop(need(df, p.get("columns"), label="columns"), "df[f'{col}_missing'] = df[col].isna()")


BLANKS = ["", "na", "n/a", "nan", "null", "none", "nil", "-", "--", "?", "missing", "unknown", "#n/a"]


@op("blanks_to_missing", "Turn placeholders into gaps", "clean/Missing values", "Eraser", "Treat “N/A”, “-”, “null” and blanks as really missing",
    [columns(kinds="text", default="all"),
     f("text", "words", "Words that mean “missing”", default=", ".join(b for b in BLANKS if b), help="Separate with commas. Blank cells are always included.")],
    "na null placeholder dash question", describe=lambda p: f"Treat placeholders as missing in {names(p.get('columns'))}")
def blanks_to_missing(p, df):
    cols = need(df, p.get("columns"), "text", label="columns")
    words = [""] + [w.lower() for w in split_list(p.get("words") if p.get("words") is not None else BLANKS)]
    return (as_text(df, cols) + f"placeholders = {words!r}\n"
            + loop(cols, "df[col] = df[col].mask(df[col].astype(str).str.strip().str.lower().isin(placeholders))"))


@op("infinite_to_missing", "Mark infinite values", "clean/Missing values", "Infinity", "Turn results of dividing by zero into missing values", [columns(kinds="number")], "inf infinity divide by zero",
    describe=lambda p: f"Mark infinite values in {names(p.get('columns'))} as missing")
def infinite_to_missing(p, df):
    cols = need(df, p.get("columns"), "number", label="columns")
    return f"df[{cols!r}] = df[{cols!r}].replace([np.inf, -np.inf], np.nan)"


# ==================================================================== duplicates


@op("drop_duplicates", "Remove duplicate rows", "clean/Duplicates", "CopyMinus", "Keep one copy of each repeated row",
    [columns(label="Rows are the same when these match", default="none", optional=True, help="Leave empty to compare every column."),
     choice("keep", "Keep", [("first", "The first one"), ("last", "The last one"), ("none", "None of them")], style="segment")],
    "duplicate repeated unique distinct", describe=lambda p: "Remove duplicate rows" + (f" by {names(p.get('columns'))}" if p.get("columns") else ""))
def drop_duplicates(p, df):
    keep = p.get("keep") or "first"
    args = []
    if p.get("columns"):
        args.append(f"subset={need(df, p['columns'], label='columns')!r}")
    if keep != "first":
        args.append(f"keep={False if keep == 'none' else keep!r}")
    return f"df = df.drop_duplicates({', '.join(args)}).reset_index(drop=True)"


@op("mark_duplicates", "Mark duplicate rows", "clean/Duplicates", "Copy", "Add a yes/no column instead of deleting",
    [columns(label="Rows are the same when these match", default="none", optional=True, help="Leave empty to compare every column."), new_name(default="is_duplicate")],
    "duplicate flag", describe=lambda p: "Mark duplicate rows")
def mark_duplicates(p, df):
    subset = f"subset={need(df, p['columns'], label='columns')!r}, " if p.get("columns") else ""
    return f"{ref(unique_name(df.columns, p.get('name') or 'is_duplicate'))} = df.duplicated({subset}keep=False)"


# ========================================================================== text


@op("trim_spaces", "Trim spaces", "clean/Text", "Scissors", "Remove extra spaces around and inside text",
    [columns(kinds="text", default="all"), f("flag", "inner", "Also shrink double spaces inside", default=True)],
    "whitespace strip", describe=lambda p: f"Trim spaces in {names(p.get('columns'))}")
def trim_spaces(p, df):
    cols = need(df, p.get("columns"), "text", label="columns")
    inner = r".str.replace(r'\s+', ' ', regex=True)" if p.get("inner", True) else ""
    return as_text(df, cols) + loop(cols, f"df[col] = df[col]{inner}.str.strip()")


@op("change_case", "Change letter case", "clean/Text", "CaseSensitive", "lower, UPPER, Title or Sentence case",
    [columns(kinds="text"), choice("case", "Write it as", [("title", "Title Case"), ("lower", "lower case"), ("upper", "UPPER CASE"), ("capitalize", "Sentence case")], style="segment")],
    "uppercase lowercase capital", describe=lambda p: f"Set {names(p.get('columns'))} to {dict(capitalize='sentence').get(p.get('case'), p.get('case') or 'title')} case")
def change_case(p, df):
    cols, case = need(df, p.get("columns"), "text", label="columns"), p.get("case") or "title"
    if case not in ("title", "lower", "upper", "capitalize"):
        raise UserError("Choose a letter case.")
    return as_text(df, cols) + loop(cols, f"df[col] = df[col].str.{case}()")


@op("find_replace", "Find and replace", "clean/Text", "Replace", "Swap a value or a piece of text",
    [columns(), f("text", "find", "Find", placeholder="Karchi", keep_spaces=True),
     f("text", "replace", "Replace with", placeholder="Karachi", help="Leave empty to delete the text.", optional=True, keep_spaces=True, show={"to_missing": [False]}),
     choice("match", "Match", [("part", "Part of the cell"), ("whole", "The whole cell"), ("regex", "A pattern (regex)")], style="segment"),
     f("flag", "case", "Match capital letters exactly", default=False, show={"match": ["part", "regex"]}),
     f("flag", "to_missing", "Make matching cells missing instead", default=False)],
    "substitute swap", describe=lambda p: f"Replace “{p.get('find')}” with “{p.get('replace') or ''}” in {names(p.get('columns'))}")
def find_replace(p, df):
    cols = need(df, p.get("columns"), label="columns")
    find, repl, match = str(p.get("find") or ""), str(p.get("replace") or ""), p.get("match") or "part"
    if find == "":
        raise UserError("Type what to find.")
    if match == "whole":
        lines = []
        for c in cols:
            if p.get("to_missing") or (repl == "" and kind_of(df[c]) != "text"):
                lines.append(f"{ref(c)} = {ref(c)}.mask({ref(c)} == {lit(typed(find, df[c], c))})")
            else:
                pre = as_text(df, [c]) if isinstance(df[c].dtype, pd.CategoricalDtype) else ""
                lines.append(pre + f"{ref(c)} = {ref(c)}.mask({ref(c)} == {lit(typed(find, df[c], c))}, {lit(typed(repl, df[c], c))})")
        return "\n".join(lines)
    cols = need(df, cols, "text")
    pattern = find if match == "regex" else re.escape(find)
    re.compile(pattern)
    if not p.get("case"):
        pattern = "(?i)" + pattern
    if p.get("to_missing"):
        return as_text(df, cols) + loop(cols, f"df[col] = df[col].mask(df[col].str.contains({pattern!r}, regex=True, na=False))")
    if match == "part":
        repl = repl.replace("\\", "\\\\")
    return as_text(df, cols) + loop(cols, f"df[col] = df[col].str.replace({pattern!r}, {repl!r}, regex=True)")


STRIP = {"digits": r"\d+", "letters": r"[^\W\d_]+", "punctuation": r"[^\w\s]|_", "spaces": r"\s+", "symbols": r"[^\x20-\x7E]+",
         "html": r"<[^>]+>", "brackets": r"\s*[\(\[\{][^\)\]\}]*[\)\]\}]"}
STRIP_WORDS = {"digits": "digits", "letters": "letters", "punctuation": "punctuation", "spaces": "spaces", "symbols": "emoji and symbols", "html": "HTML tags", "brackets": "text in brackets"}


@op("remove_chars", "Remove characters", "clean/Text", "Delete", "Strip digits, symbols, emoji, HTML tags and more",
    [columns(kinds="text"),
     choice("what", "Remove", [("punctuation", "Punctuation"), ("digits", "Digits"), ("letters", "Letters"), ("spaces", "All spaces"), ("symbols", "Emoji and non-English letters"),
                               ("html", "HTML tags"), ("brackets", "Text in brackets"), ("custom", "Characters I type")]),
     f("text", "chars", "Characters to remove", show={"what": ["custom"]}, placeholder="#*~", keep_spaces=True)],
    "strip clean emoji", describe=lambda p: f"Remove {STRIP_WORDS.get(p.get('what') or 'punctuation', p.get('chars'))} from {names(p.get('columns'))}")
def remove_chars(p, df):
    cols, what = need(df, p.get("columns"), "text", label="columns"), p.get("what") or "punctuation"
    if what == "custom" and not p.get("chars"):
        raise UserError("Type the characters to remove.")
    pattern = "[" + re.escape(str(p["chars"])) + "]" if what == "custom" else STRIP[what]
    return as_text(df, cols) + loop(cols, f"df[col] = df[col].str.replace({pattern!r}, '', regex=True).str.strip()")


GRAB = {"number": r"(-?\d+(?:\.\d+)?)", "email": r"([\w.+-]+@[\w-]+\.[\w.-]+)", "url": r"(https?://[^\s]+)", "phone": r"(\+?\d[\d\s\-]{7,}\d)",
        "hashtag": r"(#\w+)", "first_word": r"^\s*(\S+)", "last_word": r"(\S+)\s*$", "brackets": r"[\(\[\{]([^\)\]\}]*)[\)\]\}]", "year": r"\b((?:19|20)\d{2})\b"}


@op("extract_text", "Pull out part of the text", "clean/Text", "TextSelect", "Numbers, emails, phones, links, first word",
    [column(kinds="text"),
     choice("what", "Take", [("number", "The first number"), ("email", "Email address"), ("phone", "Phone number"), ("url", "Web link"), ("year", "Year"), ("hashtag", "Hashtag"),
                             ("first_word", "First word"), ("last_word", "Last word"), ("brackets", "Text inside brackets"), ("custom", "My own pattern (regex)")]),
     f("text", "pattern", "Pattern", show={"what": ["custom"]}, placeholder=r"INV-(\d+)", help="The part inside ( ) is kept."), new_name()],
    "regex capture", describe=lambda p: f"Take the {str(p.get('what') or 'number').replace('_', ' ')} from {p.get('column')}")
def extract_text(p, df):
    c, what = need(df, p.get("column") or "", "text")[0], p.get("what") or "number"
    pattern = GRAB.get(what) or str(p.get("pattern") or "")
    if not pattern:
        raise UserError("Type a pattern.")
    if re.compile(pattern).groups == 0:
        pattern = f"({pattern})"
    name = unique_name(df.columns, p.get("name") or f"{c}_{what}")
    code = as_text(df, [c]) + f"{ref(name)} = {ref(c)}.str.extract({pattern!r}, expand=True).iloc[:, 0]"
    return code + (f"\n{ref(name)} = pd.to_numeric({ref(name)})" if what in ("number", "year") else "")


@op("split_column", "Split a column", "clean/Text", "SquareSplitHorizontal", "Break “Karachi, Sindh” into two columns",
    [column(kinds="text"),
     choice("sep", "Split at", [(",", "Comma"), (" ", "Space"), ("-", "Dash"), ("/", "Slash"), ("|", "Pipe"), (";", "Semicolon"), ("custom", "Other")], style="segment"),
     f("text", "custom", "Separator", show={"sep": ["custom"]}, placeholder=" at ", keep_spaces=True), f("number", "parts", "Into how many columns", default=2, min=2, max=20),
     f("flag", "drop", "Remove the original column", default=False)],
    "separate delimiter", describe=lambda p: f"Split {p.get('column')} into {p.get('parts', 2)} columns")
def split_column(p, df):
    c = need(df, p.get("column") or "", "text")[0]
    sep = p.get("custom") if p.get("sep") == "custom" else (p.get("sep") or ",")
    if not sep:
        raise UserError("Type the separator.")
    k = whole(p.get("parts", 2), "the number of columns", 2, 20)
    taken, new = list(df.columns), []
    for i in range(k):
        n = unique_name(taken, f"{c}_{i + 1}")
        taken.append(n)
        new.append(n)
    code = (as_text(df, [c]) + f"parts = {ref(c)}.str.split({sep!r}, n={k - 1}, expand=True, regex=False).reindex(columns=range({k}))\n"
            f"for i, name in enumerate({new!r}):\n    df.insert(df.columns.get_loc({c!r}) + 1 + i, name, parts[i].astype(object).str.strip())")
    return code + (f"\ndf = df.drop(columns={[c]!r})" if p.get("drop") else "")


@op("join_columns", "Join columns", "clean/Text", "Combine", "Put several columns into one text column",
    [columns(ordered=True), f("text", "sep", "Put between them", default=" ", keep_spaces=True, optional=True), new_name(), f("flag", "drop", "Remove the original columns", default=False)],
    "concatenate merge combine", describe=lambda p: f"Join {names(p.get('columns'))}")
def join_columns(p, df):
    cols = need(df, p.get("columns"), label="columns")
    if len(cols) < 2:
        raise UserError("Choose at least two columns to join.")
    name = unique_name(df.columns, p.get("name") or "_".join(cols)[:60])
    sep = " " if p.get("sep") is None else p["sep"]
    code = (f"pieces = [df[col].astype(str).where(df[col].notna(), '') for col in {cols!r}]\n"
            f"{ref(name)} = pieces[0].str.cat(pieces[1:], sep={sep!r}).str.strip()")
    return code + (f"\ndf = df.drop(columns={cols!r})" if p.get("drop") else "")


@op("map_values", "Merge similar values", "clean/Text", "GitMerge", "Make “karachi”, “KHI” and “Karachi” the same",
    [column(), f("pairs", "pairs", "Change these values", of="column", left="When it is", right="Make it"),
     f("flag", "others", "Change everything else too", default=False), f("text", "other", "Everything else becomes", show={"others": [True]}, default="Other")],
    "recode standardise standardize category fuzzy map replace group", describe=lambda p: f"Merge {plural(len(p.get('pairs') or []), 'value')} in {p.get('column')}")
def map_values(p, df):
    c = need(df, p.get("column") or "")[0]
    pairs = [x for x in (p.get("pairs") or []) if str(x.get("from", "")) != ""]
    if not pairs:
        raise UserError("Add at least one value to change.")
    s = df[c]
    pre = f"{ref(c)} = {ref(c)}.astype(str).where({ref(c)}.notna())\n" if isinstance(s.dtype, pd.CategoricalDtype) else ""
    try:
        new, relabel = {typed(x["from"], s, c): typed(x.get("to"), s, c) for x in pairs}, False
    except UserError:  # numbers or yes/no being given text labels
        new, relabel = {typed(x["from"], s, c): str(x.get("to") or "") for x in pairs}, True
    pre += f"labels = {lit(new)}\n"
    if p.get("others"):
        other = p.get("other") or "Other"
        rest = lit(other if relabel or kind_of(s) == "text" else typed(other, s, c))
        return pre + f"known = {ref(c)}.isin(list(labels)) | {ref(c)}.isna()\n{ref(c)} = {ref(c)}.map(labels).where(known, {rest})"
    return pre + f"{ref(c)} = {ref(c)}.map(lambda v: labels.get(v, v), na_action='ignore')"


@op("text_slice", "Take letters from text", "clean/Text", "TextCursor", "First 3 letters, last 4 digits, or a middle part",
    [column(kinds="text"), choice("side", "Take from", [("start", "The start"), ("end", "The end"), ("middle", "The middle")], style="segment"),
     f("number", "skip", "Skip this many letters", default=0, min=0, show={"side": ["middle"]}), f("number", "count", "How many letters", default=3, min=1), new_name()],
    "left right mid substring", describe=lambda p: f"Take {p.get('count', 3)} letters from {p.get('column')}")
def text_slice(p, df):
    c, n, side = need(df, p.get("column") or "", "text")[0], whole(p.get("count", 3), "the count", 1), p.get("side") or "start"
    skip = whole(p.get("skip") or 0, "the skip", 0)
    part = {"start": f"[:{n}]", "end": f"[-{n}:]", "middle": f"[{skip}:{skip + n}]"}[side]
    return as_text(df, [c]) + f"{ref(unique_name(df.columns, p.get('name') or f'{c}_{side}'))} = {ref(c)}.str{part}"


@op("text_length", "Measure text", "clean/Text", "Ruler", "Count letters or words in each cell",
    [column(kinds="text"), choice("what", "Count", [("letters", "Letters"), ("words", "Words")], style="segment"), new_name()],
    "length count words characters", describe=lambda p: f"Count {p.get('what') or 'letters'} in {p.get('column')}")
def text_length(p, df):
    c, what = need(df, p.get("column") or "", "text")[0], p.get("what") or "letters"
    return as_text(df, [c]) + f"{ref(unique_name(df.columns, p.get('name') or f'{c}_{what}'))} = {ref(c)}{'.str.split()' if what == 'words' else ''}.str.len()"


# ========================================================================= types

CURRENCY = r"(?i)rs\.?|pkr|usd|eur|gbp|inr|aed|sar|[$€£¥₹₨₩%\s,']"
YES_NO = {"true": True, "yes": True, "y": True, "t": True, "1": True, "on": True, "false": False, "no": False, "n": False, "f": False, "0": False, "off": False}


def to_number_code(df: pd.DataFrame, cols: list[str], comma: bool = False) -> str:
    text = [c for c in cols if kind_of(df[c]) == "text"]
    out = []
    if text:
        swap = r"text = text.str.replace(r'[.\s]', '', regex=True).str.replace(',', '.', regex=False)" + "\n" if comma else ""
        out.append(loop(text, r"text = df[col].astype(str).str.strip().str.replace(r'^\((.*)\)$', r'-\1', regex=True)" + "\n" + swap
                        + f"df[col] = pd.to_numeric(text.str.replace({CURRENCY!r}, '', regex=True), errors='coerce').astype('float64')"))
    for c in cols:
        k = kind_of(df[c])
        if k == "date":
            raise UserError(f"“{c}” holds dates. Use “Pull parts from a date” to get the year, month or day as numbers.")
        if k == "duration":
            out.append(f"{ref(c)} = {ref(c)}.dt.total_seconds()")
        elif k != "text":
            out.append(f"{ref(c)} = {ref(c)}.astype('float64')")
    return "\n".join(out)


MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
DATE_LIKE = rf"(?i)(?:\d{{1,4}}[-/.]\d{{1,2}}[-/.]\d{{1,4}})|(?:\d{{1,2}}[\s-]?(?:{MONTHS}))|(?:(?:{MONTHS})[a-z]*[\s-]+\d)"


def day_first(sample: pd.Series) -> bool:
    """Read 03/04/2024 as 3 April unless the data shows the month comes first."""
    m = sample.astype(str).str.extract(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}").dropna().astype(int)
    if m.empty:
        return False
    if (m[0] > 12).any():
        return True
    return not (m[1] > 12).any()


def number_date_mode(s: pd.Series) -> str | None:
    v = s.dropna().head(500)
    if v.empty:
        return None
    for mode, lo, hi in (("year", 1800, 2200), ("ymd", 18000101, 22001231), ("excel", 20000, 80000), ("unix_s", 1e8, 1e10), ("unix_ms", 1e11, 1e13)):
        if v.between(lo, hi).all():
            return mode
    return None


def to_date_code(df: pd.DataFrame, cols: list[str], how: str = "auto", pattern: str = "") -> str:
    out = []
    for c in cols:
        s, x, kind = df[c], ref(c), kind_of(df[c])
        if kind == "date":
            continue
        if kind == "number":
            mode = how if how in ("excel", "unix_s", "unix_ms") else number_date_mode(s)
            if mode is None:
                raise UserError(f"The numbers in “{c}” do not look like dates.")
            digits = f"{x}.map(lambda v: f'{{v:.0f}}', na_action='ignore')"
            out.append(f"{x} = " + {"excel": f"pd.to_datetime({x}, unit='D', origin='1899-12-30', errors='coerce')",
                                    "unix_s": f"pd.to_datetime({x}, unit='s', errors='coerce')",
                                    "unix_ms": f"pd.to_datetime({x}, unit='ms', errors='coerce')",
                                    "year": f"pd.to_datetime({digits}, format='%Y', errors='coerce')",
                                    "ymd": f"pd.to_datetime({digits}, format='%Y%m%d', errors='coerce')"}[mode])
            continue
        if kind != "text":
            raise UserError(f"“{c}” cannot be turned into dates.")
        if how == "custom":
            if not pattern:
                raise UserError("Type the date pattern, such as %d-%b-%Y.")
            out.append(f"{x} = pd.to_datetime({x}, format={pattern!r}, errors='coerce')")
            continue
        sample = s.dropna().astype(str).head(1000)
        first = {"dmy": True, "mdy": False}.get(how, day_first(sample))
        zoned = sample.str.contains(r"\d{1,2}:\d{2}.*(?:Z|[+-]\d{2}:?\d{2})\s*$", regex=True).any()
        args = "format='mixed', " + ("dayfirst=True, " if first else "") + ("utc=True, " if zoned else "") + "errors='coerce'"
        out.append(f"{x} = pd.to_datetime({x}, {args})" + (".dt.tz_localize(None)" if zoned else ""))
    if not out:
        raise UserError("This is already a date column.")
    return "\n".join(out)


def to_text_code(df: pd.DataFrame, cols: list[str]) -> str:
    out = []
    for c in cols:
        x, s = ref(c), df[c]
        if pt.is_float_dtype(s.dtype) and (s.dropna() % 1 == 0).all():
            out.append(f"{x} = {x}.astype(object).map(lambda v: f'{{v:.0f}}', na_action='ignore')")
        elif kind_of(s) == "date":
            fmt = "%Y-%m-%d" if (s.dropna() == s.dropna().dt.normalize()).all() else "%Y-%m-%d %H:%M:%S"
            out.append(f"{x} = {x}.dt.strftime({fmt!r})")
        else:
            out.append(f"{x} = {x}.astype(str).where({x}.notna())")
    return "\n".join(out)


TYPE_WORDS = {"number": "numbers", "integer": "whole numbers", "date": "dates", "text": "text", "bool": "yes/no", "category": "a category"}


@op("change_type", "Change type", "clean/Types", "Shapes", "Text to numbers, dates, yes/no and back",
    [columns(),
     choice("to", "Turn into", [("number", "Number", "Handles Rs 1,200 and 45% and (300)"), ("integer", "Whole number", "Rounds decimals"), ("date", "Date", "Reads most ways of writing dates"),
                                ("text", "Text", "Good for IDs and phone numbers"), ("bool", "Yes / No", "Reads yes, no, true, 1, 0"), ("category", "Category", "Saves memory on repeated text")], style="cards"),
     choice("date_order", "Dates are written", [("auto", "Work it out for me"), ("dmy", "Day first (31/12/2024)"), ("mdy", "Month first (12/31/2024)"), ("custom", "A pattern I type"),
                                                ("excel", "Excel day numbers"), ("unix_s", "Unix seconds"), ("unix_ms", "Unix milliseconds")], show={"to": ["date"]}),
     f("text", "pattern", "Pattern", show={"to": ["date"], "date_order": ["custom"]}, placeholder="%d-%b-%Y"),
     f("flag", "comma", "Decimals use a comma (1.234,56)", default=False, show={"to": ["number", "integer"]})],
    "convert cast dtype astype datetime numeric string", describe=lambda p: f"Change {names(p.get('columns'))} to {TYPE_WORDS.get(p.get('to') or 'number', '')}")
def change_type(p, df):
    cols, to = need(df, p.get("columns"), label="columns"), p.get("to") or "number"
    if to in ("number", "integer"):
        code = to_number_code(df, cols, bool(p.get("comma")))
        if to == "integer":
            code += "\n" + loop(cols, "df[col] = df[col].round()\nif df[col].notna().all():\n    df[col] = df[col].astype('int64')")
        return code
    if to == "date":
        return to_date_code(df, cols, p.get("date_order") or "auto", p.get("pattern") or "")
    if to == "text":
        return to_text_code(df, cols)
    if to == "category":
        return loop(cols, "df[col] = df[col].astype('category')")
    if to == "bool":
        body = (r"df[col] = df[col].astype(str).str.strip().str.lower().str.replace(r'\.0$', '', regex=True).map(yes_no).astype(object)" + "\n"
                "if df[col].notna().all():\n    df[col] = df[col].astype(bool)")
        return f"yes_no = {YES_NO!r}\n" + loop(cols, body)
    raise UserError("Choose a type.")


def guess_type(s: pd.Series) -> str | None:
    """Would this text column be more useful as numbers, dates or yes/no?"""
    if kind_of(s) != "text":
        return None
    v = s.dropna()
    if v.empty:
        return None
    v = (v.sample(2000, random_state=0) if len(v) > 2000 else v).astype(str).str.strip()
    v = v[v != ""]
    if v.empty:
        return None
    low = set(v.str.lower().unique())
    if len(low) == 2 and low in ({"yes", "no"}, {"true", "false"}, {"y", "n"}):
        return "bool"
    if (v.str.fullmatch(r"\d+") & v.str.startswith("0") & (v.str.len() > 1)).any():
        return None  # phone numbers and codes such as 00123 must stay text
    text = v.str.replace(r"^\((.*)\)$", r"-\1", regex=True).str.replace(CURRENCY, "", regex=True)
    if pd.to_numeric(text, errors="coerce").notna().mean() >= 0.9:
        return "number"
    if v.str.contains(DATE_LIKE, regex=True).mean() >= 0.9:
        if pd.to_datetime(v, format="mixed", dayfirst=day_first(v), errors="coerce", utc=True).notna().mean() >= 0.9:
            return "date"
    return None


@op("auto_types", "Fix all types", "clean/Types", "WandSparkles", "Find numbers, dates and yes/no stored as text and convert them", [],
    "detect infer automatic convert", describe=lambda p: "Fix column types")
def auto_types(p, df):
    found: dict[str, list[str]] = {}
    for c in df.columns:
        t = guess_type(df[c])
        if t:
            found.setdefault(t, []).append(c)
    if not found:
        raise UserError("All columns already have the right type.")
    return "\n".join(change_type({"columns": cs, "to": t}, df) for t, cs in found.items())


@op("clean_names", "Tidy column names", "clean/Types", "Heading", "“Order Date ” becomes order_date",
    [choice("style", "Write names as", [("snake", "order_date"), ("title", "Order Date"), ("trim", "Only trim spaces")], style="segment")],
    "rename header snake_case", describe=lambda p: "Tidy column names")
def clean_names(p, df):
    style = p.get("style") or "snake"
    if style == "trim":
        return r"df.columns = df.columns.str.strip().str.replace(r'\s+', ' ', regex=True)"
    words = r"df.columns.str.strip().str.replace(r'([a-z0-9])([A-Z])', r'\1_\2', regex=True).str.replace(r'[\W_]+', '_', regex=True).str.strip('_')"
    return f"df.columns = {words}" + (".str.lower()" if style == "snake" else ".str.replace('_', ' ').str.title()")


# ======================================================================= numbers


@op("outliers", "Handle outliers", "clean/Numbers", "ChartScatter", "Cap, remove, blank or mark extreme values",
    [columns(kinds="number"),
     choice("method", "An outlier is", [("iqr", "Far from the middle half", "IQR rule, works for most data"), ("zscore", "Far from the average", "Z-score, for bell-shaped data"),
                                        ("percentile", "In the top or bottom few percent", "Percentiles")], style="cards"),
     f("slider", "k", "How far (times the IQR)", min=1, max=4, step=0.5, default=1.5, unit="×", show={"method": ["iqr"]}),
     f("slider", "z", "How far (standard deviations)", min=1.5, max=5, step=0.5, default=3, unit="σ", show={"method": ["zscore"]}),
     f("slider", "pct", "Percent at each end", min=0.5, max=10, step=0.5, default=1, unit="%", show={"method": ["percentile"]}),
     choice("action", "Then", [("cap", "Pull to the limit"), ("remove", "Remove rows"), ("missing", "Make missing"), ("flag", "Mark them")], style="segment")],
    "extreme winsorize iqr zscore anomaly",
    describe=lambda p: {"remove": "Remove", "missing": "Blank", "flag": "Mark"}.get(p.get("action"), "Cap") + f" outliers in {names(p.get('columns'))}")
def outliers(p, df):
    cols = need(df, p.get("columns"), "number", label="columns")
    m, act = p.get("method") or "iqr", p.get("action") or "cap"
    if m == "iqr":
        k = number(p.get("k", 1.5))
        lim = f"q1, q3 = df[col].quantile(0.25), df[col].quantile(0.75)\nlow, high = q1 - {k} * (q3 - q1), q3 + {k} * (q3 - q1)"
    elif m == "zscore":
        z = number(p.get("z", 3))
        lim = f"mean, spread = df[col].mean(), df[col].std()\nlow, high = mean - {z} * spread, mean + {z} * spread"
    else:
        q = number(p.get("pct", 1)) / 100
        lim = f"low, high = df[col].quantile({q:g}), df[col].quantile({1 - q:g})"
    if act == "cap":
        return loop(cols, lim + "\ndf[col] = df[col].astype('float64').clip(low, high)")
    if act == "missing":
        return loop(cols, lim + "\ndf[col] = df[col].where(df[col].between(low, high))")
    if act == "flag":
        return loop(cols, lim + "\ndf[f'{col}_outlier'] = df[col].notna() & ~df[col].between(low, high)")
    return "keep = pd.Series(True, index=df.index)\n" + loop(cols, lim + "\nkeep &= df[col].isna() | df[col].between(low, high)") + "\ndf = df[keep].reset_index(drop=True)"


@op("clip_range", "Limit to a range", "clean/Numbers", "MoveHorizontal", "Keep numbers between a lowest and highest value",
    [columns(kinds="number"), f("number", "low", "Lowest allowed", optional=True), f("number", "high", "Highest allowed", optional=True),
     choice("action", "Values outside", [("clip", "Move to the limit"), ("missing", "Become missing")], style="segment")],
    "min max clip bound", describe=lambda p: f"Limit {names(p.get('columns'))} to {p.get('low') if p.get('low') is not None else '…'}–{p.get('high') if p.get('high') is not None else '…'}")
def clip_range(p, df):
    cols = need(df, p.get("columns"), "number", label="columns")
    lo = number(p["low"]) if p.get("low") not in (None, "") else None
    hi = number(p["high"]) if p.get("high") not in (None, "") else None
    if lo is None and hi is None:
        raise UserError("Type a lowest value, a highest value, or both.")
    if lo is not None and hi is not None and lo > hi:
        raise UserError("The lowest value is above the highest value.")
    if p.get("action") == "missing":
        return loop(cols, f"df[col] = df[col].where(df[col].between({lit(-np.inf if lo is None else lo)}, {lit(np.inf if hi is None else hi)}))")
    return loop(cols, f"df[col] = df[col].clip({lit(lo)}, {lit(hi)})")


@op("round_numbers", "Round numbers", "clean/Numbers", "CircleDot", "To any number of decimals, up or down",
    [columns(kinds="number"), f("number", "places", "Decimals", default=2, min=-6, max=10, help="Use -2 to round to hundreds."),
     choice("how", "Direction", [("near", "Nearest"), ("up", "Up"), ("down", "Down")], style="segment")],
    "decimal floor ceil", describe=lambda p: f"Round {names(p.get('columns'))}")
def round_numbers(p, df):
    cols = need(df, p.get("columns"), "number", label="columns")
    d, how = whole(p.get("places", 2), "decimals", -6, 10), p.get("how") or "near"
    if how == "near":
        return loop(cols, f"df[col] = df[col].round({d})")
    fn = "ceil" if how == "up" else "floor"
    return loop(cols, f"df[col] = np.{fn}(df[col])" if d == 0 else f"df[col] = (np.{fn}((df[col] * 10.0**{d}).round(9)) / 10.0**{d}).round({max(d, 0)})")


# ======================================================== hidden: grid and editors


@op("set_cell", "Edit a cell", "clean/Edit", "Pencil", "", [], hidden=True,
    describe=lambda p: f"Set {p.get('column')} on row {int(p.get('row', 0)) + 1} to " + (f"“{p.get('value')}”" if p.get("value") not in (None, "") else "missing"))
def set_cell(p, df):
    c, r = need(df, p.get("column") or "")[0], int(p.get("row", 0))
    if not 0 <= r < len(df):
        raise UserError("That row no longer exists.")
    s, v, pre, val = df[c], p.get("value"), "", "None"
    plain = not pt.is_extension_array_dtype(s.dtype)
    if v is None or v == "":
        if plain and pt.is_integer_dtype(s.dtype):
            pre = f"{ref(c)} = {ref(c)}.astype('float64')\n"
        elif plain and pt.is_bool_dtype(s.dtype):
            pre = f"{ref(c)} = {ref(c)}.astype(object)\n"
    else:
        value = typed(v, s, c)
        val = lit(value)
        if plain and pt.is_integer_dtype(s.dtype) and isinstance(value, float):
            pre = f"{ref(c)} = {ref(c)}.astype('float64')\n"
        elif isinstance(s.dtype, pd.CategoricalDtype) and str(v) not in map(str, s.cat.categories):
            pre = f"{ref(c)} = {ref(c)}.astype(str).where({ref(c)}.notna())\n"
    return pre + f"df.loc[{r}, {c!r}] = {val}"


@op("delete_rows", "Delete rows", "clean/Edit", "Trash2", "", [], hidden=True, describe=lambda p: f"Delete {plural(len(p.get('rows') or []), 'row')}")
def delete_rows(p, df):
    rows = sorted({int(r) for r in (p.get("rows") or []) if 0 <= int(r) < len(df)})
    if not rows:
        raise UserError("Select some rows first.")
    return f"df = df.drop(index={rows!r}).reset_index(drop=True)"


@op("python", "Python code", "clean/Edit", "Code", "", [], hidden=True, describe=lambda p: "Run Python code")
def python(p, df):
    code = str(p.get("code") or "").strip()
    if not code:
        raise UserError("Write some code first.")
    return code


@op("sql", "SQL query", "clean/Edit", "Database", "", [], hidden=True, describe=lambda p: "SQL: " + " ".join(str(p.get("query") or "").split())[:60])
def sql(p, df, others=None):
    from ..sql import step_code

    return step_code(str(p.get("query") or ""), str(p.get("_self") or "df"), others or {})
