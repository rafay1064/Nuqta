"""Opening files, charts, studies, SQL, Python, saving, and the web API."""

import io
import json
import sqlite3
import time
import zipfile

import numpy as np
import pandas as pd
import pytest

from nuqta import analysis, charts, exporters, loaders, report, sql
from nuqta.core import UserError
from nuqta.workspace import Workspace

PEOPLE = pd.DataFrame({"name": ["Ali", "Sana", "Zoya"], "age": [30, 41, 25], "joined": pd.to_datetime(["2024-01-02", "2024-02-03", "2024-03-04"]), "score": [1.5, None, 3.0]})


@pytest.mark.parametrize("fmt", list(exporters.FORMATS))
def test_every_format_saves_and_the_readable_ones_open_again(tmp_path, fmt):
    path = tmp_path / f"people{exporters.FORMATS[fmt][1]}"
    exporters.write(PEOPLE, fmt, path, "people")
    assert path.stat().st_size > 20
    if fmt in ("sql", "md"):
        return
    info = loaders.inspect(path)
    df, code, _ = loaders.load(path, {"choice": info["choices"][0]} if info["choices"] else {}, path.name)
    assert df["name"].tolist() == ["Ali", "Sana", "Zoya"] and df["age"].tolist() == [30, 41, 25] and pd.isna(df["score"][1])
    assert path.name in code


@pytest.mark.parametrize("raw,cols", [
    ("a;b\n1;2\n3;4\n".encode(), ["a", "b"]), ("a\tb\n1\t2\n".encode(), ["a", "b"]), ("a|b\n1|2\n".encode(), ["a", "b"]),
    ("نام,شہر\nعلی,کراچی\n".encode(), ["نام", "شہر"]), ("name,city\nJosé,Málaga\n".encode("cp1252"), ["name", "city"]), ("a,b\n1,2\n".encode("utf-16"), ["a", "b"]),
    ("a,b\n1,2\n".encode("utf-8-sig"), ["a", "b"]), (b'a,b\n"x, y",2\n', ["a", "b"]), (b"a,a\n1,2\n", None)])
def test_text_files_in_the_wild(tmp_path, raw, cols):
    p = tmp_path / "x.csv"
    p.write_bytes(raw)
    df, _, _ = loaders.load(p, {}, "x.csv")
    assert len(df) >= 1 and df.shape[1] == 2 and df.columns.is_unique
    if cols:
        assert list(df.columns) == cols


def test_leading_zeros_are_kept(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("phone,n\n03001234567,1\n03111234567,2\n")
    df, _, _ = loaders.load(p, {}, "x.csv")
    assert df["phone"].tolist() == ["03001234567", "03111234567"]


@pytest.mark.parametrize("name,raw", [("x.csv", b""), ("x.xlsx", b"not a workbook"), ("x.pkl", b"\x80\x04"), ("x.json", b"{oops"), ("x.parquet", b"zzz"), ("x.db", b"zzz"), ("x.zip", b"zzz"), ("x.exe", b"MZ\x00\x01")])
def test_broken_files_say_so(tmp_path, name, raw):
    p = tmp_path / name
    p.write_bytes(raw)
    with pytest.raises(UserError):
        info = loaders.inspect(p)
        loaders.load(p, {"choice": info["choices"][0]} if info["choices"] else {}, name)


CHARTS = {
    "bar": [{"x": "city", "y": "price", "agg": "mean", "hue": "team name"}, {"x": "city"}, {"x": "member"}], "lollipop": [{"x": "city", "y": "qty", "agg": "sum"}], "pareto": [{"x": "city"}], "waterfall": [{"x": "city", "y": "qty"}],
    "line": [{"x": "when", "y": ["price", "qty"]}, {"x": "when", "y": ["price"], "hue": "team name"}, {"x": "qty", "y": ["price"]}], "area": [{"x": "when", "y": "qty", "hue": "team name"}, {"x": "when", "hue": "city"}], "calendar": [{"x": "when"}, {"x": "when", "y": "qty"}],
    "scatter": [{"x": "price", "y": "qty", "hue": "team name", "size": "qty", "frame": "square"}, {"x": "price", "y": "qty", "hue": "qty"}], "scatter3d": [{"x": "price", "y": "qty", "z": "it's odd"}],
}


@pytest.mark.parametrize("kind", list(charts.CHARTS))
def test_every_chart_draws(ws, mixed, kind):
    for p in CHARTS.get(kind, [None]):
        if p is None:
            p = next((s["params"] for s in charts.suggest(mixed) if s["type"] == kind), None) or guess(charts.CHARTS[kind].fields, mixed)
        for style in ("clean", "dark"):
            png = charts.draw(charts.build(kind, {**p, "style": style, "title": "Price & $cost$ 100%"}, mixed), mixed, ws.plot_lock, dpi=50)
            assert png[:4] == b"\x89PNG" and len(png) > 1500


def guess(fields, df):
    """Fill a form the way a person would: first columns that fit."""
    first = {"number": ["price", "qty", "it's odd"], "text": ["city", "team name"], "date": ["when"], "bool": ["member"]}
    p, used = {}, set()
    for f in fields:
        f = f if isinstance(f, dict) else f.__dict__
        if f["type"] not in ("column", "columns") or f.get("optional"):
            continue
        fits = [c for k in (f.get("kinds") or ["text", "number"]) for c in first.get(k, []) if c not in used]
        p[f["name"]] = fits[:3] if f["type"] == "columns" else fits[0]
        used.update(p[f["name"]] if f["type"] == "columns" else [p[f["name"]]])
    return p


@pytest.mark.parametrize("fmt,start", [("png", b"\x89PNG"), ("svg", b"<?xml"), ("pdf", b"%PDF"), ("jpg", b"\xff\xd8")])
def test_chart_files(ws, mixed, fmt, start):
    assert charts.draw(charts.build("bar", {"x": "city"}, mixed), mixed, ws.plot_lock, fmt, 80).startswith(start)


STUDIES = {
    "describe": [{"columns": ["price", "qty"]}, {"columns": ["price"], "group_by": "city"}], "counts": [{"column": "city"}], "crosstab": [{"a": "city", "b": "team name"}],
    "compare": [{"value": "price", "group": "team name"}, {"value": "price", "group": "city"}], "normality": [{"column": "price"}], "correlation": [{"columns": ["price", "qty", "it's odd"]}],
    "regression": [{"y": "price", "x": ["qty", "it's odd"]}], "drivers": [{"target": "price", "features": ["qty", "city", "when"]}, {"target": "team name", "features": []}],
    "trend": [{"date": "when", "value": "qty"}], "forecast": [{"date": "when", "value": "qty", "period": "MS"}], "segments": [{"columns": ["price", "qty"]}, {"columns": ["price", "qty", "it's odd"], "k": 3}], "abc": [{"item": "city", "value": "qty"}]}


@pytest.mark.parametrize("study", list(analysis.STUDIES))
def test_every_study_runs(client, mixed, study):
    t = put(client, mixed)
    for p in STUDIES[study]:
        r = client.post(f"/api/tables/{t}/study", json={"id": study, "params": p})
        assert r.status_code == 200, (study, p, r.json())
        out = r.json()
        assert out["says"] and all(isinstance(x, str) and "nan" not in x.lower().split() for x in out["says"]), out["says"]
        assert out["tables"] and out["code"]
        if out.get("action"):
            a = out["action"]
            assert client.post(f"/api/tables/{t}/preview", json={"op": a["op"], "params": a["params"]}).status_code == 200


def put(client, df, name="sheet"):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    r = client.post("/api/upload", files={"file": (f"{name}.parquet", buf.getvalue())})
    assert r.status_code == 200, r.json()
    return r.json()["tables"][0]["id"]


def test_study_numbers_are_right(ws):
    df = pd.DataFrame({"y": [3.0, 5, 7, 9, 11, 13], "x": [1.0, 2, 3, 4, 5, 6]})
    out = analysis.run("regression", {"y": "y", "x": ["x"]}, df)
    assert "2" in json.dumps(out["tables"]) and out["says"]
    out = analysis.run("correlation", {"columns": ["x", "y"]}, df)
    assert any("1" in str(c) for c in out["tables"][0]["rows"][0])


def test_sql(ws):
    frames = {"people": PEOPLE}
    assert sql.run("select name from people where age > 28 order by age desc", frames)["rows"] == [["Sana"], ["Ali"]]
    assert sql.write_target("update people set age = 1") == "people" and sql.write_target("select 1") is None
    for q, words in [("select nme from people", "nme"), ("selec 1", "selec"), ("select * from persons", "persons"), ("", "query"), ("select * from read_csv('/etc/passwd')", None), ("copy people to '/tmp/x.csv'", None)]:
        with pytest.raises(UserError, match=words):
            sql.run(q, frames)


def test_python_page(client):
    t = put(client, PEOPLE, "people")
    go = lambda code: client.post(f"/api/tables/{t}/python", json={"code": code}).json()  # noqa: E731
    r = go("print('hi')\ndf.age.mean()")
    assert r["stdout"] == "hi\n" and "32" in json.dumps(r["result"]) and not r["changed"]
    assert go("df['b'] = 1")["changed"] and "b" not in [c["name"] for c in client.get(f"/api/tables/{t}").json()["columns"]]
    assert "KeyError" in go("df['nope']")["error"]
    assert len(go("df.plot(x='name', y='age')\nplt.show()")["figures"]) == 1
    assert go("people.shape")["result"]


def test_a_stuck_python_cell_can_be_stopped(client):
    import threading

    t, box = put(client, PEOPLE, "people"), {}
    th = threading.Thread(target=lambda: box.update(client.post(f"/api/tables/{t}/python", json={"code": "while True:\n    pass"}).json()))
    th.start()
    time.sleep(0.6)
    assert client.post(f"/api/tables/{t}/python/stop").json()["stopped"]
    th.join(5)
    assert not th.is_alive() and "top" in box["error"]


def test_a_full_session(client, ws, tmp_path):
    boot = client.get("/api/boot").json()
    assert len(boot["ops"]) == 65 and len(boot["charts"]) == 25 and len(boot["studies"]) == 12
    t = client.post("/api/sample", json={"id": "orders"}).json()["tables"][0]["id"]
    meta, health = client.get(f"/api/tables/{t}").json(), client.get(f"/api/tables/{t}/health").json()
    assert meta["rows"] == 1224 and health["score"] < 90 and health["issues"]
    done = []
    while True:
        r = client.post(f"/api/tables/{t}/fix_next", json={"done": done}).json()
        if not r["id"]:
            break
        done.append(r["id"])
        assert len(done) < 40
    after = client.get(f"/api/tables/{t}/health").json()
    assert done and after["score"] > health["score"] and not [i for i in after["issues"] if i["safe"]]
    for i in after["issues"]:
        if i["fix"]:
            r = client.post(f"/api/tables/{t}/preview", json=i["fix"])
            assert r.status_code == 200, (i, r.json())
    r = client.post(f"/api/tables/{t}/rows", json={"offset": 100, "limit": 50, "search": "karachi", "sort": [{"column": meta["columns"][0]["name"], "desc": True}]}).json()
    assert 0 < len(r["rows"]) <= 50 and len(r["positions"]) == len(r["rows"])

    # board, exports and the project file
    s = client.get(f"/api/tables/{t}/suggest").json()["charts"]
    for c in s:
        assert client.post(f"/api/tables/{t}/chart", json=c).status_code == 200, c
    number = next(c["name"] for c in client.get(f"/api/tables/{t}").json()["columns"] if c["kind"] == "number")
    board = [{"dataset": t, "kind": "kpi", "type": "kpi", "params": {"how": "sum", "column": number}, "title": "Total"}, {"dataset": t, "kind": "chart", "type": s[0]["type"], "params": s[0]["params"], "title": "First"}]
    assert len(client.put("/api/board", json={"items": board}).json()["board"]) == 2
    for fmt in [*exporters.FORMATS, "py", "ipynb", "recipe", "report"]:
        r = client.post(f"/api/tables/{t}/export", json={"format": fmt})
        assert r.status_code == 200, (fmt, r.json())
        got = client.get(r.json()["url"])
        assert got.status_code == 200 and len(got.content) == r.json()["size"]
        if fmt == "report":
            assert b"<script" not in got.content and "nan" not in got.text.lower().split()
        if fmt == "recipe":
            recipe = got.json()
    assert client.post("/api/board/export", json={"title": "My <b>board</b>"}).status_code == 200
    rows = client.get(f"/api/tables/{t}").json()["rows"]
    project = client.get(client.post("/api/project").json()["url"]).content
    assert client.post("/api/upload", files={"file": ("x.nuqta", project)}).json()["project"]
    again = client.get("/api/boot").json()
    assert client.get(f"/api/tables/{again['tables'][0]['id']}").json()["rows"] == rows and len(again["board"]) == 2

    # the same cleaning on a fresh copy
    t2 = client.post("/api/sample", json={"id": "orders"}).json()["tables"][0]["id"]
    r = client.post(f"/api/tables/{t2}/replay", json={"recipe": recipe}).json()
    assert r["table"]["rows"] == rows


def test_sheets_and_zips_ask_which_one(client, tmp_path):
    exporters.write_xlsx({"One": PEOPLE, "Two": PEOPLE.head(1)}, tmp_path / "b.xlsx")
    r = client.post("/api/upload", files={"file": ("b.xlsx", (tmp_path / "b.xlsx").read_bytes())}).json()["choose"]
    assert r["choices"] == ["One", "Two"]
    r = client.post("/api/open", json={"token": r["token"], "choices": ["One", "Two"]}).json()
    assert len(r["tables"]) == 2 and r["tables"][0]["name"] != r["tables"][1]["name"]
    client.delete(f"/api/tables/{r['tables'][0]['id']}")
    assert client.get(f"/api/tables/{r['tables'][1]['id']}").json()["rows"] == 1
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("in/a.csv", "a\n1\n")
        z.writestr("../../evil.csv", "b\n2\n")
    r = client.post("/api/upload", files={"file": ("z.zip", buf.getvalue())}).json()
    r = client.post("/api/open", json={"token": r["choose"]["token"], "choices": r["choose"]["choices"]}).json()
    assert len(r["tables"]) == 2


def test_paste_and_reload(client):
    t = client.post("/api/paste", json={"text": "junk line\na\tb\n1\t2\n3\t4"}).json()["tables"][0]["id"]
    r = client.post(f"/api/tables/{t}/reload", json={"options": {"skip_rows": 1}}).json()["table"]
    assert [c["name"] for c in r["columns"]] == ["a", "b"] and r["rows"] == 2


def test_sql_page_changes_a_table(client):
    t = put(client, PEOPLE, "people")
    r = client.post("/api/sql", json={"query": "UPDATE people SET score = 300 WHERE score IS NULL"}).json()
    assert r["changed"] == t and r["table"]["cursor"] == 1
    assert client.post("/api/sql", json={"query": "select max(score) from people"}).json()["rows"] == [[300]]
    assert client.post("/api/sql/save", json={"query": "select name from people", "name": "Names"}).json()["tables"][0]["name"] == "Names"


def test_everything_survives_a_restart(client, ws):
    t = put(client, PEOPLE, "people")
    client.post(f"/api/tables/{t}/apply", json={"op": "fill_missing", "params": {"columns": ["score"], "method": "value", "value": 300}})
    again = Workspace(ws.folder).get(t)
    assert again.df["score"].tolist() == [1.5, 300, 3] and again.cursor == 1
    again.goto(0)
    assert again.df["score"].isna().sum() == 1


def test_dashboard_workbook_has_linked_charts_and_kpis(client):
    table = put(client, pd.DataFrame({"city": ["Karachi", "Lahore", "Karachi"], "team": ["A", "A", "B"], "sales": [10, 20, 15]}), "sales")
    board = [
        {"dataset": table, "kind": "kpi", "type": "kpi", "params": {"how": "sum", "column": "sales"}, "title": "Total sales"},
        {"dataset": table, "kind": "chart", "type": "bar", "params": {"x": "city", "y": "sales", "agg": "sum", "hue": "team", "mode": "share"}, "title": "Sales by city"},
    ]
    assert client.put("/api/board", json={"items": board}).status_code == 200

    response = client.post("/api/board/export/xlsx", json={"title": "My dashboard"})
    assert response.status_code == 200, response.json()
    content = client.get(response.json()["url"]).content
    with zipfile.ZipFile(io.BytesIO(content)) as workbook:
        files = set(workbook.namelist())
        assert "xl/charts/chart1.xml" in files
        assert "xl/tables/table1.xml" in files
        workbook_xml = workbook.read("xl/workbook.xml").decode()
        dashboard_xml = workbook.read("xl/worksheets/sheet1.xml").decode()
        chart_xml = workbook.read("xl/charts/chart1.xml").decode()
        table_xml = workbook.read("xl/tables/table1.xml").decode()
        shared_strings = workbook.read("xl/sharedStrings.xml").decode()
    assert 'name="Dashboard"' in workbook_xml
    assert "Total sales" in shared_strings and "SUM(NuqtaData1Column2)" in dashboard_xml
    assert "SUMIFS(NuqtaData1Column2,NuqtaData1Column0,AD2,NuqtaData1Column1,AE$1)" in dashboard_xml
    assert "Sales by city" in chart_xml and "Dashboard!$" in chart_xml and 'grouping val="percentStacked"' in chart_xml
    assert chart_xml.count("<c:ser>") == 2
    assert 'name="NuqtaData1"' in table_xml
    assert "NuqtaRow" in table_xml and "calculatedColumnFormula>1" in table_xml
    assert "OFFSET('Data - sales'!$C$2" in workbook_xml


def test_dashboard_workbook_exports_every_chart_type(client, mixed):
    table = put(client, mixed, "mixed")
    items = [
        {"dataset": table, "kind": "chart", "type": kind, "params": guess(chart.fields, mixed), "title": chart.title}
        for kind, chart in charts.CHARTS.items()
    ]
    assert client.put("/api/board", json={"items": items}).status_code == 200
    response = client.post("/api/board/export/xlsx", json={"title": "All charts"})
    assert response.status_code == 200, response.json()
    with zipfile.ZipFile(io.BytesIO(client.get(response.json()["url"]).content)) as workbook:
        charts_in_workbook = [name for name in workbook.namelist() if name.startswith("xl/charts/chart") and name.endswith(".xml")]
        assert len(charts_in_workbook) == len(charts.CHARTS)
        assert all("<c:plotVisOnly" not in workbook.read(name).decode() for name in charts_in_workbook)


def test_other_websites_cannot_reach_the_app(client):
    assert client.get("/api/boot", headers={"host": "evil.example"}).status_code == 403
    assert client.post("/api/sample", json={"id": "orders"}, headers={"x-nuqta": ""}).status_code == 403
    assert client.post("/api/open", json={"token": "../../../etc/passwd"}).status_code == 400
    assert client.get("/api/files/..%2F..%2Fetc/passwd").status_code >= 400


def test_awkward_tables_do_not_break_anything(client):
    empty = pd.DataFrame({"a": pd.Series([], dtype=float), "b": pd.Series([], dtype=object)})
    odd = pd.DataFrame({"n": [np.inf, -np.inf, 1.0], "all gone": [None] * 3, "big": [2**60, 1, 2], "<b>x</b>": ["<script>", "'q'", '"d"'], "list": [[1], [2, 3], None], "٪": [1, 2, 3]})
    for df in (empty, odd, odd.head(1)):
        t = put(client, df)
        for path in ("", "/health", "/suggest"):
            r = client.get(f"/api/tables/{t}{path}")
            assert r.status_code == 200, (path, r.json())
        assert client.post(f"/api/tables/{t}/rows", json={}).status_code == 200
        for c in df.columns:
            assert client.post(f"/api/tables/{t}/values", json={"column": c}).status_code == 200
        r = client.post(f"/api/tables/{t}/export", json={"format": "report"})
        if df.empty:
            assert "no rows" in r.json()["error"]
            continue
        assert r.status_code == 200, r.json()
        assert "<script>" not in client.get(r.json()["url"]).text


def test_a_project_from_elsewhere_asks_first(client, tmp_path):
    """Steps are code, so a file made on another computer must not run by itself."""
    other = Workspace(tmp_path / "other")
    folder = other.folder_for_upload()
    PEOPLE.to_parquet(folder / "p.parquet")
    other.add_file(folder / "p.parquet").apply("python", {"code": "df['x'] = 1"})
    other.export_project(tmp_path / "p.nuqta")
    r = client.post("/api/upload", files={"file": ("p.nuqta", (tmp_path / "p.nuqta").read_bytes())}).json()
    assert "trust" in r and not client.get("/api/boot").json()["tables"]
    r = client.post("/api/open_project", json={"token": r["trust"]["token"]}).json()
    assert client.get(f"/api/tables/{r['tables'][0]['id']}").json()["cols"] == 5
    recipe = {"nuqta": "recipe", "steps": [{"op": "python", "params": {"code": "df['y'] = 1"}}]}
    t = r["tables"][0]["id"]
    assert client.post(f"/api/tables/{t}/replay", json={"recipe": recipe}).json() == {"trust": ["df['y'] = 1"]}
    assert client.post(f"/api/tables/{t}/replay", json={"recipe": recipe, "trust": True}).json()["done"] == 1
    assert client.post("/api/open_project", json={"token": ".."}).status_code == 400


def test_infinite_values_are_found_and_fixed(client):
    t = put(client, pd.DataFrame({"n": [np.inf, -np.inf, 1.0, 3.0]}))
    c = client.get(f"/api/tables/{t}").json()["columns"][0]
    assert c["mean"] == 2 and c["infinite"] == 2
    assert client.post(f"/api/tables/{t}/fix_next", json={}).json()["id"] == "inf:n"
    assert client.get(f"/api/tables/{t}").json()["columns"][0]["missing"] == 2


def test_kpis(ws):
    assert report.kpi(PEOPLE, {"how": "count"})["value"] == 3 and report.kpi(PEOPLE, {"how": "mean", "column": "age"})["value"] == 32


def test_sqlite_file(client, tmp_path):
    con = sqlite3.connect(tmp_path / "s.db")
    con.executescript("create table a(x); insert into a values (1); create table b(y); insert into b values (2),(3);")
    con.close()
    r = client.post("/api/upload", files={"file": ("s.db", (tmp_path / "s.db").read_bytes())}).json()
    r = client.post("/api/open", json={"token": r["choose"]["token"], "choices": ["b"]}).json()
    assert client.get(f"/api/tables/{r['tables'][0]['id']}").json()["rows"] == 2


def test_dashboard_chart_has_no_second_title():
    from nuqta import charts

    df = pd.DataFrame({"City": ["a", "b", "a"], "Sales": [1.0, 2.0, 3.0]})
    params = {"x": "City", "y": "Sales", "how": "sum", "title": "My title"}
    assert "My title" in charts.build("bar", params, df)
    assert "title=''" in charts.build("bar", {**params, "bare": True}, df)


def test_python_page_leaves_the_plot_look_as_it_was():
    import threading

    import matplotlib.pyplot as plt

    from nuqta import console

    before = dict(plt.rcParams)
    out = console.run("df.plot()", pd.DataFrame({"a": [1, 2, 3]}), {}, "t", threading.Lock())
    assert out["error"] is None and len(out["figures"]) == 1
    assert dict(plt.rcParams) == before


BANK = "Statement of account;;;\n;;;\nDate;Déscription;Betrag;Konto\n01.02.2025;Café Zürich;-1.234,50;0044\n13.02.2025;Gehalt;5.000,00;0045\n04.02.2025;;-12,00;0046\n"


def test_title_lines_and_european_numbers(tmp_path):
    from nuqta import loaders

    path = tmp_path / "bank.csv"
    path.write_bytes(BANK.encode("cp1252"))
    df, code, notes = loaders.load(path)
    assert list(df.columns) == ["Date", "Déscription", "Betrag", "Konto"]
    assert df["Betrag"].tolist() == [-1234.5, 5000.0, -12.0]
    assert df["Date"].tolist()[0] == "01.02.2025" and df["Konto"].tolist()[0] == "0044"
    assert "skiprows=2" in code and "line 3" in " ".join(notes)


@pytest.mark.parametrize("text", [
    "name,marks\nAli,3\nSara,4\n",
    ",a,b\n0,1,2\n1,3,4\n",
    "a\n1\n2\n",
    "id,note\n1,\n2,\n3,x\n",
    "city,2021,2022,2023\nLahore,1,2,3\n",
    "x;y\n1.5;2\n2.25;3\n",
])
def test_ordinary_files_are_read_from_the_first_line(tmp_path, text):
    from nuqta import loaders

    path = tmp_path / "a.csv"
    path.write_text(text)
    df, code, _ = loaders.load(path)
    assert "skiprows" not in code and "decimal" not in code
    assert len(df) == len(text.splitlines()) - 1


def test_a_comment_above_the_header_is_skipped(tmp_path):
    from nuqta import loaders

    path = tmp_path / "a.csv"
    path.write_text("# made by a machine\n\nname,marks\nAli,3\n")
    df, code, _ = loaders.load(path)
    assert list(df.columns) == ["name", "marks"] and len(df) == 1


def test_read_a_file_again_with_another_header_row(client):
    up = client.post("/api/upload", files={"file": ("bank.csv", BANK.encode("cp1252"))}).json()
    id = up["tables"][0]["id"]
    top = client.post(f"/api/tables/{id}/source", json={"options": {}}).json()
    assert top["kind"] == "text" and top["settings"] == {"encoding": "cp1252", "delimiter": ";", "decimal": ",", "header": True, "header_row": 3}
    assert [r["line"] for r in top["rows"]][:3] == [1, 3, 4]
    client.post(f"/api/tables/{id}/apply", json={"op": "drop_columns", "params": {"columns": ["Konto"]}})
    r = client.post(f"/api/tables/{id}/reload", json={"options": {**top["settings"], "header_row": 1}}).json()
    assert r["table"]["columns"][0]["name"] == "Statement of account" and len(r["skipped"]) == 1
    r = client.post(f"/api/tables/{id}/reload", json={"options": {"header": False, "header_row": ""}}).json()
    assert r["table"]["rows"] == 6  # every line, the title and the empty one included
    r = client.post(f"/api/tables/{id}/reload", json={"options": {"header": True, "header_row": 3}}).json()
    assert [c["name"] for c in r["table"]["columns"]][2] == "Betrag" and r["table"]["rows"] == 3


def test_choose_another_sheet_later(client, tmp_path):
    path = tmp_path / "two.xlsx"
    with pd.ExcelWriter(path) as w:
        pd.DataFrame({"a": [1]}).to_excel(w, sheet_name="First", index=False)
        pd.DataFrame([["Report", None], ["b", "c"], [2, 3]]).to_excel(w, sheet_name="Second", index=False, header=False)
    r = client.post("/api/upload", files={"file": ("two.xlsx", path.read_bytes())}).json()
    r = client.post("/api/open", json={"token": r["choose"]["token"], "choices": ["First"]}).json()
    id = r["tables"][0]["id"]
    top = client.post(f"/api/tables/{id}/source", json={"options": {"choice": "Second"}}).json()
    assert top["choices"] == ["First", "Second"] and top["settings"]["header_row"] == 2
    r = client.post(f"/api/tables/{id}/reload", json={"options": top["settings"]}).json()
    assert [c["name"] for c in r["table"]["columns"]] == ["b", "c"]


def test_two_files_with_one_name_stay_apart(ws):
    path = ws.folder_for_upload() / "sales.csv"
    path.write_text("a,b\n1,2\n")
    names = [ws.add_file(path).name for _ in range(3)]
    assert names == ["sales", "sales 2", "sales 3"] and len({d.var for d in ws.items.values()}) == 3


def test_a_second_start_uses_the_open_copy(tmp_path, monkeypatch):
    """Two copies would overwrite each other's workspace."""
    import subprocess
    import sys
    import webbrowser

    from nuqta import __main__ as launcher

    port = str(launcher.free_port("127.0.0.1", 0))
    monkeypatch.setenv("NUQTA_HOME", str(tmp_path))
    first = subprocess.Popen([sys.executable, "-m", "nuqta", "--serve", "--port", port], stdout=subprocess.PIPE, text=True)
    try:
        assert port in first.stdout.readline()
        for _ in range(100):
            if launcher.ask(f"http://127.0.0.1:{port}/api/ping"):
                break
            time.sleep(0.1)
        opened = []
        monkeypatch.setattr(webbrowser, "open", opened.append)
        monkeypatch.setattr(sys, "argv", ["nuqta", "--port", port])
        launcher.main()
        assert opened == [f"http://127.0.0.1:{port}"]
    finally:
        first.terminate()
        first.wait(10)


@pytest.mark.parametrize("name", ["Sales #1", "50% off?", "سیلز رپورٹ", "a b & c"])
def test_downloads_work_with_any_table_name(client, name):
    id = client.post("/api/sample", json={"id": "staff"}).json()["tables"][0]["id"]
    client.post(f"/api/tables/{id}/rename", json={"name": name})
    out = client.post(f"/api/tables/{id}/export", json={"format": "csv"}).json()
    got = client.get(out["url"])
    assert got.status_code == 200 and len(got.content) == out["size"] and "#" not in out["url"] and " " not in out["url"]
