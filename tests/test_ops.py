"""Every button runs, does what it says, and exports code that gives the same table."""

import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from nuqta import exporters, ops
from nuqta.core import UserError

CASES = [
    ("fill_missing", {"columns": ["price"], "method": m}) for m in ("mean", "median", "mode", "zero", "ffill", "bfill", "interpolate", "min", "max", "random")
] + [
    ("fill_missing", {"columns": ["price"], "method": "value", "value": "300"}),
    ("fill_missing", {"columns": ["price", "city"], "method": "mode"}),
    ("fill_missing", {"columns": ["city"], "method": "unknown"}),
    ("fill_missing", {"columns": ["when"], "method": "median"}),
    ("fill_missing", {"columns": ["when"], "method": "value", "value": "2024-05-01"}),
    ("fill_missing", {"columns": ["price"], "method": "group_mean", "group_by": "team name"}),
    ("fill_missing", {"columns": ["price", "it's odd"], "method": "group_median", "group_by": "team name"}),
    ("fill_missing", {"columns": ["city"], "method": "group_mode", "group_by": "team name"}),
    ("drop_missing_rows", {"columns": ["price", "city"], "how": "any"}),
    ("drop_missing_cols", {"share": 4}),
    ("flag_missing", {"columns": ["price", "it's odd"]}),
    ("blanks_to_missing", {"columns": ["tags", "city"]}), ("infinite_to_missing", {"columns": ["price", "qty"]}),
    ("drop_duplicates", {}), ("drop_duplicates", {"columns": ["city"], "keep": "last"}), ("drop_duplicates", {"columns": ["city"], "keep": "none"}),
    ("mark_duplicates", {}),
    ("trim_spaces", {"columns": ["city"]}),
    ("change_case", {"columns": ["city", "tags"], "case": "upper"}),
    ("find_replace", {"columns": ["city"], "find": "kar", "replace": "KAR", "match": "part"}),
    ("find_replace", {"columns": ["qty"], "find": "3", "replace": "33", "match": "whole"}),
    ("find_replace", {"columns": ["city"], "find": "a+", "replace": "_", "match": "regex", "case": True}),
    ("find_replace", {"columns": ["tags"], "find": "N/A", "match": "whole", "to_missing": True}),
    ("remove_chars", {"columns": ["notes"], "what": "digits"}), ("remove_chars", {"columns": ["notes"], "what": "custom", "chars": "-()]"}),
    *[("extract_text", {"column": "notes", "what": w}) for w in ("number", "email", "phone", "first_word", "last_word", "brackets", "url", "year")],
    ("extract_text", {"column": "notes", "what": "custom", "pattern": r"\d+"}),
    ("split_column", {"column": "tags", "sep": ",", "parts": 3, "drop": True}),
    ("join_columns", {"columns": ["city", "price", "when"], "sep": " | ", "drop": True}),
    ("map_values", {"column": "city", "pairs": [{"from": " karachi", "to": "Karachi"}]}),
    ("map_values", {"column": "city", "pairs": [{"from": "Karachi", "to": "KHI"}], "others": True, "other": "Rest"}),
    ("map_values", {"column": "member", "pairs": [{"from": "true", "to": "Member"}, {"from": "false", "to": "Guest"}]}),
    ("map_values", {"column": "qty", "pairs": [{"from": "1", "to": "one"}]}),
    ("text_slice", {"column": "notes", "side": "middle", "skip": 2, "count": 4}), ("text_length", {"column": "notes", "what": "words"}),
    ("change_type", {"columns": ["text price"], "to": "number"}), ("change_type", {"columns": ["text price", "price"], "to": "integer"}),
    ("change_type", {"columns": ["date text"], "to": "date"}), ("change_type", {"columns": ["qty", "when", "member"], "to": "text"}),
    ("change_type", {"columns": ["city"], "to": "category"}), ("change_type", {"columns": ["qty"], "to": "bool"}),
    ("auto_types", {}), ("clean_names", {"style": "snake"}), ("clean_names", {"style": "title"}), ("clean_names", {"style": "trim"}),
    *[("outliers", {"columns": ["price", "it's odd"], "method": m, "action": a}) for m in ("iqr", "zscore", "percentile") for a in ("cap", "remove", "missing", "flag")],
    ("clip_range", {"columns": ["price"], "low": 50, "high": "1,000"}), ("clip_range", {"columns": ["qty"], "high": 5, "action": "missing"}),
    ("round_numbers", {"columns": ["price"], "places": 1, "how": "up"}), ("round_numbers", {"columns": ["price"], "places": -1, "how": "down"}), ("round_numbers", {"columns": ["price"], "places": 0}),
    ("rename_columns", {"pairs": [{"from": "it's odd", "to": "odd"}]}), ("drop_columns", {"columns": ["notes"]}), ("keep_columns", {"columns": ["qty", "city"]}),
    ("move_column", {"columns": ["qty"], "to": "first"}), ("move_column", {"columns": ["id", "qty"], "to": "after", "anchor": "when"}),
    ("copy_column", {"column": "qty"}), ("row_number", {}), ("row_number", {"group_by": ["city"]}),
    ("filter_rows", {"conditions": [{"column": "price", "op": "gt", "value": "100"}, {"column": "city", "op": "contains", "value": "KAR"}], "match": "any"}),
    ("filter_rows", {"action": "remove", "conditions": [{"column": "city", "op": "missing"}]}),
    ("filter_rows", {"conditions": [{"column": "when", "op": "between", "value": "2024-02-01", "value2": "2024-06-30"}]}),
    ("filter_rows", {"conditions": [{"column": "member", "op": "eq", "value": "yes"}]}),
    ("filter_rows", {"conditions": [{"column": "qty", "op": "in", "value": "1, 2,3"}]}),
    ("sort_rows", {"sorts": [{"column": "city"}, {"column": "price", "desc": True}]}),
    ("top_n", {"n": 2, "column": "price", "group_by": ["team name"]}), ("top_n", {"n": 5, "column": "when", "side": "bottom"}),
    *[("sample_rows", {"how": h, "n": 10, "share": 20}) for h in ("random", "share", "first", "last")],
    ("row_range", {"start": 5, "end": 9}), ("shuffle_rows", {}), ("header_from_row", {"row": 1}),
    *[("math_columns", {"a": "price", "how": h, "with": "column", "b": "qty"}) for h in ("add", "sub", "mul", "div", "pct_of", "change", "pow", "mod", "larger", "smaller")],
    ("math_columns", {"a": "price", "how": "sub", "with": "number", "n": -5}),
    ("formula", {"expr": "price * qty - sqrt(price)", "name": "total"}), ("formula", {"expr": "`it's odd` × 2", "name": "twice"}), ("formula", {"expr": "`team name`", "name": "copy"}), ("formula", {"expr": "price ÷ 2", "name": "half"}),
    ("if_column", {"conditions": [{"column": "price", "op": "ge", "value": "100"}], "then": "High", "other": "Low", "name": "level"}),
    ("if_column", {"conditions": [{"column": "price", "op": "ge", "value": "100"}], "then": "1", "other": ""}),
    ("if_column", {"conditions": [{"column": "price", "op": "ge", "value": "100"}], "then": "High", "other": ""}),
    *[("transform_number", {"columns": ["price", "it's odd"], "fn": fn, "into": i}) for fn in ("log", "log1p", "sqrt", "square", "abs", "neg", "inv") for i in ("new", "replace")],
    *[("scale", {"columns": ["price"], "method": m}) for m in ("standard", "minmax", "robust", "maxabs")],
    ("bin_numbers", {"column": "price", "how": "width", "bins": 4}), ("bin_numbers", {"column": "price", "how": "count", "bins": 3, "labels": "Low, Mid, High"}), ("bin_numbers", {"column": "price", "how": "custom", "edges": "90, 110"}),
    ("rank", {"column": "price"}), ("rank", {"column": "price", "side": "bottom", "group_by": ["team name"]}),
    *[("running", {"column": "qty", "how": h, "order_by": "when", "group_by": g}) for h in ("cumsum", "cummax", "cummin", "cumcount") for g in ([], ["team name"])],
    ("rolling", {"column": "price", "window": 3}), ("rolling", {"column": "price", "window": 3, "how": "sum", "order_by": "when", "group_by": ["team name"]}),
    *[("compare_rows", {"column": "qty", "how": h, "order_by": "when"}) for h in ("diff", "pct", "lag", "lead")],
    ("share_of_total", {"column": "qty"}), ("share_of_total", {"column": "qty", "group_by": ["city"]}), ("group_value", {"group_by": ["city"], "column": "price", "how": "mean"}),
    ("row_stats", {"columns": ["price", "qty"], "how": "mean"}), ("clusters", {"columns": ["price", "qty"], "k": 3}),
    ("date_parts", {"column": "when", "parts": ["year", "quarter", "month", "month_name", "year_month", "week", "day", "weekday", "is_weekend", "hour", "minute", "date_only"]}),
    *[("date_gap", {"start": "when", "end": "until", "unit": u}) for u in ("days", "hours", "weeks", "months", "years")], ("date_shift", {"column": "when", "n": 2, "unit": "months"}),
    ("date_text", {"column": "when", "format": "%d %b %Y"}), ("one_hot", {"columns": ["team name", "member"]}), ("label_encode", {"columns": ["city"]}), ("label_encode", {"columns": ["city"], "how": "count"}),
    ("group_by", {"keys": ["city", "member"], "aggs": [{"column": "price", "how": "mean"}, {"column": "qty", "how": "sum", "name": "total qty"}]}), ("group_by", {"keys": ["city"]}),
    ("pivot", {"index": ["city"], "across": "team name", "values": "qty", "totals": True}), ("unpivot", {"spread": ["price", "qty"], "keep": ["id"]}), ("transpose", {"column": "id"}),
    ("by_period", {"date": "when", "period": "MS", "aggs": [{"column": "qty", "how": "sum"}], "group_by": ["team name"]}), ("by_period", {"date": "when", "period": "W"}),
    ("explode", {"column": "tags"}), ("set_cell", {"column": "qty", "row": 2, "value": "2.5"}), ("set_cell", {"column": "city", "row": 0, "value": ""}), ("set_cell", {"column": "member", "row": 0, "value": "no"}), ("delete_rows", {"rows": [0, 5]}),
    ("sql", {"query": "SELECT city, sum(qty) AS q FROM sheet GROUP BY 1 ORDER BY 1"}), ("sql", {"query": "UPDATE sheet SET qty = 0 WHERE city = 'Lahore'"}),
    ("python", {"code": "df['double'] = df['qty'] * 2"}),
]


def dataset(ws, df, name="sheet"):
    folder = ws.folder_for_upload()
    df.to_parquet(folder / f"{name}.parquet", index=False)
    return ws.add_file(folder / f"{name}.parquet")


@pytest.mark.parametrize("op,params", CASES, ids=[f"{i}-{o}" for i, (o, _) in enumerate(CASES)])
def test_every_button(ws, mixed, op, params):
    ds = dataset(ws, mixed)
    before = ds.df.copy()
    step = ds.apply(op, params)
    assert step.title and step.code
    assert isinstance(ds.df.index, pd.RangeIndex) and ds.df.columns.is_unique
    pd.testing.assert_frame_equal(ds.state(0), before)  # the original is never changed
    out = {}
    exec("\n".join(["import numpy as np", "import pandas as pd", ds.load_code.replace("'sheet.parquet'", repr(str(ws.path(ds.source.file))))] + [s.code for s in ds.steps]), out)
    pd.testing.assert_frame_equal(out["df"], ds.df)


def test_all_buttons_are_covered():
    assert set(ops.OPS) - {c[0] for c in CASES} == {"merge", "append"}


def value(ws, df, op, params):
    ds = dataset(ws, df)
    ds.apply(op, params)
    return ds.df


def test_fill_results(ws):
    df = pd.DataFrame({"n": [10, np.nan, 20, 90], "g": ["a", "a", "b", "b"]})
    assert value(ws, df, "fill_missing", {"columns": ["n"], "method": "mean"})["n"].tolist() == [10, 40, 20, 90]
    assert value(ws, df, "fill_missing", {"columns": ["n"], "method": "median"})["n"].tolist() == [10, 20, 20, 90]
    assert value(ws, df, "fill_missing", {"columns": ["n"], "method": "value", "value": "300"})["n"].tolist() == [10, 300, 20, 90]
    assert value(ws, df, "fill_missing", {"columns": ["n"], "method": "group_mean", "group_by": "g"})["n"].tolist() == [10, 10, 20, 90]
    assert value(ws, df, "fill_missing", {"columns": ["n"], "method": "interpolate"})["n"].tolist() == [10, 15, 20, 90]


def test_numbers_from_text(ws):
    df = pd.DataFrame({"p": ["Rs 1,200", "PKR 45.5", "(300)", "12%", "abc", "$7", "-3"]})
    got = value(ws, df, "change_type", {"columns": ["p"], "to": "number"})["p"]
    assert got.tolist()[:4] == [1200, 45.5, -300, 12] and np.isnan(got[4]) and got.tolist()[5:] == [7, -3]
    df = pd.DataFrame({"p": ["1.234,56", "7,5"]})
    assert value(ws, df, "change_type", {"columns": ["p"], "to": "number", "comma": True})["p"].tolist() == [1234.56, 7.5]


@pytest.mark.parametrize("texts,first", [
    (["03/04/2024", "25/12/2024"], "2024-04-03"), (["03/04/2024", "12/25/2024"], "2024-03-04"), (["2024-04-03", "2024-12-25"], "2024-04-03"),
    (["3 Apr 2024", "25 Dec 2024"], "2024-04-03"), (["2024-04-03T10:00:00Z", "2024-04-04T10:00:00Z"], "2024-04-03 10:00:00")])
def test_dates_from_text(ws, texts, first):
    got = value(ws, pd.DataFrame({"d": texts}), "change_type", {"columns": ["d"], "to": "date"})["d"]
    assert got[0] == pd.Timestamp(first) and got.notna().all() and got.dt.tz is None


@pytest.mark.parametrize("numbers,first", [([45000, 45001], "2023-03-15"), ([20240403, 20241225], "2024-04-03"), ([2023, 2024], "2023-01-01"), ([1712102400, 1712188800], "2024-04-03")])
def test_dates_from_numbers(ws, numbers, first):
    assert value(ws, pd.DataFrame({"d": numbers}), "change_type", {"columns": ["d"], "to": "date"})["d"][0] == pd.Timestamp(first)


def test_phone_numbers_stay_text():
    assert ops.guess_type(pd.Series(["03001234567", "03217654321"])) is None
    assert ops.guess_type(pd.Series(["1,200", "300"])) == "number"
    assert ops.guess_type(pd.Series(["yes", "no", "yes"])) == "bool"
    assert ops.guess_type(pd.Series(["Karachi", "Lahore"])) is None


def test_whole_day_filters(ws):
    df = pd.DataFrame({"t": pd.to_datetime(["2024-01-01 09:00", "2024-01-02 23:30", "2024-01-03 00:00"]), "n": [1, 2, 3]})
    keep = lambda o, v, v2=None: value(ws, df, "filter_rows", {"conditions": [{"column": "t", "op": o, "value": v, "value2": v2}]})["n"].tolist()  # noqa: E731
    assert keep("le", "2024-01-02") == [1, 2] and keep("gt", "2024-01-02") == [3] and keep("eq", "2024-01-02") == [2] and keep("between", "2024-01-01", "2024-01-02") == [1, 2]


def test_custom_ranges(ws):
    got = value(ws, pd.DataFrame({"age": [10, 18, 40, 70]}), "bin_numbers", {"column": "age", "how": "custom", "edges": "18, 60", "labels": "Child, Adult, Senior"})
    assert got["age_group"].astype(str).tolist() == ["Child", "Adult", "Adult", "Senior"]


def test_mixed_text_and_numbers_survive_text_actions(ws):
    ds = dataset(ws, pd.DataFrame({"a": ["x"]}))
    ds.states[0] = pd.DataFrame({"a": pd.Series([" x ", 5, None], dtype=object)})
    ds.apply("trim_spaces", {"columns": ["a"]})
    assert ds.df["a"].tolist()[:2] == ["x", "5"] and pd.isna(ds.df["a"][2])


@pytest.mark.parametrize("op,params,words", [
    ("fill_missing", {"columns": ["city"], "method": "mean"}, "holds text"), ("fill_missing", {"columns": ["price"], "method": "value", "value": "abc"}, "does not fit"),
    ("fill_missing", {"columns": ["price"], "method": "value", "value": ""}, "Type the value"), ("fill_missing", {"columns": [], "method": "mean"}, "at least one column"),
    ("drop_columns", {"columns": ["nope"]}, "no column called"), ("rename_columns", {"pairs": [{"from": "city", "to": "price"}]}, "Two columns"),
    ("formula", {"expr": "price *"}, "not complete"), ("formula", {"expr": "cost * 2"}, "cost"), ("formula", {"expr": "@pd.io"}, "Use only"), ("formula", {"expr": "x = 3"}, "Leave out"),
    ("math_columns", {"a": "price", "how": "div", "with": "number", "n": 0}, "zero"), ("find_replace", {"columns": ["city"], "find": "(", "match": "regex"}, "pattern is not valid"),
    ("merge", {"other": "x"}, "Choose the table"), ("clip_range", {"columns": ["price"], "low": 5, "high": 1}, "above the highest"), ("python", {"code": "df = 5"}, "not a table"),
    ("one_hot", {"columns": ["text price"]}, None), ("date_parts", {"column": "city", "parts": ["year"]}, "needs dates")])
def test_mistakes_get_clear_messages(ws, mixed, op, params, words):
    ds = dataset(ws, mixed)
    if words is None:
        ds.apply(op, params)
        return
    with pytest.raises(UserError, match=words):
        ds.apply(op, params)
    assert ds.cursor == 0


def test_join_and_stack(ws):
    a, b = dataset(ws, pd.DataFrame({"cust": [1, 2, 3], "amt": [5, 6, 7]}), "sales"), dataset(ws, pd.DataFrame({"id": ["1", "2"], "name": ["Ali", "Sana"], "amt": [0, 0]}), "people")
    keys = [{"left": "cust", "right": "id"}]
    a.apply("merge", {"other": "people", "keys": keys, "how": "left"})
    assert a.df["name"].tolist()[:2] == ["Ali", "Sana"] and "amt_people" in a.df
    a.goto(0)
    a.apply("merge", {"other": "people", "keys": keys, "how": "anti"})
    assert a.df["cust"].tolist() == [3] and list(a.df.columns) == ["cust", "amt"]
    a.goto(0)
    a.apply("append", {"others": ["people"], "source": True})
    assert a.df["source"].tolist() == ["sales"] * 3 + ["people"] * 2


def test_replay_uses_the_other_table_as_it_was(ws):
    """Later edits to a joined table must not leak into an earlier join, even after a restart."""
    from nuqta.workspace import Workspace

    a, b = dataset(ws, pd.DataFrame({"k": [1, 2]}), "left_side"), dataset(ws, pd.DataFrame({"k": [1, 2], "v": [10, 20]}), "right_side")
    a.apply("merge", {"other": "right_side", "keys": [{"left": "k", "right": "k"}], "how": "left"})
    b.apply("math_columns", {"a": "v", "how": "mul", "with": "number", "n": 100, "name": "v2"})
    b.apply("merge", {"other": "left_side", "keys": [{"left": "k", "right": "k"}], "how": "left"})
    want_a, want_b = a.df.copy(), b.df.copy()
    again = Workspace(ws.folder)
    pd.testing.assert_frame_equal(again.get(a.id).df, want_a)
    pd.testing.assert_frame_equal(again.get(b.id).df, want_b)


def test_exported_script_runs_on_its_own(ws, tmp_path):
    a, b = dataset(ws, pd.DataFrame({"k": [1, 2, 2], "x": [1.0, None, 3.0]}), "facts"), dataset(ws, pd.DataFrame({"k": [1, 2], "v": ["a", "b"]}), "names")
    b.apply("change_case", {"columns": ["v"], "case": "upper"})
    a.apply("fill_missing", {"columns": ["x"], "method": "value", "value": "300"})
    a.apply("merge", {"other": "names", "keys": [{"left": "k", "right": "k"}], "how": "left"})
    a.apply("sql", {"query": "SELECT v, sum(x) AS total FROM facts GROUP BY v ORDER BY v"})
    for d in (a, b):
        (tmp_path / d.source.shown).write_bytes(ws.path(d.source.file).read_bytes())
    (tmp_path / "run.py").write_text(exporters.script_text(ws, a), encoding="utf-8")
    done = subprocess.run([sys.executable, "run.py"], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "facts_clean.csv"), a.df, check_dtype=False)
    assert a.df["total"].tolist() == [1.0, 303.0]


def test_undo_redo_and_removing_a_step(ws):
    ds = dataset(ws, pd.DataFrame({"n": [1.0, None, 3.0], "m": [1, 2, 3]}))
    first = ds.apply("fill_missing", {"columns": ["n"], "method": "value", "value": 9})
    ds.apply("math_columns", {"a": "n", "how": "mul", "with": "column", "b": "m", "name": "t"})
    assert ds.df["t"].tolist() == [1, 18, 9]
    ds.goto(1)
    assert "t" not in ds.df
    ds.goto(2)
    ds.remove_step(first.id)
    assert ds.cursor == 1 and ds.df["t"].isna().sum() == 1
    ds.apply("rename_columns", {"pairs": [{"from": "t", "to": "total"}]})
    with pytest.raises(UserError, match="depends on it"):
        ds.remove_step(ds.steps[0].id)
    assert ds.df["total"].isna().sum() == 1


def test_old_states_are_rebuilt_when_memory_is_tight(ws, monkeypatch):
    monkeypatch.setattr("nuqta.workspace.BUDGET", 1)
    ds = dataset(ws, pd.DataFrame({"n": [3, 1, 2]}))
    for i in range(5):
        ds.apply("math_columns", {"a": "n", "how": "add", "with": "number", "n": i, "name": f"c{i}"})
    assert ds.states[2] is None
    ds.goto(2)
    assert list(ds.df.columns) == ["n", "c0", "c1"]
