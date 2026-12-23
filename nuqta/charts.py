"""Charts drawn with matplotlib and seaborn. Each chart is generated code, like every other action."""

from __future__ import annotations

import io
import warnings
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from .core import UserError, cols_of, explain, kind_of, need, whole
from .ops.base import AGG_ANY, AGG_WORDS, AGGS, choice, column, columns, f

FONTS = Path(__file__).parent / "fonts"

# Neighbouring colours differ in lightness as well as hue, so they stay apart for colour-blind readers.
PALETTES: dict[str, Any] = {
    "ajrak": ["#22356F", "#E8A21C", "#B02A3C", "#5B9BA8", "#7A5C3E", "#9FB1DE", "#3F7D54", "#D98C7A"],
    "hala": ["#0F6E84", "#F2C14E", "#1F3B73", "#8CC7C0", "#D1603D", "#5E7D3A", "#B8A1C9", "#4A4A4A"],
    "bazaar": ["#C8412B", "#1F7A74", "#F0A93B", "#4B3B6B", "#8DB255", "#E07A8B", "#2F6DB5", "#8A6B4F"],
    "colorblind": "colorblind", "deep": "deep", "muted": "muted", "Set2": "Set2", "tab10": "tab10", "viridis": "viridis", "mako": "mako", "rocket": "rocket",
}
PALETTE_NAMES = [("ajrak", "Ajrak"), ("hala", "Hala tile"), ("bazaar", "Bazaar"), ("colorblind", "Colour-blind safe"), ("deep", "Seaborn deep"), ("muted", "Muted"), ("Set2", "Soft"),
                 ("tab10", "Classic"), ("viridis", "Viridis"), ("mako", "Mako"), ("rocket", "Rocket")]
CMAPS = [("crest", "Crest"), ("Blues", "Blues"), ("YlOrBr", "Amber"), ("rocket_r", "Rocket"), ("mako_r", "Mako"), ("viridis", "Viridis"), ("coolwarm", "Cool to warm"), ("RdBu_r", "Red to blue")]
SIZES = {"wide": (10, 5.4), "square": (7.2, 7), "tall": (7, 9), "large": (14, 7.6)}
STYLES = [("clean", "Clean"), ("minimal", "Minimal"), ("grid", "Full grid"), ("dark", "Dark")]
PERIODS = [("auto", "Work it out"), ("D", "Day"), ("W", "Week"), ("MS", "Month"), ("QS", "Quarter"), ("YS", "Year"), ("h", "Hour")]

LOOK = [
    f("text", "title", "Title", optional=True, placeholder="Written for you if left empty"),
    f("text", "xlabel", "Label below", optional=True), f("text", "ylabel", "Label on the side", optional=True),
    choice("palette", "Colours", PALETTE_NAMES, style="palette"), choice("style", "Style", STYLES, style="segment"),
    choice("frame", "Shape", [("wide", "Wide"), ("square", "Square"), ("tall", "Tall"), ("large", "Large")], style="segment"),
    f("slider", "font", "Text size", min=0.7, max=1.8, step=0.1, default=1.0, unit="×"),
]
AGG_FIELD = choice("agg", "Show the", AGGS[:8])
HUE = column("hue", "Colour by", kinds="text bool number", optional=True)


class Chart:
    def __init__(self, id: str, title: str, group: str, blurb: str, fields: list[dict], build: Callable):
        self.id, self.title, self.group, self.blurb, self.fields, self.build = id, title, group, blurb, fields, build

    def spec(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "group": self.group, "blurb": self.blurb, "fields": self.fields}


CHARTS: dict[str, Chart] = {}


def chart(id: str, title: str, group: str, blurb: str, fields: list[dict]):
    def wrap(fn: Callable) -> Callable:
        CHARTS[id] = Chart(id, title, group, blurb, fields, fn)
        return fn

    return wrap


# ------------------------------------------------------------------ code helpers


class Code(list):
    """Lines of a chart script plus the labels it should end up with."""

    def __init__(self, p: dict[str, Any], df: pd.DataFrame):
        super().__init__()
        self.p, self.df = p, df
        self.title = self.x = self.y = ""
        self.own_figure = False

    def add(self, *lines: str) -> "Code":
        self.extend(lines)
        return self

    def compact(self, axis: str, biggest: float) -> None:
        """Write 1,200,000 as 1.2M on an axis."""
        if biggest >= 10_000:
            self.need_short()
            self.add(f"ax.{axis}axis.set_major_formatter(short)")

    def need_short(self) -> None:
        if not any(ln.startswith("def short") for ln in self):
            self.insert(0, "def short(v, _=None):\n    for size, unit in ((1e9, 'B'), (1e6, 'M'), (1e3, 'K')):\n        if abs(v) >= size:\n            return f'{v / size:.3g}{unit}'\n    return f'{v:.4g}'\n")


def limited(c: Code, col: str, most: int, frame: str = "data") -> None:
    """Too many colours or panels cannot be read; keep the biggest and call the rest Other."""
    s = c.df[col]
    if kind_of(s) in ("text", "bool") or s.nunique() <= most:
        if kind_of(s) != "text" or isinstance(s.dtype, pd.CategoricalDtype) and s.nunique() > most:
            c.add(f"{frame}[{col!r}] = {frame}[{col!r}].astype(str).where({frame}[{col!r}].notna())")
        if s.nunique() > most:
            c.add(f"biggest = {frame}[{col!r}].value_counts().index[:{most - 1}]",
                  f"{frame}[{col!r}] = {frame}[{col!r}].where({frame}[{col!r}].isin(biggest) | {frame}[{col!r}].isna(), 'Other')")


def period_for(s: pd.Series, chosen: str | None) -> str:
    if chosen and chosen != "auto":
        return chosen
    v = s.dropna()
    days = (v.max() - v.min()).days if len(v) else 0
    return "h" if days < 3 else "D" if days <= 92 else "W" if days <= 370 else "MS" if days <= 3650 else "YS"


PERIOD_TEXT = {"h": "%d %b %H:00", "D": "%d %b %Y", "W": "%d %b %Y", "MS": "%b %Y", "QS": "%b %Y", "YS": "%Y"}


def value(p: dict[str, Any], df: pd.DataFrame, name: str = "y") -> tuple[str | None, str, str]:
    """(column, aggregate, label) for the measured value; without a column, rows are counted."""
    y, how = p.get(name), p.get("agg") or "sum"
    if not y:
        return None, "size", "Rows"
    need(df, y, *(() if how in AGG_ANY else ("number", "bool")))
    if how in ("min", "max", "first", "last"):
        need(df, y, "number")
    return y, how, f"{AGG_WORDS[how]} of {y}" if how not in ("count", "nunique") else f"{'Count' if how == 'count' else 'Different values'} of {y}"


def grouped(keys: str, y: str | None, how: str, name: str) -> str:
    return f"df.groupby({keys}, observed=True)" + (f".size().rename({name!r})" if y is None else f"[{y!r}].{how}().rename({name!r})")


def sample(c: Code, most: int, cols: list[str], frame: str = "df") -> None:
    n = len(c.df[cols].dropna())
    if n == 0:
        raise UserError("These columns have no rows where all values are filled in.")
    c.add(f"data = {frame}[{list(dict.fromkeys(cols))!r}].dropna()" + (f".sample({most}, random_state=0)" if n > most else ".copy()"))


def cat_order(c: Code, x: str, most: int) -> None:
    c.add(f"data[{x!r}] = data[{x!r}].astype(str)", f"order = data[{x!r}].value_counts().index[:{most}]", f"data = data[data[{x!r}].isin(order)]")


def spread(df: pd.DataFrame, col: str) -> None:
    if df[col].nunique() < 2:
        raise UserError(f"“{col}” needs at least two different values for this chart.")


# ======================================================================= compare


@chart("bar", "Bar chart", "Compare", "Totals or counts for each category",
       [column("x", "Category"), column("y", "Value", kinds="number", optional=True, help="Leave empty to count rows."), AGG_FIELD, column("hue", "Split by", kinds="text bool", optional=True),
        choice("mode", "Split bars are", [("grouped", "Side by side"), ("stacked", "Stacked"), ("share", "100%")], style="segment", show={"hue": ["*"]}),
        choice("orient", "Direction", [("auto", "Best fit"), ("v", "Upright"), ("h", "Sideways")], style="segment"),
        choice("sort", "Order", [("value", "Largest first"), ("asc", "Smallest first"), ("name", "By name")], style="segment"),
        f("number", "top", "Show at most", default=15, min=1, max=60), choice("period", "Group dates by", PERIODS, only_if_date="x"), f("flag", "labels", "Write the values", default=True)])
def bar(p, df, c: Code):
    x = need(df, p.get("x") or "", label="category")[0]
    y, how, label = value(p, df)
    hue, top, sort = p.get("hue") if p.get("hue") != x else None, whole(p.get("top", 15), "the limit", 1, 60), p.get("sort") or "value"
    is_date = kind_of(df[x]) == "date"
    src = "df"
    if is_date:
        per = period_for(df[x], p.get("period"))
        c.add(f"df = df.dropna(subset=[{x!r}]).copy()", f"df[{x!r}] = df[{x!r}].dt.to_period({ {'MS': 'M', 'QS': 'Q', 'YS': 'Y'}.get(per, per)!r}).dt.start_time")
        sort, top = "name", max(top, 60)
    if hue:
        need(df, hue)
        if not is_date:
            c.add("df = df.copy()")
        limited(c, hue, 8, src)
    c.add(f"totals = {grouped(repr(x), y, how, 'value')}")
    pick = {"value": "totals.sort_values(ascending=False)", "asc": "totals.sort_values(ascending=False)", "name": "totals.sort_index()"}[sort]
    c.add(f"totals = {pick}.{'tail' if is_date else 'head'}({top})" + (".sort_values()" if sort == "asc" else ""))
    found = df[x].nunique()
    if hue:
        c.add(f"table = {grouped(repr([x, hue]), y, how, 'value')}.unstack().reindex(totals.index).fillna(0)")
    else:
        c.add("table = totals.to_frame()")
    fmt = f".strftime({PERIOD_TEXT[period_for(df[x], p.get('period'))]!r})" if is_date else ".astype(str)"
    c.add(f"table.index = pd.Index(table.index){fmt}")
    if hue and p.get("mode") == "share":
        c.add("table = table.div(table.sum(axis=1), axis=0) * 100")
        label = f"Share of {label[:1].lower() + label[1:]} (%)"
    names = df[x].dropna().astype(str)
    long = names.str.len().quantile(0.9) if len(names) else 0
    orient = p.get("orient") or "auto"
    side = orient == "h" or (orient == "auto" and not is_date and (long > 12 or min(found, top) > 9))
    if side:
        c.add("table = table[::-1]")
    stacked = bool(hue) and (p.get("mode") or "grouped") != "grouped"
    c.add(f"table.plot.{'barh' if side else 'bar'}(ax=ax, width={0.72 if stacked or not hue else 0.8}, stacked={stacked}, color=colors{'' if hue else '[0]'}, legend={bool(hue)}, edgecolor='none')")
    if hue:
        c.add(f"ax.legend(title={hue!r}, frameon=False, bbox_to_anchor=(1.01, 1), loc='upper left')")
    biggest = float(df.groupby(x, observed=True)[y].agg(how).abs().max()) if y else float(df[x].value_counts().max())
    share = hue and p.get("mode") == "share"
    if not share:
        c.compact("x" if side else "y", biggest)
    if p.get("labels", True) and min(found, top) * (df[hue].nunique() if hue and not stacked else 1) <= 40 and not (stacked and not share):
        c.need_short()
        c.add("for bars in ax.containers:", "    ax.bar_label(bars, fmt=lambda v: f'{v:.0f}%' if v >= 6 else '', label_type='center', color='white', fontsize='small')" if share
              else "    ax.bar_label(bars, fmt=short, padding=3, fontsize='small')")
        if not share:
            c.add(f"ax.margins({'x' if side else 'y'}=0.1)")
    if not side:
        c.add("ax.tick_params(axis='x', rotation=0)" if long * min(found, top) < 90 and not is_date else "plt.setp(ax.get_xticklabels(), rotation=40, ha='right', rotation_mode='anchor')")
    c.add(f"ax.grid(axis='{'y' if side else 'x'}', visible=False)")
    c.title = f"{label} by {x}" + (f" and {hue}" if hue else "") + (f" (top {top} of {found:,})" if found > top and not is_date and sort == "value" else "")
    c.x, c.y = (label, x) if side else (x, label)


@chart("lollipop", "Lollipop", "Compare", "A lighter bar chart for many categories",
       [column("x", "Category"), column("y", "Value", kinds="number", optional=True, help="Leave empty to count rows."), AGG_FIELD, f("number", "top", "Show at most", default=20, min=1, max=60), f("flag", "labels", "Write the values", default=True)])
def lollipop(p, df, c):
    x = need(df, p.get("x") or "", label="category")[0]
    y, how, label = value(p, df)
    top = whole(p.get("top", 20), "the limit", 1, 60)
    c.need_short()
    c.add(f"data = {grouped(repr(x), y, how, 'value')}.nlargest({top})[::-1]", "names = data.index.astype(str)", "ax.hlines(names, 0, data, color=colors[0], lw=2, alpha=0.45)", "ax.plot(data, names, 'o', ms=9, color=colors[0])")
    if p.get("labels", True):
        c.add("for name, v in zip(names, data):", "    ax.annotate(short(v), (v, name), xytext=(10, 0), textcoords='offset points', va='center', fontsize='small')", "ax.margins(x=0.1)")
    c.add("ax.xaxis.set_major_formatter(short)", "ax.grid(axis='y', visible=False)")
    c.title, c.x, c.y = f"{label} by {x}", label, x


@chart("pareto", "Pareto (80/20)", "Compare", "Which few categories make up most of the total",
       [column("x", "Category"), column("y", "Value", kinds="number", optional=True, help="Leave empty to count rows."), f("number", "top", "Show at most", default=15, min=2, max=40)])
def pareto(p, df, c):
    x = need(df, p.get("x") or "", label="category")[0]
    y, how, label = value({**p, "agg": "sum"}, df)
    top = whole(p.get("top", 15), "the limit", 2, 40)
    c.need_short()
    c.add(f"data = {grouped(repr(x), y, how, 'value')}.sort_values(ascending=False)", "share = data.cumsum() / data.sum() * 100", f"data, share = data.head({top}), share.head({top})", "names = data.index.astype(str)",
          "ax.bar(names, data, color=colors[0], width=0.72)", "ax.yaxis.set_major_formatter(short)", "ax2 = ax.twinx()", "ax2.plot(names, share, color=colors[1], marker='o', lw=2.4)", "ax2.axhline(80, color=colors[2], ls='--', lw=1.2)",
          "ax2.set(ylim=(0, 105), ylabel='Running share (%)')", "ax2.grid(False)", "ax2.spines['right'].set_visible(False)", "ax.grid(axis='x', visible=False)", "plt.setp(ax.get_xticklabels(), rotation=40, ha='right', rotation_mode='anchor')")
    c.title, c.x, c.y = f"Which {x} makes up 80% of the total", x, label


@chart("waterfall", "Waterfall", "Compare", "How each part adds up to the total", [column("x", "Step or category"), column("y", "Change", kinds="number"), f("number", "top", "Show at most", default=12, min=2, max=30)])
def waterfall(p, df, c):
    x, y, top = need(df, p.get("x") or "", label="category")[0], need(df, p.get("y") or "", "number", label="value")[0], whole(p.get("top", 12), "the limit", 2, 30)
    c.need_short()
    c.add(f"data = df.groupby({x!r}, observed=True, sort=False)[{y!r}].sum()", f"if len(data) > {top}:", f"    keep = data.abs().nlargest({top - 1}).index", "    rest = data[~data.index.isin(keep)].sum()", "    data = data[data.index.isin(keep)]", "    data.loc['Other'] = rest",
          "ends = data.cumsum()", "starts = ends - data", "names = [*data.index.astype(str), 'Total']", "ax.bar(names[:-1], data, bottom=starts, color=np.where(data >= 0, colors[0], colors[2]), width=0.66)", "ax.bar('Total', ends.iloc[-1], color=colors[1], width=0.66)",
          "for i, (v, end, start) in enumerate(zip(data, ends, starts)):", "    ax.annotate(('+' if v >= 0 else '') + short(v), (i, max(end, start)), xytext=(0, 4), textcoords='offset points', ha='center', fontsize='small')", "ax.annotate(short(ends.iloc[-1]), (len(data), max(ends.iloc[-1], 0)), xytext=(0, 4), textcoords='offset points', ha='center', fontsize='small', weight='bold')",
          "ax.axhline(0, color='0.5', lw=0.8)", "ax.margins(y=0.12)", "ax.yaxis.set_major_formatter(short)", "ax.grid(axis='x', visible=False)", "plt.setp(ax.get_xticklabels(), rotation=35, ha='right', rotation_mode='anchor')")
    c.title, c.x, c.y = f"How {x} adds up to total {y}", "", y


# ========================================================================= trend


def date_ticks(c, df, x):
    """Few enough dates along the bottom that they never run into each other."""
    if kind_of(df[x]) == "date":
        c.add("import matplotlib.dates as mdates", "ticks = mdates.AutoDateLocator(minticks=3, maxticks=7)", "ax.xaxis.set_major_locator(ticks)", "ax.xaxis.set_major_formatter(mdates.AutoDateFormatter(ticks))")


@chart("line", "Line chart", "Trend", "How something changes over time",
       [column("x", "Across", kinds="date number text", help="Usually a date."), columns("y", "Values", kinds="number", optional=True, default="none", help="Leave empty to count rows."), choice("agg", "Show the", AGGS[:8]), column("hue", "One line for each", kinds="text bool", optional=True),
        choice("period", "Group dates by", PERIODS, only_if_date="x"), f("flag", "markers", "Dots on the line", default=False), f("flag", "area", "Fill below the line", default=False)])
def line(p, df, c):
    x = need(df, p.get("x") or "", label="column to go across")[0]
    ys, how, hue = [y for y in (p.get("y") or []) if y], p.get("agg") or "sum", p.get("hue") or None
    if isinstance(p.get("y"), str):
        ys = [p["y"]]
    if ys and how not in ("count", "nunique"):
        need(df, ys, "number")
    if len(ys) > 1 and hue:
        raise UserError("Choose several values, or one value split by a column, but not both.")
    if kind_of(df[x]) == "date":
        per = period_for(df[x], p.get("period"))
        key = f"pd.Grouper(key={x!r}, freq={per!r})"
        spread(df, x)
    else:
        key, per = repr(x), None
    c.add(f"data = df.dropna(subset=[{x!r}]).copy()")
    if hue:
        need(df, hue)
        limited(c, hue, 8)
        c.add(f"table = data.groupby([{key}, {hue!r}], observed=True)" + (f"[{ys[0]!r}].{how}()" if ys else ".size()") + ".unstack()" + (".fillna(0)" if how in ("sum", "count", "nunique") or not ys else ""))
    else:
        c.add(f"table = data.groupby({key}, observed=True)" + (f"[{ys!r}].{how}()" if ys else ".size().to_frame('Rows')"))
    kind = kind_of(df[x])
    c.add("across = table.index" + (".astype(str)" if kind == "text" else ""), "for i, name in enumerate(table.columns):", f"    ax.plot(across, table[name], color=colors[i % len(colors)], lw=2.4, label=str(name)" + (", marker='o', ms=5)" if p.get("markers") else ")"))
    if p.get("area"):
        c.add("    ax.fill_between(across, table[name], alpha=0.12, color=colors[i % len(colors)], lw=0)")
    if hue or len(ys) > 1:
        c.add(f"ax.legend(title={hue!r}, frameon=False, bbox_to_anchor=(1.01, 1), loc='upper left')")
    c.add("ax.margins(x=0.01)")
    c.need_short()
    c.add("if table.abs().max().max() >= 10_000:", "    ax.yaxis.set_major_formatter(short)")
    if kind == "text":
        c.add("plt.setp(ax.get_xticklabels(), rotation=40, ha='right', rotation_mode='anchor')")
    label = (AGG_WORDS[how] + " of " + (ys[0] if len(ys) == 1 else "values")) if ys else "Rows"
    date_ticks(c, df, x)
    when = {"h": "hour", "D": "day", "W": "week", "MS": "month", "QS": "quarter", "YS": "year"}.get(per or "")
    c.title, c.x, c.y = f"{label} by {when or x}" + (f" for each {hue}" if hue else ""), x, label


@chart("area", "Stacked area", "Trend", "Parts of a total over time",
       [column("x", "Across", kinds="date number"), column("y", "Value", kinds="number", optional=True, help="Leave empty to count rows."), choice("agg", "Show the", [("sum", "Total"), ("count", "Count of values")], style="segment"), column("hue", "Layers", kinds="text bool"),
        choice("period", "Group dates by", PERIODS, only_if_date="x"), f("flag", "share", "Show as 100%", default=False)])
def area(p, df, c):
    x, hue = need(df, p.get("x") or "", "date", "number", label="column to go across")[0], need(df, p.get("hue") or "", label="column for the layers")[0]
    y, how, label = value(p, df)
    key = f"pd.Grouper(key={x!r}, freq={period_for(df[x], p.get('period'))!r})" if kind_of(df[x]) == "date" else repr(x)
    spread(df, x)
    c.add(f"data = df.dropna(subset=[{x!r}]).copy()")
    limited(c, hue, 8)
    c.add(f"table = data.groupby([{key}, {hue!r}], observed=True)" + (f"[{y!r}].{how}()" if y else ".size()") + ".unstack().fillna(0)", "table = table[table.sum().sort_values(ascending=False).index]")
    if p.get("share"):
        c.add("table = table.div(table.sum(axis=1).replace(0, np.nan), axis=0).fillna(0) * 100")
        label = "Share (%)"
    c.need_short()
    c.add("ax.stackplot(table.index, table.T.to_numpy(), labels=table.columns.astype(str), colors=colors, alpha=0.9, lw=0)", "ax.margins(x=0)", "ax.yaxis.set_major_formatter(short)", f"ax.legend(title={hue!r}, frameon=False, bbox_to_anchor=(1.01, 1), loc='upper left')")
    date_ticks(c, df, x)
    c.title, c.x, c.y = f"{label} over time by {hue}", x, label


@chart("calendar", "Calendar", "Trend", "Busy and quiet days across the year", [column("x", "Date", kinds="date"), column("y", "Value", kinds="number", optional=True, help="Leave empty to count rows."), AGG_FIELD, choice("cmap", "Colours", CMAPS)])
def calendar(p, df, c):
    x = need(df, p.get("x") or "", "date", label="date")[0]
    y, how, label = value(p, df)
    c.add(f"data = df.dropna(subset=[{x!r}])", f"last = data[{x!r}].max().normalize()", f"data = data[data[{x!r}] > last - pd.Timedelta(weeks=53)]", f"days = data.groupby(data[{x!r}].dt.normalize())" + (f"[{y!r}].{how}()" if y else ".size()"), "days = days.reindex(pd.date_range(days.index.min(), last))",
          "week = days.index - pd.to_timedelta(days.index.day_of_week, unit='D')", "table = pd.DataFrame({'day': days.index.day_of_week, 'week': week, 'value': days.to_numpy()}).pivot(index='day', columns='week', values='value').reindex(range(7))",
          f"sns.heatmap(table.astype('float64'), ax=ax, cmap={p.get('cmap') or 'crest'!r}, square=True, linewidths=1.5, cbar_kws={{'label': {label!r}, 'shrink': 0.6, 'pad': 0.02}}, yticklabels=['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'])",
          "marks = [i for i, w in enumerate(table.columns) if i == 0 or w.month != table.columns[i - 1].month]", "marks = [m for m, after in zip(marks, [*marks[1:], 99]) if after - m > 2]", "ax.set_xticks([m + 0.5 for m in marks], [table.columns[m].strftime('%b %y') for m in marks], rotation=0)", "ax.tick_params(left=False, bottom=False)", "plt.setp(ax.get_yticklabels(), rotation=0)")
    c.title, c.x, c.y = f"{label} by day", "", ""


# ================================================================== distribution


@chart("hist", "Histogram", "Distribution", "How often each range of values appears",
       [column("x", "Values", kinds="number date"), column("hue", "Colour by", kinds="text bool", optional=True), f("slider", "bins", "Number of bars", min=5, max=100, step=1, default=30), choice("stat", "Show", [("count", "Counts"), ("percent", "Percent")], style="segment"),
        f("flag", "kde", "Add a smooth curve", default=True), f("flag", "mean", "Mark average and median", default=False), f("flag", "log", "Log scale", default=False)])
def hist(p, df, c):
    x, hue, isnum = need(df, p.get("x") or "", "number", "date", label="column of values")[0], p.get("hue") or None, kind_of(df[p.get("x")]) == "number"
    spread(df, x)
    c.add(f"data = df[{[x] + ([hue] if hue and hue != x else [])!r}].replace([np.inf, -np.inf], np.nan).dropna(subset=[{x!r}]).copy()")
    log = p.get("log") and isnum
    if log:
        c.add(f"data = data[data[{x!r}] > 0]")
        if not (df[x] > 0).any():
            raise UserError("A log scale needs values above zero.")
    if hue:
        need(df, hue)
        limited(c, hue, 6)
    c.add(f"sns.histplot(data=data, x={x!r}, " + (f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], multiple='layer', alpha=0.5, " if hue else "color=colors[0], alpha=0.85, ") + f"bins={whole(p.get('bins', 30), 'bars', 2, 200)}, stat={p.get('stat') or 'count'!r}, kde={bool(p.get('kde', True)) and isnum}, log_scale={bool(log)}, edgecolor='white', linewidth=0.6, ax=ax)")
    if p.get("mean") and isnum:
        c.add(f"mean, median = data[{x!r}].mean(), data[{x!r}].median()", "ax.axvline(mean, color=colors[2], lw=2, label=f'Average {mean:,.4g}')", "ax.axvline(median, color=colors[1], lw=2, ls='--', label=f'Median {median:,.4g}')")
        if not hue:
            c.add("ax.legend(frameon=False)")
    if isnum and not log:
        c.compact("x", float(df[x].abs().replace(np.inf, np.nan).max()))
    if hue:
        c.add("sns.move_legend(ax, 'upper left', bbox_to_anchor=(1.01, 1), frameon=False)")
    c.title, c.x, c.y = f"Spread of {x}" + (f" by {hue}" if hue else ""), x, "Percent of rows" if p.get("stat") == "percent" else "Rows"


@chart("kde", "Density curve", "Distribution", "A smooth histogram for comparing groups", [column("x", "Values", kinds="number"), column("hue", "One curve for each", kinds="text bool", optional=True), f("flag", "fill", "Fill the curves", default=True)])
def kde(p, df, c):
    x, hue = need(df, p.get("x") or "", "number", label="column of values")[0], p.get("hue") or None
    spread(df, x)
    sample(c, 50_000, [x] + ([need(df, hue)[0]] if hue else []))
    if hue:
        limited(c, hue, 6)
    c.add(f"sns.kdeplot(data=data, x={x!r}, " + (f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], common_norm=False, " if hue else "color=colors[0], ") + f"fill={bool(p.get('fill', True))}, alpha={0.3 if p.get('fill', True) else 1}, linewidth=2.2, cut=0, warn_singular=False, ax=ax)")
    if hue:
        c.add("sns.move_legend(ax, 'upper left', bbox_to_anchor=(1.01, 1), frameon=False)")
    c.compact("x", float(df[x].abs().max()))
    c.title, c.x, c.y = f"Spread of {x}" + (f" by {hue}" if hue else ""), x, "Density"


def _groups(kind: str):
    def build(p, df, c):
        y, x, hue = need(df, p.get("y") or "", "number", label="column of values")[0], p.get("x") or None, p.get("hue") or None
        cols = [y] + [need(df, k)[0] for k in (x, hue) if k]
        sample(c, 8_000 if kind == "strip" else 200_000, cols)
        if x:
            cat_order(c, x, whole(p.get("top", 12), "the limit", 1, 40))
        if hue and hue != x:
            limited(c, hue, 6)
        long = bool(x) and df[x].dropna().astype(str).str.len().quantile(0.9) * min(df[x].nunique(), 12) > 90
        xy = (f"x={y!r}, y={x!r}" if long else f"x={x!r}, y={y!r}") if x else f"x={y!r}"
        colour = f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], " if hue else (f"hue={x!r}, hue_order=order, palette=[colors[i % len(colors)] for i in range(len(order))], legend=False, " if x else "color=colors[0], ")
        extra = {"box": "width=0.6, linewidth=1.3, fliersize=3", "violin": "inner='quart', linewidth=1.1, cut=0, density_norm='width'", "strip": f"size=4, alpha=0.55, jitter=0.28{', dodge=True' if hue and hue != x else ''}"}[kind]
        c.add(f"sns.{kind}plot(data=data, {xy}, {'order=order, ' if x else ''}{colour}{extra}, ax=ax)")
        if p.get("points") and kind != "strip":
            c.add(f"few = data.sample(min(len(data), 1500), random_state=0)", f"sns.stripplot(data=few, {xy}, {'order=order, ' if x else ''}color='0.25', size=2.6, alpha=0.4, ax=ax)")
        if hue and hue != x:
            c.add("sns.move_legend(ax, 'upper left', bbox_to_anchor=(1.01, 1), frameon=False)")
        c.compact("x" if long or not x else "y", float(df[y].abs().max()))
        c.title, c.x, c.y = f"{y} by {x}" if x else f"Spread of {y}", (y if long or not x else x), (x if long else y if x else "")

    return build


_GROUP_FIELDS = [column("y", "Values", kinds="number"), column("x", "For each", optional=True), column("hue", "Colour by", kinds="text bool", optional=True), f("number", "top", "Most groups to show", default=12, min=1, max=40)]
chart("box", "Box plot", "Distribution", "Middle, spread and outliers for each group", [*_GROUP_FIELDS, f("flag", "points", "Show the points too", default=False)])(_groups("box"))
chart("violin", "Violin plot", "Distribution", "The full shape of each group", [*_GROUP_FIELDS, f("flag", "points", "Show the points too", default=False)])(_groups("violin"))
chart("strip", "Dot strip", "Distribution", "Every value as a dot", _GROUP_FIELDS)(_groups("strip"))


@chart("ridge", "Ridge plot", "Distribution", "Stacked curves for many groups", [column("x", "Values", kinds="number"), column("hue", "One ridge for each", kinds="text bool"), f("number", "top", "Most groups to show", default=8, min=2, max=20)])
def ridge(p, df, c):
    x, g, top = need(df, p.get("x") or "", "number", label="column of values")[0], need(df, p.get("hue") or "", label="column for the ridges")[0], whole(p.get("top", 8), "the limit", 2, 20)
    ok = df[[x, g]].dropna().groupby(g, observed=True)[x].agg(["size", "nunique"])
    if not ((ok["size"] > 2) & (ok["nunique"] > 1)).any():
        raise UserError("There are not enough values in each group to draw curves.")
    c.add("from scipy.stats import gaussian_kde", f"data = df[[{x!r}, {g!r}]].dropna()", f"sizes = data.groupby({g!r}, observed=True)[{x!r}].agg(['size', 'nunique', 'median'])", f"groups = sizes[(sizes['size'] > 2) & (sizes['nunique'] > 1)].nlargest({top}, 'size').sort_values('median').index",
          f"grid = np.linspace(data[{x!r}].quantile(0.002), data[{x!r}].quantile(0.998), 300)", "for i, name in enumerate(groups):", f"    curve = gaussian_kde(data.loc[data[{g!r}] == name, {x!r}])(grid)", "    top = i + curve / curve.max() * 1.7", "    ax.fill_between(grid, i, top, color=colors[i % len(colors)], alpha=0.8, zorder=len(groups) - i)",
          "    ax.plot(grid, top, color='white', lw=1.4, zorder=len(groups) - i)", "ax.set_yticks(range(len(groups)), [str(n) for n in groups])", "ax.grid(axis='y', visible=False)")
    c.compact("x", float(df[x].abs().max()))
    c.title, c.x, c.y = f"Spread of {x} for each {g}", x, ""


@chart("ecdf", "Cumulative curve", "Distribution", "What share of rows is below a value", [column("x", "Values", kinds="number"), column("hue", "One curve for each", kinds="text bool", optional=True)])
def ecdf(p, df, c):
    x, hue = need(df, p.get("x") or "", "number", label="column of values")[0], p.get("hue") or None
    sample(c, 100_000, [x] + ([need(df, hue)[0]] if hue else []))
    if hue:
        limited(c, hue, 6)
    c.add(f"sns.ecdfplot(data=data, x={x!r}, " + (f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], " if hue else "color=colors[0], ") + "stat='percent', linewidth=2.4, ax=ax)")
    if hue:
        c.add("sns.move_legend(ax, 'upper left', bbox_to_anchor=(1.01, 1), frameon=False)")
    c.compact("x", float(df[x].abs().max()))
    c.title, c.x, c.y = f"Share of rows at or below each {x}", x, "Percent of rows"


# ================================================================== relationship


@chart("scatter", "Scatter plot", "Relationship", "Do two numbers move together",
       [column("x", "Across", kinds="number date"), column("y", "Up", kinds="number"), HUE, column("size", "Size by", kinds="number", optional=True), f("flag", "trend", "Add a trend line", default=True), f("flag", "logx", "Log scale across", default=False), f("flag", "logy", "Log scale up", default=False)])
def scatter(p, df, c):
    x, y = need(df, p.get("x") or "", "number", "date", label="column to go across")[0], need(df, p.get("y") or "", "number", label="column to go up")[0]
    hue, size = p.get("hue") or None, p.get("size") or None
    if hue:
        need(df, hue)
    if size:
        need(df, size, "number")
    sample(c, 10_000, [x, y, *[k for k in (hue, size) if k]])
    many = len(df) > 3000
    cat = hue and (kind_of(df[hue]) != "number" or df[hue].nunique() <= 8)
    if hue and cat:
        limited(c, hue, 8)
    colour = (f"hue={hue!r}, palette=" + (f"colors[:data[{hue!r}].nunique()]" if cat else "'crest'") + ", ") if hue else "color=colors[0], "
    c.add(f"sns.scatterplot(data=data, x={x!r}, y={y!r}, {colour}" + (f"size={size!r}, sizes=(20, 420), " if size else f"s={22 if many else 46}, ") + f"alpha={0.45 if many else 0.75}, edgecolor='white', linewidth=0.4, ax=ax)")
    if p.get("trend", True) and kind_of(df[x]) == "number" and df[x].nunique() > 1 and not p.get("logx") and not p.get("logy"):
        c.add(f"slope, start = np.polyfit(data[{x!r}].astype(float), data[{y!r}].astype(float), 1)", f"ends = np.array([data[{x!r}].min(), data[{x!r}].max()], dtype=float)", "ax.plot(ends, start + slope * ends, color=colors[2], lw=2.2)",
              f"r = data[{x!r}].corr(data[{y!r}])", "ax.annotate(f'r = {r:.2f}', (0.99, 0.98), xycoords='axes fraction', ha='right', va='top', weight='bold', color=colors[2])")
    for flag, ax_name, col in (("logx", "x", x), ("logy", "y", y)):
        if p.get(flag) and kind_of(df[col]) == "number":
            if not (df[col] > 0).any():
                raise UserError("A log scale needs values above zero.")
            c.add(f"ax.set_{ax_name}scale('log')")
        elif kind_of(df[col]) == "number":
            c.compact(ax_name, float(df[col].abs().max()))
    if hue or size:
        c.add("sns.move_legend(ax, 'upper left', bbox_to_anchor=(1.01, 1), frameon=False)")
    c.title, c.x, c.y = f"{y} against {x}", x, y


@chart("hexbin", "Hexbin", "Relationship", "A scatter plot for very many points", [column("x", "Across", kinds="number"), column("y", "Up", kinds="number"), f("slider", "grid", "Detail", min=8, max=80, step=2, default=28), choice("cmap", "Colours", CMAPS)])
def hexbin(p, df, c):
    x, y = need(df, p.get("x") or "", "number", label="column to go across")[0], need(df, p.get("y") or "", "number", label="column to go up")[0]
    sample(c, 1_000_000, [x, y])
    c.add(f"cells = ax.hexbin(data[{x!r}], data[{y!r}], gridsize={whole(p.get('grid', 28), 'detail', 4, 200)}, cmap={p.get('cmap') or 'crest'!r}, mincnt=1, linewidths=0.2)", "fig.colorbar(cells, ax=ax, label='Rows', pad=0.02)", "ax.grid(False)")
    c.compact("x", float(df[x].abs().max()))
    c.compact("y", float(df[y].abs().max()))
    c.title, c.x, c.y = f"Where {x} and {y} gather", x, y


@chart("density2d", "Contour map", "Relationship", "Smooth hills where points are dense", [column("x", "Across", kinds="number"), column("y", "Up", kinds="number"), f("flag", "points", "Show the points", default=True), choice("cmap", "Colours", CMAPS)])
def density2d(p, df, c):
    x, y = need(df, p.get("x") or "", "number", label="column to go across")[0], need(df, p.get("y") or "", "number", label="column to go up")[0]
    spread(df, x), spread(df, y)
    if x == y:
        raise UserError("Choose two different columns.")
    sample(c, 5_000, [x, y])
    if p.get("points", True):
        c.add(f"ax.plot(data[{x!r}], data[{y!r}], '.', ms=3, color='0.6', alpha=0.5)")
    c.add(f"sns.kdeplot(data=data, x={x!r}, y={y!r}, fill=True, cmap={p.get('cmap') or 'crest'!r}, levels=9, thresh=0.05, alpha=0.8, warn_singular=False, ax=ax)")
    c.title, c.x, c.y = f"Where {x} and {y} gather", x, y


@chart("joint", "Scatter with margins", "Relationship", "A scatter plot plus the spread of each side", [column("x", "Across", kinds="number"), column("y", "Up", kinds="number"), column("hue", "Colour by", kinds="text bool", optional=True)])
def joint(p, df, c):
    x, y, hue = need(df, p.get("x") or "", "number", label="column to go across")[0], need(df, p.get("y") or "", "number", label="column to go up")[0], p.get("hue") or None
    spread(df, x), spread(df, y)
    if x == y:
        raise UserError("Choose two different columns.")
    sample(c, 5_000, [x, y] + ([need(df, hue)[0]] if hue else []))
    if hue:
        limited(c, hue, 6)
    c.own_figure = True
    c.add(f"g = sns.jointplot(data=data, x={x!r}, y={y!r}, " + (f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], " if hue else "color=colors[0], marginal_kws={'bins': 30}, ") + "height=7, alpha=0.6, s=28)", "fig, ax = g.figure, g.ax_joint")
    c.title, c.x, c.y = f"{y} against {x}", x, y


@chart("pair", "Pair plot", "Relationship", "Every number against every other", [columns("columns", "Numbers", kinds="number", default="first4", help="Up to 6 columns."), column("hue", "Colour by", kinds="text bool", optional=True)])
def pair(p, df, c):
    cols, hue = need(df, p.get("columns"), "number", label="columns"), p.get("hue") or None
    if not 2 <= len(cols) <= 6:
        raise UserError("Choose between 2 and 6 columns.")
    sample(c, 1500, cols + ([need(df, hue)[0]] if hue else []))
    if hue:
        limited(c, hue, 6)
    c.own_figure = True
    c.add(f"g = sns.pairplot(data, vars={cols!r}, " + (f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], " if hue else "") + f"corner=True, height={2.6 if len(cols) < 4 else 2}, plot_kws={{'s': 16, 'alpha': 0.5" + ("}" if hue else ", 'color': colors[0]}") + ("" if hue else ", diag_kws={'color': colors[0]}") + ")", "fig, ax = g.figure, None")
    c.title = "How the numbers relate"


@chart("scatter3d", "3D scatter", "Relationship", "Three numbers at once", [column("x", "Across", kinds="number"), column("y", "Deep", kinds="number"), column("z", "Up", kinds="number"), column("hue", "Colour by", kinds="text bool", optional=True), f("slider", "turn", "Turn", min=-180, max=180, step=5, default=-60, unit="°")])
def scatter3d(p, df, c):
    x, y, z = (need(df, p.get(k) or "", "number", label=w)[0] for k, w in (("x", "column to go across"), ("y", "column to go deep"), ("z", "column to go up")))
    hue = p.get("hue") or None
    sample(c, 4_000, [x, y, z] + ([need(df, hue)[0]] if hue else []))
    if hue:
        limited(c, hue, 8)
    c.own_figure = True
    c.add("fig = plt.figure(figsize=size)", "ax = fig.add_subplot(projection='3d')")
    if hue:
        c.add(f"for i, (name, part) in enumerate(data.groupby({hue!r}, observed=True)):", f"    ax.scatter(part[{x!r}], part[{y!r}], part[{z!r}], s=18, alpha=0.7, color=colors[i % len(colors)], label=str(name))", f"ax.legend(title={hue!r}, frameon=False, bbox_to_anchor=(1.05, 0.9), loc='upper left')")
    else:
        c.add(f"ax.scatter(data[{x!r}], data[{y!r}], data[{z!r}], s=18, alpha=0.7, c=data[{z!r}], cmap='crest')")
    c.add(f"ax.view_init(22, {float(p.get('turn', -60)):g})", f"ax.set_zlabel({z!r})", "ax.xaxis.labelpad = ax.yaxis.labelpad = 12")
    c.title, c.x, c.y = f"{x}, {y} and {z}", x, y


# ========================================================================= parts


@chart("pie", "Pie or donut", "Parts", "Share of a total, for a few categories", [column("x", "Slices"), column("y", "Value", kinds="number", optional=True, help="Leave empty to count rows."), f("number", "top", "Most slices", default=6, min=2, max=12, help="Smaller ones become “Other”."), choice("shape", "Draw as", [("donut", "Donut"), ("pie", "Pie")], style="segment")])
def pie(p, df, c):
    x = need(df, p.get("x") or "", label="column for the slices")[0]
    y, how, label = value({**p, "agg": "sum"}, df)
    top, donut = whole(p.get("top", 6), "the number of slices", 2, 12), (p.get("shape") or "donut") == "donut"
    c.need_short()
    c.add(f"data = {grouped(repr(x), y, how, 'value')}.sort_values(ascending=False)", "data.index = data.index.astype(str)" + (".map({'True': 'Yes', 'False': 'No'})" if kind_of(df[x]) == "bool" else ""), "data = data[data > 0]", f"if len(data) > {top}:", f"    data = pd.concat([data.head({top - 1}), pd.Series({{'Other': data.iloc[{top - 1}:].sum()}})])",
          "slices = [colors[i % len(colors)] for i in range(len(data))]", f"wedges, names, shares = ax.pie(data, labels=data.index, colors=slices, startangle=90, counterclock=False, autopct=lambda v: f'{{v:.0f}}%' if v >= 4 else '', pctdistance={0.79 if donut else 0.65}, textprops={{'fontsize': 'medium'}}, wedgeprops={{'edgecolor': plt.rcParams['figure.facecolor'], 'linewidth': 2.5" + (", 'width': 0.42})" if donut else "})"),
          "for wedge, share in zip(wedges, shares):", "    red, green, blue = wedge.get_facecolor()[:3]", "    share.set(color='white' if red * 0.3 + green * 0.59 + blue * 0.11 < 0.6 else '#141C33', weight='bold')")
    if donut:
        c.add("ax.text(0, 0, short(data.sum()), ha='center', va='center', fontsize='xx-large', weight='bold')")
    c.add("ax.axis('equal')")
    c.title = f"{label} by {x}"


# ======================================================================== matrix


@chart("corr", "Correlation map", "Matrix", "Which numbers rise and fall together", [columns("columns", "Numbers", kinds="number", default="all"), choice("method", "Method", [("pearson", "Pearson"), ("spearman", "Spearman (ranks)"), ("kendall", "Kendall")], style="segment"), f("flag", "half", "Hide the repeated half", default=True), f("flag", "labels", "Write the values", default=True)])
def corr(p, df, c):
    cols = [k for k in need(df, p.get("columns"), "number", label="columns") if df[k].nunique() > 1][:30]
    if len(cols) < 2:
        raise UserError("Choose at least two number columns that have different values.")
    c.add(f"table = df[{cols!r}].astype('float64').corr(method={p.get('method') or 'pearson'!r})")
    half = p.get("half", True)
    if half:
        c.add("hidden = np.triu(np.ones_like(table, dtype=bool))", "hidden, table = hidden[1:, :-1], table.iloc[1:, :-1]")
    c.add("colours = sns.blend_palette([colors[2], '#F4F5F7', colors[0]], as_cmap=True)", f"sns.heatmap(table, ax=ax, cmap=colours, vmin=-1, vmax=1, {'mask=hidden, ' if half else ''}annot={bool(p.get('labels', True)) and len(cols) <= 16}, fmt='.2f', square=True, linewidths=1.5, cbar_kws={{'shrink': 0.7}})", "ax.grid(False)", "ax.tick_params(left=False, bottom=False)", "plt.setp(ax.get_xticklabels(), rotation=40, ha='right', rotation_mode='anchor')", "plt.setp(ax.get_yticklabels(), rotation=0)")
    c.title = "Correlation between numbers"


@chart("heatmap", "Heatmap", "Matrix", "Two categories and a value as colour", [column("y", "Down"), column("x", "Across"), column("z", "Value", kinds="number", optional=True, help="Leave empty to count rows."), AGG_FIELD, f("flag", "labels", "Write the values", default=True), choice("cmap", "Colours", CMAPS)])
def heatmap(p, df, c):
    a, b = need(df, p.get("y") or "", label="column to go down")[0], need(df, p.get("x") or "", label="column to go across")[0]
    if a == b:
        raise UserError("Choose two different columns.")
    v, how, label = value(p, df, "z")
    c.need_short()
    c.add("data = df.copy()")
    for k in (a, b):
        if kind_of(df[k]) == "date":
            c.add(f"data[{k!r}] = data[{k!r}].dt.strftime('%Y-%m')")
        elif df[k].nunique() > 30:
            c.add(f"data = data[data[{k!r}].isin(data[{k!r}].value_counts().index[:30])]")
    c.add(f"table = data.groupby([{a!r}, {b!r}], observed=True)" + (f"[{v!r}].{how}()" if v else ".size()") + ".unstack().astype('float64')", "notes = table.map(lambda v: '' if pd.isna(v) else short(v))",
          f"sns.heatmap(table, ax=ax, cmap={p.get('cmap') or 'crest'!r}, annot=notes if {bool(p.get('labels', True))} and table.size <= 260 else False, fmt='', linewidths=1.5, cbar_kws={{'label': {label!r}, 'format': short}})", "ax.tick_params(left=False, bottom=False)", "plt.setp(ax.get_yticklabels(), rotation=0)",
          "if table.shape[1] > 6:", "    plt.setp(ax.get_xticklabels(), rotation=40, ha='right', rotation_mode='anchor')")
    c.title, c.x, c.y = f"{label} by {a} and {b}", b, a


@chart("missing", "Missing values map", "Matrix", "Where the gaps are, row by row", [columns("columns", "Columns", default="all")])
def missing(p, df, c):
    cols = need(df, p.get("columns"), label="columns")[:60]
    c.add(f"gaps = df[{cols!r}].isna()", "rows = gaps.iloc[np.linspace(0, len(gaps) - 1, min(len(gaps), 600)).astype(int)]", "from matplotlib.colors import ListedColormap", "ax.pcolormesh(rows.T.to_numpy()[::-1], cmap=ListedColormap(['#DCE2EE', colors[2]]), vmin=0, vmax=1, rasterized=True)",
          "share = gaps.mean()[::-1] * 100", "ax.set_yticks(np.arange(len(share)) + 0.5, [f'{n}  {v:.0f}%' if v >= 1 or v == 0 else f'{n}  <1%' for n, v in share.items()])", "ax.hlines(range(1, len(share)), 0, len(rows), color='white', lw=2)", "ax.set_xticks([0, len(rows)], ['First row', 'Last row'])", "ax.grid(False)", "ax.tick_params(length=0)")
    c.title = "Missing values (in red)"


# ======================================================================== facets


@chart("facets", "Small multiples", "Parts", "The same chart repeated for each category", [choice("kind", "Draw", [("hist", "Histogram"), ("scatter", "Scatter"), ("line", "Line"), ("box", "Box")], style="segment"), column("facet", "One panel for each", kinds="text bool"), column("x", "Across", kinds="number date", show={"kind": ["hist", "scatter", "line"]}),
       column("y", "Up", kinds="number", show={"kind": ["scatter", "line", "box"]}), column("hue", "Colour by", kinds="text bool", optional=True), f("number", "top", "Most panels", default=9, min=2, max=16)])
def facets(p, df, c):
    kind, g = p.get("kind") or "hist", need(df, p.get("facet") or "", label="column for the panels")[0]
    x = need(df, p.get("x") or "", "number", "date", label="column to go across")[0] if kind != "box" else None
    y = need(df, p.get("y") or "", "number", label="column to go up")[0] if kind != "hist" else None
    hue = p.get("hue") or None
    sample(c, 40_000 if kind != "scatter" else 8_000, [k for k in (g, x, y, hue) if k])
    cat_order(c, g, whole(p.get("top", 9), "the number of panels", 2, 16))
    if hue and hue != g:
        need(df, hue)
        limited(c, hue, 6)
    if kind == "line" and kind_of(df[x]) == "date":
        c.add(f"data = data.groupby([pd.Grouper(key={x!r}, freq={period_for(df[x], None)!r}), {g!r}" + (f", {hue!r}" if hue and hue != g else "") + f"], observed=True)[{y!r}].sum().reset_index()")
    n = min(df[g].nunique(), whole(p.get("top", 9), "panels", 2, 16))
    wrap = 2 if n <= 4 else 3 if n <= 9 else 4
    colour = f"hue={hue!r}, palette=colors[:data[{hue!r}].nunique()], " if hue else "color=colors[0], "
    grid = f"col={g!r}, col_order=order, col_wrap={wrap}, height=2.9, aspect=1.25"
    c.own_figure = True
    c.add({"hist": f"g = sns.displot(data=data, x={x!r}, {colour}{grid}, bins=24, edgecolor='white', linewidth=0.4, facet_kws={{'sharey': False}})", "scatter": f"g = sns.relplot(data=data, x={x!r}, y={y!r}, {colour}{grid}, s=18, alpha=0.6, edgecolor='none')",
           "line": f"g = sns.relplot(data=data, x={x!r}, y={y!r}, {colour}{grid}, kind='line', errorbar=None, linewidth=2)", "box": f"g = sns.catplot(data=data, y={y!r}, {'x=' + repr(hue) + ', ' + colour + 'legend=False, ' if hue else colour}{grid}, kind='box', width=0.5)"}[kind])
    c.add("g.set_titles('{col_name}', weight='bold')", "for a in g.axes.flat:", "    a.tick_params(axis='x', rotation=35)", "g.tight_layout()", "fig, ax = g.figure, None")
    c.title = f"{ {'hist': f'Spread of {x}', 'scatter': f'{y} against {x}', 'line': f'{y} over {x}', 'box': f'Spread of {y}'}[kind]} for each {g}"


# ------------------------------------------------------------------ build and draw


def style_code(p: dict[str, Any]) -> str:
    style = p.get("style") or "clean"
    base = {"clean": "whitegrid", "minimal": "ticks", "grid": "whitegrid", "dark": "darkgrid"}[style]
    rc: dict[str, Any] = {"font.sans-serif": ["Nuqta Sans", "Arial", "DejaVu Sans"], "axes.titlelocation": "left", "axes.titleweight": "bold", "axes.titlesize": "x-large", "axes.titlepad": 16}
    if style != "grid":
        rc.update({"axes.spines.left": False, "axes.spines.right": False, "axes.spines.top": False, "axes.edgecolor": "#9AA3B8", "grid.color": "#E3E7EF", "text.color": "#141C33", "axes.labelcolor": "#4B5672", "xtick.color": "#4B5672", "ytick.color": "#4B5672"})
    if style == "minimal":
        rc.update({"axes.grid": False, "axes.spines.left": True})
    if style == "dark":
        rc.update({"figure.facecolor": "#171F3A", "axes.facecolor": "#171F3A", "savefig.facecolor": "#171F3A", "grid.color": "#2B3557", "axes.edgecolor": "#59658C", "text.color": "#EEF1FA", "axes.labelcolor": "#B9C2DC", "xtick.color": "#B9C2DC", "ytick.color": "#B9C2DC"})
    return f"sns.set_theme(style={base!r}, font_scale={float(p.get('font') or 1):g}, rc={rc!r})"


DARK = {"#22356F": "#8FA6EC", "#0F6E84": "#4FB6CC", "#1F3B73": "#7F9CE0", "#4B3B6B": "#A995D4", "#7A5C3E": "#C79E74", "#4A4A4A": "#B5B5B5"}


def build(kind: str, p: dict[str, Any], df: pd.DataFrame) -> str:
    """The full, runnable script for one chart. It expects `df`, `pd`, `np`, `plt` and `sns`."""
    ch = CHARTS.get(kind)
    if not ch:
        raise UserError("This chart type does not exist.")
    if df.empty:
        raise UserError("This table has no rows to draw.")
    c = Code(p, df)
    ch.build(p, df, c)
    size = SIZES[p.get("frame") or "wide"]
    if kind in ("corr", "pie") and (p.get("frame") or "wide") == "wide":
        size = (8.6, 6.6)
    if kind in ("missing", "bar", "lollipop") and (p.get("frame") or "wide") == "wide":
        n = len(p.get("columns") or []) if kind == "missing" else 0
        size = (10, max(5.4, min(16, 0.34 * n + 1)))
    if kind == "calendar":
        size = (13, 3.6)
    colours = PALETTES.get(p.get("palette") or "ajrak", PALETTES["ajrak"])
    if isinstance(colours, list) and p.get("style") == "dark":
        colours = [DARK.get(x, x) for x in colours]
    head = [style_code(p), f"colors = {colours!r}" if isinstance(colours, list) else f"colors = sns.color_palette({colours!r}, 8).as_hex()", f"size = {size}"]
    if not c.own_figure:
        head.append("fig, ax = plt.subplots(figsize=size)")
    # A dashboard card already carries the title.
    title, x, y = "" if p.get("bare") else p.get("title") or c.title, p.get("xlabel") or c.x, p.get("ylabel") or c.y
    tail = []
    if c.own_figure and kind != "scatter3d":
        tail.append(f"fig.suptitle({title!r}, x=0.01, y=1.0, ha='left', va='bottom', weight='bold', fontsize='x-large')")
        if kind == "joint":
            tail.append(f"ax.set(xlabel={x!r}, ylabel={y!r})")
    else:
        tail.append(f"ax.set(title={title!r}, xlabel={x!r}, ylabel={y!r})")
    return "\n".join([*head, "", *c, "", *tail])


_fonts_ready = False


def _fonts() -> None:
    global _fonts_ready
    if not _fonts_ready:
        from matplotlib import font_manager

        for path in FONTS.glob("*.ttf"):
            font_manager.fontManager.addfont(path)
        _fonts_ready = True


def house_style() -> None:
    """The look of the chart page, for plots written by hand. Call it inside `plt.rc_context()`."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    _fonts()
    exec(style_code({}), {"sns": sns})
    sns.set_palette(PALETTES["ajrak"])
    plt.rcParams["figure.figsize"] = (9, 5.2)


def draw(code: str, df: pd.DataFrame, lock: Any, fmt: str = "png", dpi: int = 144) -> bytes:
    """Run chart code and return the picture. matplotlib is not thread-safe, hence the lock."""
    import matplotlib

    matplotlib.use("Agg", force=False)
    import matplotlib.pyplot as plt
    import seaborn as sns

    _fonts()
    ns: dict[str, Any] = {"pd": pd, "np": np, "plt": plt, "sns": sns, "df": df.copy(deep=False)}
    with lock, plt.rc_context(), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        plt.close("all")
        try:
            exec(compile(code, "<chart>", "exec"), ns)
            fig, out = ns.get("fig") or plt.gcf(), io.BytesIO()
            fig.savefig(out, format=fmt, dpi=dpi, bbox_inches="tight", pad_inches=0.25)
            return out.getvalue()
        except UserError:
            raise
        except Exception as e:
            raise UserError(f"This chart could not be drawn with these choices. ({explain(e)})") from e
        finally:
            plt.close("all")


def title_of(kind: str, p: dict[str, Any], df: pd.DataFrame) -> str:
    if p.get("title"):
        return p["title"]
    c = Code(p, df)
    CHARTS[kind].build(p, df, c)
    return c.title or CHARTS[kind].title


# ------------------------------------------------------------------- suggestions


def suggest(df: pd.DataFrame, most: int = 8) -> list[dict[str, Any]]:
    """Charts worth looking at first, picked from the types and spread of the columns."""
    if df.empty:
        return []
    id_like = [c for c in df.columns if c.lower() in ("id", "index", "row_no") or c.lower().endswith(("_id", " id", "id_", "_no", " no", "phone", "zip", "code")) or (kind_of(df[c]) == "number" and df[c].is_unique and len(df) > 20 and (df[c].dropna() % 1 == 0).all())]
    nums = [c for c in cols_of(df, "number") if c not in id_like and df[c].nunique() > 5]
    cats = sorted((c for c in cols_of(df, "text", "bool") if c not in id_like and 2 <= df[c].nunique() <= 30), key=lambda c: abs(df[c].nunique() - 6))
    dates = [c for c in cols_of(df, "date") if df[c].nunique() > 3]
    money = sorted(nums, key=lambda c: not any(w in c.lower() for w in ("total", "sales", "revenue", "amount", "salary", "price", "profit", "income", "score")))
    out: list[tuple[str, dict[str, Any], str]] = []
    adds_up = lambda c: any(w in c.lower() for w in ("total", "sales", "revenue", "amount", "profit", "quantity", "qty", "units", "cost", "rain", "orders"))  # noqa: E731
    if money and cats:
        out.append(("bar", {"x": cats[0], "y": money[0], "agg": "sum" if adds_up(money[0]) else "mean"}, "Compare the groups"))
    if dates and money:
        out.append(("line", {"x": dates[0], "y": [money[0]], "agg": "sum" if adds_up(money[0]) else "mean"}, "See the trend"))
    elif dates:
        out.append(("line", {"x": dates[0], "y": []}, "See the trend"))
    if money:
        out.append(("hist", {"x": money[0], "bins": 30, "kde": True, "mean": True}, "See the spread"))
    if len(nums) >= 2:
        best = df[nums].astype("float64").corr().abs().where(lambda t: ~np.eye(len(t), dtype=bool)).stack()
        if len(best):
            a, b = best.idxmax()
            out.append(("scatter", {"x": a, "y": b, "trend": True}, "Strongest pair of numbers"))
    if money and len(cats) > 1:
        out.append(("box", {"y": money[0], "x": cats[1]}, "Spread within groups"))
    if cats:
        out.append(("pie", {"x": cats[-1] if df[cats[-1]].nunique() <= 8 else cats[0]}, "Share of rows"))
    if len(nums) >= 3:
        out.append(("corr", {"columns": nums[:14]}, "What moves together"))
    if len(cats) >= 2:
        out.append(("heatmap", {"y": cats[0], "x": cats[1], **({"z": money[0], "agg": "sum" if adds_up(money[0]) else "mean"} if money else {})}, "Two groups at once"))
    if df.isna().any().any():
        out.append(("missing", {"columns": list(df.columns)[:40]}, "Where the gaps are"))
    if not out and len(df.columns):
        out.append(("bar", {"x": df.columns[0]}, "Most common values"))
    return [{"type": k, "params": p, "reason": why, "title": title_of(k, p, df)} for k, p, why in out[:most]]


def catalog() -> dict[str, Any]:
    return {"charts": [c.spec() for c in CHARTS.values()], "look": LOOK, "palettes": {k: v if isinstance(v, list) else None for k, v in PALETTES.items()}}


__all__ = ["CHARTS", "build", "catalog", "draw", "suggest", "title_of"]
