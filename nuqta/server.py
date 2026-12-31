"""The local web server behind the app window."""

from __future__ import annotations

import base64
import logging
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import Body, FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, analysis, charts, console, dashboard, database, exporters, loaders, ops, report, samples, sql
from .core import UserError, cell, kind_of, plural
from .ops.base import AGGS, KIND_OPS, OP_WORDS
from .workspace import Dataset, Workspace, change_summary, new_id

WEB = Path(__file__).parent / "web"
LOCAL = {"127.0.0.1", "localhost", "::1", "[::1]"}
log = logging.getLogger("nuqta")
Json = dict[str, Any]


def create_app(workspace: Workspace | None = None, public: bool = False, desktop: bool = False) -> FastAPI:
    ws = workspace or Workspace()
    app = FastAPI(title="Nuqta", docs_url=None, redoc_url=None, openapi_url=None)
    outbox = Path(tempfile.mkdtemp(prefix="nuqta-"))
    app.state.workspace = ws

    # The app can run code and read files, so other websites must not be able to reach it.
    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = re.sub(r":\d+$", "", request.headers.get("host", ""))
        if not public and host not in LOCAL:
            return JSONResponse({"error": "Nuqta only answers on this computer."}, 403)
        if request.url.path.startswith("/api") and request.method not in ("GET", "HEAD") and request.headers.get("x-nuqta") != "1":
            return JSONResponse({"error": "This request did not come from the app."}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if request.url.path.startswith("/assets/") else "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(UserError)
    async def user_error(_: Request, e: UserError):
        return JSONResponse({"error": str(e)}, 400)

    @app.exception_handler(Exception)
    async def crash(_: Request, e: Exception):
        log.exception("Unexpected error", exc_info=e)
        return JSONResponse({"error": f"Something unexpected went wrong. Your data was not changed. ({type(e).__name__}: {str(e)[:200]})"}, 500)

    def deliver(name: str, write) -> Json:
        """Write a file for the user and hand back a link that downloads it."""
        for old in outbox.iterdir():
            if time.time() - old.stat().st_mtime > 3600:
                shutil.rmtree(old, ignore_errors=True)
        folder = outbox / new_id()
        folder.mkdir()
        write(folder / name)
        return {"url": f"/api/files/{folder.name}/{quote(name)}", "name": name, "size": (folder / name).stat().st_size}

    def brief(d: Dataset) -> Json:
        return {"id": d.id, "name": d.name, "var": d.var, "origin": d.source.origin}

    # ------------------------------------------------------------------ start

    @app.get("/api/ping")
    def ping():
        return {"app": "nuqta"}

    @app.post("/api/front")
    def front():
        """Started a second time: bring the open window forward."""
        window = getattr(app.state, "window", None)
        if window is None:
            return {"shown": False}
        window.restore()
        window.show()
        return {"shown": True}

    @app.get("/api/boot")
    def boot():
        return {"version": __version__, "desktop": desktop, "ops": ops.catalog(), **charts.catalog(), "studies": analysis.catalog(), "samples": samples.catalog(), "kpis": report.KPI, "conditions": {"kinds": KIND_OPS, "words": OP_WORDS}, "aggs": [list(a) for a in AGGS],
                "formats": [{"id": k, "name": n, "ext": e} for k, (n, e) in exporters.FORMATS.items()], "accept": loaders.ALL_EXT, "tables": [brief(d) for d in ws.items.values()], "board": ws.board}

    # ------------------------------------------------------------------- open

    def opened(ds: Dataset) -> Json:
        return {"tables": [brief(ds)], "notes": ds.notes}

    def open_path(path: Path, choices: list[str] | None = None, options: Json | None = None) -> Json:
        """Open a saved upload, or ask which sheet or table to use when there are several."""
        try:
            info = loaders.inspect(path)
        except UserError:
            shutil.rmtree(path.parent, ignore_errors=True)
            raise
        if len(info["choices"]) > 1 and not choices:
            return {"choose": {"token": ws.rel(path), "name": path.name, **info}}
        picks = choices or info["choices"] or [None]
        out, notes = [], []
        for pick in picks:
            if pick is not None and pick not in info["choices"]:
                raise UserError(f"“{pick}” is not in this file.")
            folder = ws.folder_for_upload()  # every table owns its file, so closing one never breaks another
            try:
                if info["kind"] == "zip":
                    target = folder / Path(pick).name
                    with zipfile.ZipFile(path) as z, z.open(pick) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    ds = ws.add_file(target, options)
                else:
                    target = folder / path.name
                    shutil.copyfile(path, target)
                    ds = ws.add_file(target, {**(options or {}), **({"choice": pick, "_all": info["choices"]} if pick is not None else {})})
            except UserError:
                shutil.rmtree(folder, ignore_errors=True)
                raise
            out.append(brief(ds))
            notes += ds.notes
        shutil.rmtree(path.parent, ignore_errors=True)
        return {"tables": out, "notes": notes}

    @app.post("/api/upload")
    def upload(file: UploadFile = File(...)):
        name = exporters.safe_name(Path((file.filename or "data.csv").replace("\\", "/")).name)
        if name.lower().endswith(".nuqta"):
            folder = outbox / new_id()
            folder.mkdir()
            with open(folder / name, "wb") as f:
                shutil.copyfileobj(file.file, f)
            if not ws.made_here(folder / name):
                return {"trust": {"token": folder.name, "name": name}}
            return take_project(folder)
        path = ws.folder_for_upload() / name
        with open(path, "wb") as f:
            shutil.copyfileobj(file.file, f, 1 << 20)
        return open_path(path)

    def take_project(folder: Path) -> Json:
        try:
            ws.import_project(next(folder.iterdir()))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return {"project": True, "tables": [brief(d) for d in ws.items.values()], "board": ws.board, "notes": []}

    @app.post("/api/open_project")
    def open_project(body: Json = Body(...)):
        """Open a project from another computer, after the user said they trust it."""
        folder = outbox / re.sub(r"\W", "", str(body.get("token") or "-"))
        if not folder.is_dir() or folder == outbox:
            raise UserError("The project file is no longer here. Open it again.")
        return take_project(folder)

    @app.post("/api/open")
    def open_choice(body: Json = Body(...)):
        path = ws.path(str(body.get("token") or "")).resolve()
        if (ws.folder / "files").resolve() not in path.parents or not path.is_file():
            raise UserError("The file is no longer here. Open it again.")
        return open_path(path, body.get("choices") or None)

    @app.post("/api/paste")
    def paste(body: Json = Body(...)):
        return open_path(loaders.text_to_file(str(body.get("text") or ""), ws.folder_for_upload(), exporters.safe_name(body.get("name") or "Pasted data")))

    @app.post("/api/url")
    def from_url(body: Json = Body(...)):
        return open_path(loaders.fetch_url(str(body.get("url") or ""), ws.folder_for_upload()))

    @app.post("/api/sample")
    def open_sample(body: Json = Body(...)):
        key = body.get("id")
        if key not in samples.SAMPLES:
            raise UserError("This sample does not exist.")
        return opened(ws.add_file(samples.write(key, ws.folder_for_upload()), origin="sample", name=samples.SAMPLES[key]["name"]))

    @app.post("/api/db/tables")
    def db_tables(body: Json = Body(...)):
        return {"tables": database.tables(body)}

    @app.post("/api/db/import")
    def db_import(body: Json = Body(...)):
        return opened(ws.add_frame(database.fetch(body), body.get("name") or body.get("table") or "Query result"))

    # ------------------------------------------------------------------ tables

    @app.get("/api/tables/{id}")
    def meta(id: str):
        return ws.get(id).meta()

    @app.delete("/api/tables/{id}")
    def close(id: str):
        ws.close(id)
        return {"board": ws.board}

    @app.post("/api/tables/{id}/rename")
    def rename(id: str, body: Json = Body(...)):
        return ws.rename(id, str(body.get("name") or "")).meta()

    @app.post("/api/tables/{id}/source")
    def source(id: str, body: Json = Body(...)):
        """The top of the original file, and how it would be read with these settings."""
        ds = ws.get(id)
        if ds.source.origin != "file":
            raise UserError("This table was not read from a file.")
        return loaders.first_rows(ws.path(ds.source.file), {**ds.source.options, **(body.get("options") or {})})

    @app.post("/api/tables/{id}/reload")
    def reload(id: str, body: Json = Body(...)):
        """Read the original file again with other settings, then run the same steps."""
        ds = ws.get(id)
        with ws.lock:
            options = {k: v for k, v in {**ds.source.options, **(body.get("options") or {})}.items() if v not in (None, "")}
            df, code, notes = loaders.load(ws.path(ds.source.file), options, ds.source.shown)
            recipe = [{"op": s.op, "params": s.params, "title": s.title} for s in ds.steps[: ds.cursor]]
            ds.source.options, ds.load_code, ds.notes, ds.states, ds.steps, ds.cursor = options, code, notes, [df], [], 0
            ds._touch()
            done = ds.replay(recipe)
        return {"table": ds.meta(), **done}

    @app.post("/api/tables/{id}/rows")
    def rows(id: str, body: Json = Body(...)):
        ds = ws.get(id)
        with ws.lock:
            df, version, info = ds.df, ds.version, {c["name"]: c for c in ds.profile()}
            index = ds.view(body.get("sort") or [], str(body.get("search") or ""), body.get("filters") or [], body.get("match") or "all")
        start, count = max(0, int(body.get("offset") or 0)), min(500, int(body.get("limit") or 100))
        at = index[start : start + count]
        part = df.loc[at]
        cols = []
        for i, name in enumerate(df.columns):
            values = [cell(v) for v in part.iloc[:, i].tolist()]
            if info[name].get("date_only"):
                values = [v[:10] if isinstance(v, str) else v for v in values]
            cols.append(values)
        return {"version": version, "total": len(index), "offset": start, "positions": [int(i) for i in at], "rows": [list(r) for r in zip(*cols)] if len(at) else []}

    @app.post("/api/tables/{id}/values")
    def values(id: str, body: Json = Body(...)):
        df = ws.get(id).df
        c = body.get("column")
        if c not in df.columns:
            raise UserError("This column no longer exists.")
        s = df[c].dropna()
        s = s.dt.strftime("%Y-%m-%d") if kind_of(s) == "date" else s.astype(str)
        if body.get("search"):
            s = s[s.str.contains(str(body["search"]), case=False, regex=False)]
        n = s.value_counts()
        return {"values": [{"value": str(k), "count": int(v)} for k, v in n.head(200).items()], "total": len(n)}

    @app.get("/api/tables/{id}/health")
    def health(id: str):
        return ws.get(id).health()

    @app.post("/api/tables/{id}/similar")
    def similar(id: str, body: Json = Body(...)):
        from .profile import similar_values

        df = ws.get(id).df
        if body.get("column") not in df.columns:
            return {"pairs": []}
        return {"pairs": similar_values(df[body["column"]])}

    # ------------------------------------------------------------------- steps

    @app.post("/api/tables/{id}/preview")
    def preview(id: str, body: Json = Body(...)):
        ds = ws.get(id)
        with ws.lock:
            before = ds.df
            after, code = ds.compute(body["op"], body.get("params") or {})
        return {"code": code, "title": ops.title_for(body["op"], body.get("params") or {}), **change_summary(before, after)}

    @app.post("/api/tables/{id}/apply")
    def apply(id: str, body: Json = Body(...)):
        ds = ws.get(id)
        before = (len(ds.df), ds.df.shape[1])
        if body.get("as_new"):
            after, _ = ds.compute(body["op"], body.get("params") or {})
            new = ws.add_frame(after, str(body["as_new"]))
            return {"created": brief(new), "say": f"Saved as {new.name}, with {plural(len(after), 'row')}"}
        step = ds.apply(body["op"], body.get("params") or {})
        gone = before[0] - step.rows
        extra = f", {plural(abs(gone), 'row')} {'removed' if gone > 0 else 'added'}" if gone else ""
        return {"table": ds.meta(), "say": step.title + extra}

    @app.post("/api/tables/{id}/fix_next")
    def fix_next(id: str, body: Json = Body(...)):
        """Apply the next problem fix that never needs a decision. The UI calls this until none are left."""
        ds, done = ws.get(id), set(body.get("done") or [])
        with ws.lock:
            for issue in [i for i in ds.health()["issues"] if i["safe"] and i["id"] not in done]:
                try:
                    step = ds.apply(issue["fix"]["op"], issue["fix"]["params"])
                    left = [i for i in ds.health()["issues"] if i["safe"] and i["id"] not in done | {issue["id"]}]
                    return {"id": issue["id"], "title": step.title, "left": len(left)}
                except UserError:
                    done.add(issue["id"])
        return {"id": None, "title": None, "left": 0}

    @app.post("/api/tables/{id}/goto")
    def goto(id: str, body: Json = Body(...)):
        ds = ws.get(id)
        ds.goto(int(body.get("cursor", 0)))
        return {"table": ds.meta()}

    @app.delete("/api/tables/{id}/steps/{step}")
    def remove_step(id: str, step: str):
        ds = ws.get(id)
        ds.remove_step(step)
        return {"table": ds.meta()}

    @app.post("/api/tables/{id}/replay")
    def replay(id: str, body: Json = Body(...)):
        recipe = body.get("recipe") or {}
        if recipe.get("nuqta") != "recipe" or not isinstance(recipe.get("steps"), list):
            raise UserError("This is not a Nuqta recipe file.")
        python = [str((s.get("params") or {}).get("code") or "") for s in recipe["steps"] if isinstance(s, dict) and s.get("op") == "python"]
        if python and not body.get("trust"):
            return {"trust": python}
        ds = ws.get(id)
        done = ds.replay(recipe["steps"])
        return {"table": ds.meta(), **done}

    # ------------------------------------------------------------------ charts

    @app.post("/api/tables/{id}/chart")
    def chart(id: str, body: Json = Body(...)):
        df = ws.get(id).df
        kind, p = body.get("type") or "bar", body.get("params") or {}
        code = charts.build(kind, p, df)
        png = charts.draw(code, df, ws.plot_lock, dpi=min(200, int(body.get("dpi") or 144)))
        return {"image": base64.b64encode(png).decode(), "code": "import matplotlib.pyplot as plt\nimport numpy as np\nimport pandas as pd\nimport seaborn as sns\n\n" + code + "\nplt.show()", "title": charts.title_of(kind, p, df)}

    @app.post("/api/tables/{id}/chart/export")
    def chart_export(id: str, body: Json = Body(...)):
        df, fmt = ws.get(id).df, body.get("format") or "png"
        if fmt not in ("png", "svg", "pdf", "jpg"):
            raise UserError("Choose PNG, JPG, SVG or PDF.")
        kind, p = body.get("type") or "bar", body.get("params") or {}
        data = charts.draw(charts.build(kind, p, df), df, ws.plot_lock, fmt, 300)
        return deliver(f"{exporters.safe_name(charts.title_of(kind, p, df))}.{fmt}", lambda path: path.write_bytes(data))

    @app.get("/api/tables/{id}/suggest")
    def suggest(id: str):
        return {"charts": charts.suggest(ws.get(id).df)}

    # ---------------------------------------------------------------- analysis

    @app.post("/api/tables/{id}/study")
    def run_study(id: str, body: Json = Body(...)):
        df = ws.get(id).df
        out = analysis.run(str(body.get("id")), body.get("params") or {}, df)
        images = []
        plot = out.pop("figure", None)
        if plot:
            style = charts.style_code({}) + f"\ncolors = {charts.PALETTES['ajrak']!r}\n"
            images.append(base64.b64encode(charts.draw("\n".join([style, out["code"], plot]), df, ws.plot_lock)).decode())
            out["code"] += "\n\n" + style + plot
        for c in out.pop("charts", []):
            try:
                images.append(base64.b64encode(charts.draw(charts.build(c["type"], c["params"], df), df, ws.plot_lock)).decode())
                out.setdefault("chart", c)
            except UserError:
                continue
        return {**out, "images": images}

    # --------------------------------------------------------------------- sql

    @app.post("/api/sql")
    def run_sql(body: Json = Body(...)):
        query = str(body.get("query") or "")
        target = sql.write_target(query)
        if target:
            ds = ws.by_var(target)
            if not ds:
                raise UserError(f"There is no open table called “{target}”.")
            step = ds.load().apply("sql", {"query": query})
            return {"changed": ds.id, "table": ds.meta(), "say": f"{ds.name} was updated and now has {plural(step.rows, 'row')}"}
        out = sql.run(query, ws.frames(query))
        out.pop("frame")
        return out

    @app.post("/api/sql/save")
    def save_sql(body: Json = Body(...)):
        query = str(body.get("query") or "")
        if sql.write_target(query):
            raise UserError("Only a SELECT can be saved as a table.")
        return opened(ws.add_frame(sql.run(query, ws.frames(query), 1)["frame"], str(body.get("name") or "Query result")))

    @app.post("/api/sql/export")
    def export_sql(body: Json = Body(...)):
        frame = sql.run(str(body.get("query") or ""), ws.frames(str(body.get("query") or "")), 1)["frame"]
        fmt = "xlsx" if body.get("format") == "xlsx" else "csv"
        return deliver(f"query result.{fmt}", lambda path: exporters.write(frame, fmt, path, "result"))

    # ------------------------------------------------------------------ python

    @app.post("/api/tables/{id}/python")
    def run_python(id: str, body: Json = Body(...)):
        ds, code = ws.get(id), str(body.get("code") or "")
        if not code.strip():
            raise UserError("Write some code first.")
        others = {k: v for k, v in ws.frames(code).items() if k != ds.var}
        return console.run(code, ds.df, others, id, ws.plot_lock, ds.var)

    @app.post("/api/tables/{id}/python/stop")
    def stop_python(id: str):
        return {"stopped": console.stop(id)}

    # ------------------------------------------------------------------- board

    @app.put("/api/board")
    def set_board(body: Json = Body(...)):
        items = [b for b in body.get("items") or [] if b.get("kind") in ("chart", "kpi") and b.get("dataset") in ws.items]
        ws.board = [{**b, "id": b.get("id") or new_id()} for b in items]
        ws.save()
        return {"board": ws.board}

    @app.post("/api/tables/{id}/kpi")
    def kpi(id: str, body: Json = Body(...)):
        return report.kpi(ws.get(id).df, body.get("params") or {})

    # -------------------------------------------------------------------- save

    @app.post("/api/tables/{id}/export")
    def export(id: str, body: Json = Body(...)):
        ds, fmt = ws.get(id), body.get("format") or "csv"
        name = exporters.safe_name(ds.name)
        if fmt == "py":
            return deliver(f"{ds.var}.py", lambda p: p.write_text(exporters.script_text(ws, ds), encoding="utf-8"))
        if fmt == "ipynb":
            return deliver(f"{ds.var}.ipynb", lambda p: p.write_text(exporters.notebook(ws, ds), encoding="utf-8"))
        if fmt == "recipe":
            return deliver(f"{ds.var}.recipe.json", lambda p: p.write_text(exporters.recipe(ds), encoding="utf-8"))
        if fmt == "report":
            return deliver(f"{name} report.html", lambda p: p.write_text(report.data_report(ws, ds), encoding="utf-8"))
        if fmt not in exporters.FORMATS:
            raise UserError("This format is not supported.")
        return deliver(name + exporters.FORMATS[fmt][1], lambda p: exporters.write(ds.df, fmt, p, ds.var))

    @app.get("/api/tables/{id}/script")
    def script(id: str):
        return {"code": exporters.script_text(ws, ws.get(id))}

    @app.post("/api/export_all")
    def export_all():
        if not ws.items:
            raise UserError("There are no tables to save.")
        return deliver("All tables.xlsx", lambda p: exporters.write_xlsx({d.name: d.load().df for d in ws.items.values()}, p))

    @app.post("/api/project")
    def save_project():
        if not ws.items:
            raise UserError("Open some data before saving a project.")
        first = exporters.safe_name(next(iter(ws.items.values())).name)
        return deliver(f"{first}.nuqta", ws.export_project)

    @app.post("/api/board/export")
    def export_board(body: Json = Body(...)):
        title = str(body.get("title") or "Dashboard")
        return deliver(f"{exporters.safe_name(title)}.html", lambda p: p.write_text(report.board_report(ws, title), encoding="utf-8"))

    @app.post("/api/board/export/xlsx")
    def export_board_xlsx(body: Json = Body(...)):
        title = str(body.get("title") or "Dashboard")
        return deliver(f"{exporters.safe_name(title)}.xlsx", lambda p: dashboard.export_dashboard(ws, p, title))

    @app.get("/api/files/{folder}/{name}")
    def files(folder: str, name: str):
        path = (outbox / folder / name).resolve()
        if outbox.resolve() not in path.parents or not path.is_file():
            raise UserError("This download has expired. Save the file again.")
        return FileResponse(path, filename=name)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"])
    def unknown(rest: str):
        return JSONResponse({"error": "This part of the app does not exist. Restart Nuqta to finish updating it."}, 404)

    # --------------------------------------------------------------------- web

    if (WEB / "index.html").exists():
        app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    else:

        @app.get("/")
        def missing():
            return HTMLResponse("<h1>The interface has not been built</h1><p>Run <code>npm install && npm run build</code> inside <code>frontend</code>.</p>", 503)

    return app

