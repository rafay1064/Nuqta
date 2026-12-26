"""Questions the app can answer: summaries, tests, drivers, forecasts. Each shows its code."""

from __future__ import annotations

from typing import Any, Callable

import numpy as np
import pandas as pd

from .core import UserError, human, kind_of, need, plural, run_code, table, whole
from .ops.base import choice, column, columns, f

SIGNIFICANT = 0.05


class Study:
    def __init__(self, id: str, title: str, group: str, icon: str, blurb: str, fields: list[dict], run: Callable, keywords: str):
        self.id, self.title, self.group, self.icon, self.blurb, self.fields, self.run, self.keywords = id, title, group, icon, blurb, fields, run, keywords

    def spec(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("id", "title", "group", "icon", "blurb", "fields", "keywords")}


STUDIES: dict[str, Study] = {}


def study(id: str, title: str, group: str, icon: str, blurb: str, fields: list[dict], keywords: str = ""):
    def wrap(fn: Callable) -> Callable:
        STUDIES[id] = Study(id, title, group, icon, blurb, fields, fn, keywords)
        return fn

    return wrap


def result(code: str, says: list[str], tables: list[tuple[str, pd.DataFrame]], charts: list[tuple[str, dict]] | None = None, note: str = "") -> dict[str, Any]:
    out = []
    for name, df in tables:
        flat = df.reset_index() if not isinstance(df.index, pd.RangeIndex) else df
        flat.columns = [str(c) for c in flat.columns]
        out.append({"title": name, **table(flat, 200)})
    return {"code": code, "says": says, "tables": out, "charts": [{"type": t, "params": p} for t, p in charts or []], "note": note}


def p_text(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def pct(v: float) -> str:
    return f"{v * 100:.1f}%" if abs(v) < 0.1 else f"{v * 100:.0f}%"


# ===================================================================== describe


@study("describe", "Describe the numbers", "Describe", "TableProperties", "Average, median, spread and range of each column", [columns(kinds="number", default="all")], "summary statistics mean std describe")
def describe(p, df):
    cols = need(df, p.get("columns"), "number", label="columns")
    code = (f"numbers = df[{cols!r}].astype('float64')\nsummary = numbers.describe().T\nsummary.insert(2, 'median', numbers.median())\nsummary['skew'] = numbers.skew()\nsummary['missing'] = numbers.isna().sum()\n"
            "summary = summary.drop(columns=['50%']).rename(columns={'count': 'rows', 'mean': 'average', 'std': 'spread (std)', 'min': 'smallest', 'max': 'largest'}).rename_axis('column')")
    s = run_code(code, df)["summary"]
    says = []
    for c in cols[:4]:
        r = s.loc[c]
        gap = abs(r["average"] - r["median"]) / r["spread (std)"] if r["spread (std)"] else 0
        tail = " The average is pulled away from the middle by extreme values, so the median describes a typical row better." if gap > 0.25 else ""
        says.append(f"{c}: a typical value is {human(r['median'])} and the average is {human(r['average'])}, running from {human(r['smallest'])} to {human(r['largest'])}.{tail}")
    return result(code, says, [("Summary", s)], [("hist", {"x": cols[0], "mean": True, "bins": 30})])


@study("counts", "Count the values", "Describe", "ChartBarDecreasing", "How often each value appears", [column(), f("number", "top", "Show at most", default=20, min=1, max=200), f("flag", "missing", "Include missing", default=True)], "value_counts frequency table")
def counts(p, df):
    c, top = need(df, p.get("column") or "")[0], whole(p.get("top", 20), "the limit", 1, 200)
    code = f"counts = df[{c!r}].value_counts(dropna={not p.get('missing', True)}).rename_axis({c!r}).reset_index(name='rows')\ncounts['percent'] = counts['rows'] / counts['rows'].sum() * 100\ncounts['running percent'] = counts['percent'].cumsum()\ncounts = counts.head({top})"
    t = run_code(code, df)["counts"]
    first = t.iloc[0]
    label = "Missing" if pd.isna(first[c]) else f"“{human(first[c])}”"
    says = [f"{label} is the most common value, with {plural(int(first['rows']), 'row')} ({first['percent']:.1f}%).", f"There are {df[c].nunique():,} different values."]
    return result(code, says, [("Counts", t)], [("bar", {"x": c, "top": min(top, 20)})])


@study("crosstab", "Cross two categories", "Describe", "Grid2x2", "How two groups overlap, and whether they are linked", [column("a", "Rows"), column("b", "Columns"), choice("show", "Show", [("count", "Counts"), ("index", "Percent of row"), ("columns", "Percent of column")], style="segment")], "crosstab chi square contingency association")
def crosstab(p, df):
    a, b, show = need(df, p.get("a") or "", label="column for the rows")[0], need(df, p.get("b") or "", label="column for the columns")[0], p.get("show") or "count"
    if a == b:
        raise UserError("Choose two different columns.")
    for c in (a, b):
        if not 2 <= df[c].nunique() <= 50:
            raise UserError(f"“{c}” has {df[c].nunique():,} different values. This works with 2 to 50.")
    code = (f"from scipy import stats\ntable = pd.crosstab(df[{a!r}], df[{b!r}])\nchi2, p, freedom, expected = stats.chi2_contingency(table)\nstrength = np.sqrt(chi2 / (table.to_numpy().sum() * (min(table.shape) - 1)))"
            + ("\nshown = table" if show == "count" else f"\nshown = (pd.crosstab(df[{a!r}], df[{b!r}], normalize={show!r}) * 100).round(1)"))
    ns = run_code(code, df)
    v, word = ns["strength"], "weak" if ns["strength"] < 0.2 else "moderate" if ns["strength"] < 0.4 else "strong"
    linked = ns["p"] < SIGNIFICANT
    says = [f"{a} and {b} are linked ({p_text(ns['p'])}), and the link is {word} (Cramér's V = {v:.2f})." if linked else f"There is no clear link between {a} and {b} ({p_text(ns['p'])}). The differences could be chance."]
    small = (ns["expected"] < 5).mean() > 0.2
    return result(code, says, [("Table", ns["shown"])], [("heatmap", {"y": a, "x": b})], "Many cells have very few rows, so read the p-value with care." if small else "")


# ===================================================================== compare


@study("compare", "Compare groups", "Compare", "Scale", "Is one group really higher than another", [column("value", "Compare the", kinds="number"), column("group", "Between"), choice("method", "Test", [("auto", "Pick for me"), ("mean", "Averages (t-test, ANOVA)"), ("rank", "Ranks (Mann-Whitney, Kruskal)")], style="segment")], "t-test anova mann whitney kruskal hypothesis ab test")
def compare(p, df):
    y, g, method = need(df, p.get("value") or "", "number", label="number to compare")[0], need(df, p.get("group") or "", label="column that makes the groups")[0], p.get("method") or "auto"
    if y == g:
        raise UserError("Choose two different columns.")
    d = df[[y, g]].dropna()
    sizes = d.groupby(g, observed=True).size()
    big = sizes[sizes >= 3]
    if not 2 <= len(big) <= 60:
        raise UserError(f"“{g}” needs between 2 and 60 groups with at least 3 rows each. It has {len(big)}.")
    skewed = abs(d[y].skew()) > 2 or big.min() < 12
    ranks = method == "rank" or (method == "auto" and skewed)
    two = len(big) == 2
    test = {(True, True): "stats.mannwhitneyu(*parts)", (True, False): "stats.ttest_ind(*parts, equal_var=False)", (False, True): "stats.kruskal(*parts)", (False, False): "stats.f_oneway(*parts)"}[(two, ranks)]
    name = {(True, True): "Mann-Whitney test", (True, False): "Welch t-test", (False, True): "Kruskal-Wallis test", (False, False): "one-way ANOVA"}[(two, ranks)]
    code = (f"from scipy import stats\ndata = df[[{y!r}, {g!r}]].dropna()\nsizes = data[{g!r}].value_counts()\ndata = data[data[{g!r}].isin(sizes[sizes >= 3].index)]\nparts = [part[{y!r}].astype(float) for _, part in data.groupby({g!r}, observed=True)]\n"
            f"test = {test}\nsummary = data.groupby({g!r}, observed=True)[{y!r}].agg(rows='size', average='mean', median='median', spread='std').sort_values({'median' if ranks else 'average'!r}, ascending=False)")
    ns = run_code(code, df)
    pv, s, col = float(ns["test"].pvalue), ns["summary"], "median" if ranks else "average"
    hi, lo = s.index[0], s.index[-1]
    if pv != pv:
        raise UserError("The groups have no spread, so they cannot be compared.")
    if pv < SIGNIFICANT:
        gap = s[col].iloc[0] - s[col].iloc[-1]
        rel = f", {pct(gap / abs(s[col].iloc[-1]))} higher" if s[col].iloc[-1] > 0 else ""
        says = [f"The groups are different ({p_text(pv)}).", f"{hi} has the highest {col} {y} at {human(s[col].iloc[0])}; {lo} has the lowest at {human(s[col].iloc[-1])}{rel}."]
    else:
        says = [f"There is no clear difference between the groups ({p_text(pv)}). What you see could be chance.", f"The {col} runs from {human(s[col].iloc[-1])} ({lo}) to {human(s[col].iloc[0])} ({hi})."]
    why = " Ranks were used because the values are skewed or a group is small." if ranks and method == "auto" else ""
    return result(code, says, [("Groups", s)], [("box", {"y": y, "x": g})], f"Method: {name}.{why}")


@study("normality", "Check the shape", "Compare", "ChartSpline", "Is a column bell-shaped (normal)", [column(kinds="number")], "normal shapiro distribution qq skew kurtosis")
def normality(p, df):
    c = need(df, p.get("column") or "", "number")[0]
    if df[c].notna().sum() < 8 or df[c].nunique() < 3:
        raise UserError("This needs at least 8 rows and 3 different values.")
    code = f"from scipy import stats\nvalues = df[{c!r}].dropna().astype(float)\ntest = stats.shapiro(values.sample(min(len(values), 5000), random_state=0))\nsummary = pd.DataFrame({{'measure': ['Rows', 'Skew', 'Kurtosis', 'Shapiro W', 'p-value'], 'value': [len(values), values.skew(), values.kurt(), test.statistic, test.pvalue]}})"
    ns = run_code(code, df)
    skew, pv, w = ns["values"].skew(), ns["test"].pvalue, ns["test"].statistic
    shape = "leans to the left, with a long tail of high values" if skew > 0.5 else "leans to the right, with a long tail of low values" if skew < -0.5 else "is fairly even on both sides"
    says = [f"{c} {shape} (skew {skew:.2f}).", "It is close to a bell curve, so tests on averages work well." if pv > SIGNIFICANT or w > 0.985 else "It is not a bell curve. Prefer the median, and tests on ranks. A log transform may help." if skew > 0.5 else "It is not a bell curve. Prefer the median, and tests on ranks."]
    return result(code, says, [("Shape", ns["summary"])], [("hist", {"x": c, "mean": True})], "With many rows the p-value flags even tiny departures, so the skew and the chart matter more." if len(ns["values"]) > 1000 else "")


# ====================================================================== relate


@study("correlation", "Find what moves together", "Relate", "Link", "Rank every pair of numbers by correlation", [columns(kinds="number", default="all"), choice("method", "Method", [("pearson", "Pearson"), ("spearman", "Spearman (ranks)")], style="segment")], "correlation pearson spearman matrix")
def correlation(p, df):
    cols = [c for c in need(df, p.get("columns"), "number", label="columns") if df[c].nunique() > 1]
    if len(cols) < 2:
        raise UserError("Choose at least two number columns that have different values.")
    code = (f"table = df[{cols!r}].astype('float64').corr(method={p.get('method') or 'pearson'!r})\nabove = np.triu(np.ones(table.shape, dtype=bool), k=1)\npairs = table.where(above).rename_axis(index='first', columns='second').stack().rename('correlation').reset_index()\n"
            "pairs = pairs.reindex(pairs['correlation'].abs().sort_values(ascending=False).index).reset_index(drop=True)")
    pairs = run_code(code, df)["pairs"]
    says = []
    for r in pairs.head(3).itertuples():
        if abs(r.correlation) < 0.2:
            break
        size = "strongly" if abs(r.correlation) >= 0.7 else "moderately" if abs(r.correlation) >= 0.4 else "weakly"
        says.append(f"When {r.first} goes up, {r.second} {size} tends to go {'up' if r.correlation > 0 else 'down'} (r = {r.correlation:.2f}).")
    return result(code, says or ["No pair of numbers moves together in a clear way."], [("Pairs", pairs)], [("corr", {"columns": cols[:16]})], "Moving together does not prove that one causes the other.")


@study("regression", "Measure the effect", "Relate", "ChartNoAxesCombined", "How much does Y change when X changes", [column("y", "Explain", kinds="number"), columns("x", "Using", kinds="number", default="none")], "linear regression ols coefficients r squared")
def regression(p, df):
    y, xs = need(df, p.get("y") or "", "number", label="number to explain")[0], [c for c in need(df, p.get("x"), "number", label="columns") if c != p.get("y")]
    if not xs:
        raise UserError("Choose at least one other column to explain it with.")
    rows = df[[y, *xs]].dropna()
    if len(rows) < len(xs) + 5:
        raise UserError("There are not enough complete rows for this.")
    code = (f"from scipy import stats\ndata = df[{[y, *xs]!r}].dropna().astype('float64')\nX = np.column_stack([np.ones(len(data)), data[{xs!r}]])\ny = data[{y!r}].to_numpy()\ncoef, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)\nerror = y - X @ coef\n"
            "free = len(y) - X.shape[1]\nr2 = 1 - (error @ error) / ((y - y.mean()) @ (y - y.mean()))\nstd = np.sqrt(np.diag(np.linalg.pinv(X.T @ X)) * (error @ error) / free)\np = 2 * stats.t.sf(np.abs(coef / std), free)\nreach = stats.t.ppf(0.975, free) * std\n"
            f"effects = pd.DataFrame({{'column': ['(start value)', *{xs!r}], 'effect': coef, 'low (95%)': coef - reach, 'high (95%)': coef + reach, 'p-value': p}})")
    ns = run_code(code, df)
    if ns["rank"] < len(xs) + 1:
        raise UserError("Two of these columns carry the same information, so their effects cannot be told apart. Remove one.")
    e = ns["effects"].iloc[1:]
    says = [f"Together these columns explain {pct(ns['r2'])} of the differences in {y}."]
    for r in e[e["p-value"] < SIGNIFICANT].itertuples(index=False):
        says.append(f"Each extra 1 of {r[0]} goes with {human(abs(r[1]))} {'more' if r[1] > 0 else 'less'} {y}" + (", with the others held equal." if len(xs) > 1 else "."))
    none = e[e["p-value"] >= SIGNIFICANT]["column"].tolist()
    if none:
        says.append(f"No clear effect was found for {', '.join(none)}.")
    return result(code, says[:7], [("Effects", ns["effects"])], [("scatter", {"x": xs[0], "y": y, "trend": True})], f"Straight-line model on {len(ns['data']):,} complete rows.")


@study("drivers", "Find the key drivers", "Relate", "Target", "Which columns best predict an outcome", [column("target", "Outcome"), columns("features", "Use these columns", default="all", optional=True, help="Leave empty to use every column.")], "feature importance machine learning random forest predict classification")
def drivers(p, df):
    t = need(df, p.get("target") or "", "number", "text", "bool", label="outcome")[0]
    feats = [c for c in (p.get("features") or list(df.columns)) if c != t]
    need(df, feats, label="columns")
    d = df[df[t].notna()]
    usable = [c for c in feats if kind_of(df[c]) in ("number", "bool") or (kind_of(df[c]) == "text" and 2 <= df[c].nunique() <= 60)]
    usable = [c for c in usable if df[c].nunique() > 1 and not (kind_of(df[c]) == "number" and df[c].is_unique and (df[c].dropna() % 1 == 0).all())]
    if not usable:
        raise UserError("None of the other columns can be used. They are dates, all different, or all the same.")
    if len(d) < 30:
        raise UserError("This needs at least 30 rows with an outcome.")
    label = kind_of(df[t]) != "number" or df[t].nunique() == 2
    if label and (d[t].nunique() > 20 or d[t].nunique() < 2):
        raise UserError(f"“{t}” has {d[t].nunique():,} different values. An outcome needs 2 to 20 categories, or numbers.")
    if label and d[t].value_counts().min() < 2:
        raise UserError(f"Some values of “{t}” appear only once. Merge the rare ones first.")
    model, score = ("RandomForestClassifier", "balanced_accuracy") if label else ("RandomForestRegressor", "r2")
    code = (f"from sklearn.ensemble import {model}\nfrom sklearn.inspection import permutation_importance\nfrom sklearn.model_selection import train_test_split\n\ndata = df[df[{t!r}].notna()]\ndata = data.sample(min(len(data), 20_000), random_state=0)\nX = data[{usable!r}].copy()\n"
            f"for col in X.columns:\n    if pd.api.types.is_bool_dtype(X[col]) or pd.api.types.is_numeric_dtype(X[col]):\n        X[col] = X[col].astype('float64').fillna(X[col].astype('float64').median())\n    else:\n        X[col] = X[col].astype('category').cat.codes\ny = data[{t!r}]{'.astype(str)' if label else ''}\n"
            f"X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=0{', stratify=y' if label else ''})\nmodel = {model}(n_estimators=200, min_samples_leaf=3, n_jobs=-1, random_state=0).fit(X_train, y_train)\n"
            f"weights = permutation_importance(model, X_test, y_test, scoring={score!r}, n_repeats=8, random_state=0)\nquality = weights.importances_mean.sum()\ndrivers = pd.DataFrame({{'column': X.columns, 'importance': weights.importances_mean}}).sort_values('importance', ascending=False).reset_index(drop=True)\n"
            f"from sklearn.metrics import {'balanced_accuracy_score' if label else 'r2_score'}\nresult = {'balanced_accuracy_score' if label else 'r2_score'}(y_test, model.predict(X_test))")
    ns = run_code(code, df)
    rank, r = ns["drivers"], float(ns["result"])
    base = 1 / d[t].nunique() if label else 0
    good = r > base + 0.1
    says = [f"On rows it had not seen, the model was right {pct(r)} of the time per category, against {pct(base)} for guessing." if label else f"On rows it had not seen, the model explained {pct(max(0, r))} of the differences in {t}."]
    if good:
        top = rank[rank["importance"] > 0.005]["column"].tolist()[:3]
        says.append(f"What matters most: {', then '.join(top)}." if top else "No single column stands out.")
    else:
        says.append(f"That is weak, so these columns do not tell you much about {t}. Do not read into the ranking below.")
    lead = rank.iloc[0]["column"]
    chart = ("box", {"y": t, "x": lead}) if not label and kind_of(df[lead]) != "number" else ("scatter", {"x": lead, "y": t}) if not label else ("box", {"y": lead, "x": t}) if kind_of(df[lead]) == "number" else ("bar", {"x": lead, "hue": t, "mode": "share"})
    return result(code, says, [("Drivers", rank)], [chart], "Random forest, scored on a quarter of the rows kept aside. Importance is how much the score drops when a column is scrambled.")


# ======================================================================== time


@study("trend", "Trend and growth", "Over time", "ChartLine", "Growth, best and worst periods", [column("date", "Date", kinds="date"), column("value", "Value", kinds="number", optional=True, help="Leave empty to count rows."), choice("how", "Take the", [("sum", "Total"), ("mean", "Average")], style="segment"), choice("period", "Per", [("D", "Day"), ("W", "Week"), ("MS", "Month"), ("QS", "Quarter"), ("YS", "Year")], default="MS", style="segment")], "growth time series month over month")
def trend(p, df):
    d, v, how, per = need(df, p.get("date") or "", "date", label="date column")[0], p.get("value") or None, p.get("how") or "sum", p.get("period") or "MS"
    if v:
        need(df, v, "number")
    code = f"series = df.dropna(subset=[{d!r}]).set_index({d!r}).sort_index()" + (f"[{v!r}].resample({per!r}).{how}()" if v else f".resample({per!r}).size()") + f"\ntable = series.rename('value').rename_axis('period').to_frame()\ntable['change %'] = (table['value'].pct_change(fill_method=None) * 100).replace([np.inf, -np.inf], np.nan)"
    t = run_code(code, df)["table"]
    s = t["value"].dropna()
    if len(s) < 3:
        raise UserError("This needs at least 3 periods. Try a shorter period.")
    word = {"D": "day", "W": "week", "MS": "month", "QS": "quarter", "YS": "year"}[per]
    fmt = {"MS": "%b %Y", "QS": "%b %Y", "YS": "%Y"}.get(per, "%d %b %Y")
    name = f"{'total' if how == 'sum' else 'average'} {v}" if v else "the number of rows"
    k = max(1, len(s) // 3)
    early, late = s.iloc[:k].mean(), s.iloc[-k:].mean()
    says = [f"Best {word}: {s.idxmax().strftime(fmt)} with {human(s.max())}. Worst: {s.idxmin().strftime(fmt)} with {human(s.min())}."]
    if early:
        ch = (late - early) / abs(early)
        says.insert(0, f"Comparing the last {plural(k, word)} with the first {k}, {name} {'rose' if ch > 0 else 'fell'} by {pct(abs(ch))}." if abs(ch) >= 0.02 else f"{name[:1].upper() + name[1:]} stayed about level over the whole time.")
    return result(code, says, [(f"By {word}", t)], [("line", {"x": d, "y": [v] if v else [], "agg": how, "period": per, "markers": len(s) < 40})], "The first and last periods may be incomplete.")


@study("forecast", "Forecast", "Over time", "ChartSpline", "Where the trend is heading next", [column("date", "Date", kinds="date"), column("value", "Value", kinds="number", optional=True, help="Leave empty to count rows."), choice("how", "Take the", [("sum", "Total"), ("mean", "Average")], style="segment"), choice("period", "Per", [("D", "Day"), ("W", "Week"), ("MS", "Month"), ("QS", "Quarter")], default="MS", style="segment"), f("number", "ahead", "Periods ahead", default=6, min=1, max=60), f("flag", "skip_last", "Leave out the last period (it may be incomplete)", default=True)], "predict future projection time series")
def forecast(p, df):
    d, v, how, per, n = need(df, p.get("date") or "", "date", label="date column")[0], p.get("value") or None, p.get("how") or "sum", p.get("period") or "MS", whole(p.get("ahead", 6), "periods ahead", 1, 60)
    if v:
        need(df, v, "number")
    season = {"D": 7, "MS": 12, "QS": 4, "W": 52}[per]
    part = {"D": "day_of_week", "MS": "month", "QS": "quarter", "W": None}[per]
    code = (f"series = df.dropna(subset=[{d!r}]).set_index({d!r}).sort_index()" + (f"[{v!r}].resample({per!r}).{how}()" if v else f".resample({per!r}).size()") + ".astype('float64').interpolate().dropna()" + ("\nseries = series.iloc[:-1]" if p.get("skip_last", True) else "")
            + f"\nfuture = pd.date_range(series.index[-1], periods={n + 1}, freq={per!r})[1:]\nwhen = series.index.append(future)\nsteps = np.arange(len(when), dtype=float)\nX = pd.DataFrame({{'start': 1.0, 'trend': steps}}, index=when)\n"
            + (f"if len(series) >= {2 * season}:  # enough history to learn the season\n    X = X.join(pd.get_dummies(pd.Series(when.{part}, index=when), prefix='season', drop_first=True, dtype=float))\n" if part else "")
            + "past = X.iloc[:len(series)]\ncoef = np.linalg.lstsq(past.to_numpy(), series.to_numpy(), rcond=None)[0]\nfit = pd.Series(X.to_numpy() @ coef, index=when)\nmiss = (series - fit.iloc[:len(series)]).std(ddof=min(X.shape[1], len(series) - 1))\n"
            "table = pd.DataFrame({'forecast': fit[future], 'low': fit[future] - 1.96 * miss, 'high': fit[future] + 1.96 * miss}).rename_axis('period')")
    ns = run_code("".join(code), df) if len(df) else {}
    s, t = ns["series"], ns["table"]
    if len(s) < 6:
        raise UserError("A forecast needs at least 6 full periods of history. Try a shorter period.")
    naive = s.diff().abs().mean()
    err = float((s - ns["fit"].iloc[: len(s)]).abs().mean())
    word = {"D": "day", "W": "week", "MS": "month", "QS": "quarter"}[per]
    seasonal = bool(part) and len(s) >= 2 * season
    says = [f"The next {word} is likely to be about {human(t['forecast'].iloc[0])}, between {human(t['low'].iloc[0])} and {human(t['high'].iloc[0])}.", f"The trend is {'rising' if ns['coef'][1] > 0 else 'falling'} by about {human(abs(ns['coef'][1]))} each {word}."]
    if naive and err > naive:
        says.append("The past jumps around more than this model can follow, so treat the numbers as rough.")
    plot = ("fig, ax = plt.subplots(figsize=(10, 5.2))\nax.plot(series.index, series, color=colors[0], lw=2.2, label='Past')\nax.plot([series.index[-1], *table.index], [series.iloc[-1], *table['forecast']], color=colors[2], lw=2.2, ls='--', label='Forecast')\n"
            "ax.fill_between(table.index, table['low'], table['high'], color=colors[2], alpha=0.15, lw=0, label='Likely range')\nax.legend(frameon=False)\nax.margins(x=0.01)\n" + f"ax.set(title={'Forecast of ' + (v or 'rows')!r}, ylabel={v or 'Rows'!r})")
    out = result(code, says, [("Forecast", t)], [], f"Straight trend{' plus a repeating season' if seasonal else ''}, fitted on {len(s)} {word}s. It assumes the future behaves like the past.")
    out["figure"] = plot
    return out


# ====================================================================== groups


@study("segments", "Find segments", "Groups", "Orbit", "Split rows into natural groups and describe each", [columns(kinds="number", default="none"), f("number", "k", "How many groups", default=0, min=0, max=12, help="0 picks the best number for you.")], "kmeans cluster customer segmentation")
def segments(p, df):
    cols, k = need(df, p.get("columns"), "number", label="columns"), whole(p.get("k") or 0, "the number of groups", 0, 12)
    d = df[cols].dropna()
    if len(d.drop_duplicates()) < max(10, k):
        raise UserError("There are not enough different complete rows to find groups.")
    if k == 1:
        raise UserError("Choose 2 or more groups, or 0 to have it picked for you.")
    code = (f"from sklearn.cluster import KMeans\nfrom sklearn.metrics import silhouette_score\nfrom sklearn.preprocessing import StandardScaler\n\ndata = df[{cols!r}].dropna().astype('float64')\nscaled = StandardScaler().fit_transform(data)\nscores = {{}}\nfor k in {[k] if k else list(range(2, 8))!r}:\n    labels = KMeans(k, n_init=10, random_state=0).fit_predict(scaled)\n"
            "    scores[k] = (silhouette_score(scaled, labels, sample_size=min(len(data), 3000), random_state=0), labels)\nbest = max(scores, key=lambda k: scores[k][0])\nquality, labels = scores[best]\ndata['group'] = labels + 1\nsummary = data.groupby('group').mean()\nsummary.insert(0, 'rows', data.groupby('group').size())")
    ns = run_code(code, df)
    s, q = ns["summary"], ns["quality"]
    spread, mean = d.std(), d.mean()
    says = [f"The rows fall into {ns['best']} groups. They are {'clearly separate' if q > 0.5 else 'fairly separate' if q > 0.25 else 'blurred together, so do not lean on them'} (silhouette {q:.2f})."]
    for g, r in s.iterrows():
        z = ((r[cols] - mean) / spread).sort_values(key=np.abs, ascending=False)
        traits = [f"{'high' if x > 0 else 'low'} {c}" for c, x in z.head(2).items() if abs(x) > 0.4]
        says.append(f"Group {g} ({plural(int(r['rows']), 'row')}): {' and '.join(traits) if traits else 'close to average'}.")
    out = result(code, says[:8], [("Average of each group", s)], [], "To keep these groups as a column, use “Find natural groups” in Transform.")
    if len(cols) > 1:
        out["figure"] = ("from sklearn.decomposition import PCA\nflat = PCA(2, random_state=0).fit(scaled)\nspots = flat.transform(scaled)\nfig, ax = plt.subplots(figsize=(10, 5.6))\nfor i in range(best):\n    mine = labels == i\n    ax.scatter(*spots[mine].T, s=20, alpha=0.6, color=colors[i], edgecolor='none', label=f'Group {i + 1}')\n"
                         "ax.legend(frameon=False, bbox_to_anchor=(1.01, 1), loc='upper left')\nkept = flat.explained_variance_ratio_ * 100\nax.set(title='The groups on a flat map', xlabel=f'Direction 1 ({kept[0]:.0f}% of the differences)', ylabel=f'Direction 2 ({kept[1]:.0f}%)')")
    out["action"] = {"op": "clusters", "params": {"columns": cols, "k": int(ns["best"])}, "label": "Add groups to my data"}
    return out


@study("abc", "ABC analysis", "Groups", "ChartNoAxesColumnDecreasing", "Which items bring in most of the money", [column("item", "Items"), column("value", "Value", kinds="number")], "pareto 80 20 inventory customers products revenue")
def abc(p, df):
    item, v = need(df, p.get("item") or "", label="column of items")[0], need(df, p.get("value") or "", "number", label="value")[0]
    code = f"totals = df.groupby({item!r}, observed=True)[{v!r}].sum().sort_values(ascending=False)\ntable = totals.rename('total').to_frame()\ntable['share %'] = table['total'] / table['total'].sum() * 100\ntable['running %'] = table['share %'].cumsum()\ntable['class'] = np.select([table['running %'].shift(fill_value=0) < 80, table['running %'].shift(fill_value=0) < 95], ['A', 'B'], 'C')\nsummary = table.groupby('class').agg(items=('total', 'size'), total=('total', 'sum'), share=('share %', 'sum'))"
    ns = run_code(code, df)
    if ns["totals"].sum() <= 0 or (ns["totals"] < 0).any():
        raise UserError("This needs values that are zero or more, with a total above zero.")
    s, n = ns["summary"], len(ns["table"])
    a = s.loc["A"]
    says = [f"{plural(int(a['items']), 'item')} out of {n:,} ({pct(a['items'] / n)}) bring in {a['share']:.0f}% of {v}. These are class A.", f"Look after class A first. Class C is {plural(int(s.loc['C', 'items']), 'item')} {'that adds' if s.loc['C', 'items'] == 1 else 'that together add'} {s.loc['C', 'share']:.0f}%." if "C" in s.index else f"The value is spread evenly, so there is no small group to focus on."]
    return result(code, says, [("Classes", s), ("Items", ns["table"])], [("pareto", {"x": item, "y": v})])


def run(id: str, p: dict[str, Any], df: pd.DataFrame) -> dict[str, Any]:
    s = STUDIES.get(id)
    if not s:
        raise UserError("This analysis does not exist.")
    if df.empty:
        raise UserError("This table has no rows.")
    try:
        return s.run(p, df)
    except UserError:
        raise
    except Exception as e:
        raise UserError(f"This could not be worked out with these choices. ({str(e).splitlines()[0] if str(e) else type(e).__name__})") from e


def catalog() -> list[dict[str, Any]]:
    return [s.spec() for s in STUDIES.values()]
