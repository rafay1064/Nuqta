"""Open tables, their step history (undo, redo, replay) and saving between sessions."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import threading
import time
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from . import loaders, ops
from .core import UserError, cell, explain, identifier, is_dateonly, kind_of, run_code, tidy
from .profile import health, profile
from .sql import used_tables

BUDGET = 1_500_000_000  # bytes of undo history kept in memory; older states are rebuilt from the steps


def home() -> Path:
    path = Path(os.environ.get("NUQTA_HOME") or Path.home() / ".nuqta")
    (path / "files").mkdir(parents=True, exist_ok=True)
    return path


def new_id() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class Step:
    op: str
    params: dict[str, Any]
    title: str
    code: str
    rows: int
    cols: int
    id: str = field(default_factory=new_id)
    at: float = field(default_factory=time.time)
    # Other tables this step read, and the step they were at ("" is the original file).
    # Replaying uses the same state, so later edits to those tables change nothing here.
    uses: dict[str, str] = field(default_factory=dict)


@dataclass
class Source:
    file: str  # path inside the workspace folder
    shown: str  # the name written in exported code
    options: dict[str, Any] = field(default_factory=dict)
    origin: str = "file"  # file, table (made in the app) or sample


class Dataset:
    def __init__(self, ws: "Workspace", name: str, var: str, source: Source, id: str | None = None):
        self.ws, self.name, self.var, self.source = ws, name, var, source
        self.id = id or new_id()
        self.steps: list[Step] = []
        self.cursor = 0
        self.states: list[pd.DataFrame | None] = []
        self.load_code = ""
        self.notes: list[str] = []
        self.version = 0
        self.lock = ws.lock
        self._building = False
        self._profile: tuple[int, Any] | None = None
        self._health: tuple[int, Any] | None = None
        self._views: dict[str, Any] = {}

    # -- data ---------------------------------------------------------------

    def load(self) -> "Dataset":
        with self.lock:
            if not self.states:
                df, self.load_code, self.notes = loaders.load(self.ws.path(self.source.file), self.source.options, self.source.shown)
                self.states = [df] + [None] * len(self.steps)
            return self

    @property
    def df(self) -> pd.DataFrame:
        return self.state(self.cursor)

    def state(self, i: int) -> pd.DataFrame:
        """The table after step `i`, rebuilt from the nearest kept state if needed."""
        with self.lock:
            self.load()
            if self.states[i] is None:
                if self._building:
                    raise UserError(f"“{self.name}” depends on itself through another table, so it cannot be rebuilt.")
                self._building = True
                try:
                    j = max(k for k in range(i) if self.states[k] is not None)
                    for k in range(j, i):
                        s = self.steps[k]
                        ns = run_code(s.code, self.states[k], self._others(s.op, s.params, s.code, s.uses))
                        self.states[k + 1] = tidy(ns["df"])[0]
                finally:
                    self._building = False
            return self.states[i]  # type: ignore[return-value]

    def step_index(self, step_id: str) -> int | None:
        """Position of the state right after a step."""
        return 0 if step_id == "" else next((k + 1 for k, s in enumerate(self.steps) if s.id == step_id), None)

    def _others(self, op: str, params: dict[str, Any], code: str = "", uses: dict[str, str] | None = None) -> dict[str, pd.DataFrame]:
        """The other tables an action reads, at the moment it read them."""
        out = {}
        for d in [d for d in self.ws.items.values() if d is not self]:
            if mentions(op, params, code, [d.var]):
                i = d.step_index(uses[d.var]) if uses and d.var in uses else None
                out[d.var] = d.state(d.cursor if i is None else i)
        return out

    def _touch(self) -> None:
        self.version += 1
        self._views.clear()
        sizes = [0 if s is None else int(s.memory_usage(deep=False).sum()) for s in self.states]
        for i in range(1, len(sizes)):
            if sum(sizes) <= BUDGET:
                break
            if i != self.cursor:
                self.states[i], sizes[i] = None, 0
        self.ws.save()

    # -- steps --------------------------------------------------------------

    def compute(self, op: str, params: dict[str, Any], df: pd.DataFrame | None = None, uses: dict[str, str] | None = None) -> tuple[pd.DataFrame, str]:
        """Build the code for an action, run it, and return the new table with that code."""
        base = self.df if df is None else df
        others = self._others(op, params, str(params.get("code") or ""), uses)
        try:
            code = ops.build(op, {**params, "_self": self.var}, base, others)
            out, extra = tidy(run_code(code, base, others).get("df"))
        except UserError:
            raise
        except Exception as e:
            raise UserError(explain(e)) from e
        return out, code + (f"\n{extra}" if extra else "")

    def apply(self, op: str, params: dict[str, Any]) -> Step:
        with self.lock:
            out, code = self.compute(op, params)
            step = Step(op, params, ops.title_for(op, params), code, *out.shape)
            for d in self.ws.items.values():
                if d is not self and mentions(op, params, code, [d.var]):
                    step.uses[d.var] = d.steps[d.cursor - 1].id if d.cursor else ""
            self.steps = self.steps[: self.cursor] + [step]
            self.states = self.states[: self.cursor + 1] + [out]
            self.cursor += 1
            self._touch()
            return step

    def goto(self, i: int) -> None:
        with self.lock:
            self.load()
            if not 0 <= i <= len(self.steps):
                raise UserError("There is nothing more to undo or redo.")
            self.state(i)
            self.cursor = i
            self._touch()

    def remove_step(self, id: str) -> None:
        """Take one step out of the middle and replay everything after it."""
        with self.lock:
            i = next((k for k, s in enumerate(self.steps) if s.id == id), None)
            if i is None:
                raise UserError("This step is no longer in the history.")
            rest, state, done, states = self.steps[i + 1 :], self.state(i), self.steps[:i], self.states[: i + 1]
            for s in rest:
                try:
                    state, code = self.compute(s.op, s.params, state, s.uses)
                except UserError as e:
                    raise UserError(f"This step cannot be removed, because “{s.title}” depends on it. ({e})") from None
                done.append(Step(s.op, s.params, s.title, code, *state.shape, id=s.id, at=s.at, uses=s.uses))
                states.append(state)
            was = self.cursor
            self.steps, self.states = done, states
            self.cursor = min(was - 1 if was > i else was, len(done))
            self.state(self.cursor)
            self._touch()

    def replay(self, recipe: list[dict[str, Any]]) -> dict[str, Any]:
        """Run saved steps on this table. Steps that do not fit are skipped and reported."""
        done, skipped = 0, []
        with self.lock:
            for s in recipe:
                if s.get("op") not in ops.OPS:
                    skipped.append({"title": str(s.get("title") or s.get("op")), "reason": "This action is not known."})
                    continue
                try:
                    self.apply(s["op"], dict(s.get("params") or {}))
                    done += 1
                except UserError as e:
                    skipped.append({"title": ops.title_for(s["op"], s.get("params") or {}), "reason": str(e)})
        return {"done": done, "skipped": skipped}

    # -- views --------------------------------------------------------------

    def profile(self) -> list[dict[str, Any]]:
        with self.lock:
            if not self._profile or self._profile[0] != self.version:
                self._profile = (self.version, profile(self.df))
            return self._profile[1]

    def health(self) -> dict[str, Any]:
        with self.lock:
            if not self._health or self._health[0] != self.version:
                self._health = (self.version, health(self.df, self.profile()))
            return self._health[1]

    def view(self, sort: list[dict[str, Any]], search: str, filters: list[dict[str, Any]], match: str) -> pd.Index:
        """Row positions after the on-screen sort, search and filter. The data itself is not changed."""
        key = json.dumps([sort, search, filters, match], sort_keys=True, default=str)
        with self.lock:
            if key in self._views:
                return self._views[key]
            df = self.df
            if filters:
                from .ops.base import mask

                try:
                    df = df[run_code(f"m = {mask(filters, df, match)}", df)["m"]]
                except UserError:
                    raise
                except Exception as e:
                    raise UserError(explain(e)) from None
            if search:
                hit = pd.Series(False, index=df.index)
                for c in df.columns:
                    s = df[c]
                    hit |= (s.dt.strftime("%Y-%m-%d %H:%M:%S") if kind_of(s) == "date" else s.astype(str)).str.contains(search, case=False, regex=False, na=False)
                df = df[hit]
            sort = [s for s in sort or [] if s.get("column") in df.columns]
            if sort:
                try:
                    df = df.sort_values([s["column"] for s in sort], ascending=[not s.get("desc") for s in sort], kind="stable")
                except TypeError:
                    df = df.sort_values([s["column"] for s in sort], ascending=[not s.get("desc") for s in sort], kind="stable", key=lambda x: x.astype(str))
            if len(self._views) > 12:
                self._views.clear()
            self._views[key] = df.index
            return df.index

    def meta(self) -> dict[str, Any]:
        df = self.df
        return {"id": self.id, "name": self.name, "var": self.var, "rows": len(df), "cols": df.shape[1], "version": self.version, "columns": self.profile(),
                "steps": [{**asdict(s)} for s in self.steps], "cursor": self.cursor, "memory": int(df.memory_usage(deep=False).sum()),
                "source": {"shown": self.source.shown, "origin": self.source.origin, "options": self.source.options}, "load_code": self.load_code, "notes": self.notes}


class Workspace:
    def __init__(self, folder: Path | None = None):
        self.folder = folder or home()
        (self.folder / "files").mkdir(parents=True, exist_ok=True)
        self.items: dict[str, Dataset] = {}
        self.board: list[dict[str, Any]] = []
        self.lock = threading.RLock()
        self.plot_lock = threading.Lock()
        self.restore()

    # -- lookup -------------------------------------------------------------

    def path(self, file: str) -> Path:
        return self.folder / "files" / file

    def get(self, id: str) -> Dataset:
        ds = self.items.get(id)
        if not ds:
            raise UserError("This table is no longer open.")
        return ds.load()

    def by_var(self, var: str) -> Dataset | None:
        return next((d for d in self.items.values() if d.var == var), None)

    def frames(self, text: str) -> dict[str, pd.DataFrame]:
        """Open tables that a query or script names."""
        return {d.var: d.load().df for d in list(self.items.values()) if used_tables(text, [d.var]) or re.search(rf"\b{re.escape(d.var)}\b", text)}

    # -- add / remove -------------------------------------------------------

    def folder_for_upload(self) -> Path:
        path = self.folder / "files" / new_id()
        path.mkdir(parents=True)
        return path

    def rel(self, path: Path) -> str:
        return str(path.relative_to(self.folder / "files")).replace(os.sep, "/")

    def add_file(self, path: Path, options: dict[str, Any] | None = None, origin: str = "file", name: str | None = None) -> Dataset:
        options = options or {}
        title = name or Path(path.name).stem.removesuffix(".csv")
        if options.get("choice") and not name and len(options.get("_all") or []) > 1:
            title = str(options["choice"]) if loaders.ext_of(path) in loaders.SQLITE_EXT | {".duckdb"} else f"{title} · {options['choice']}"
        options = {k: v for k, v in options.items() if k != "_all"}
        with self.lock:
            taken, base, n = {d.name.lower() for d in self.items.values()}, title, 2
            while title.lower() in taken:
                title, n = f"{base} {n}", n + 1
            ds = Dataset(self, title, identifier(title, [d.var for d in self.items.values()]), Source(self.rel(path), path.name, options, origin))
            ds.load()
            self.items[ds.id] = ds
            self.save()
            return ds

    def add_frame(self, df: pd.DataFrame, name: str) -> Dataset:
        """Turn a result (SQL, grouped table, analysis) into a table of its own."""
        if df.shape[1] == 0:
            raise UserError("The result has no columns, so there is nothing to save.")
        df, _ = tidy(df)
        folder = self.folder_for_upload()
        path = folder / f"{identifier(name)}.parquet"
        loaders.store_frame(df, path)
        return self.add_file(path, origin="table", name=name.strip() or "Result")

    def close(self, id: str) -> None:
        with self.lock:
            ds = self.items.pop(id, None)
            if ds:
                self.board = [b for b in self.board if b.get("dataset") != id]
                shutil.rmtree(self.path(ds.source.file).parent, ignore_errors=True)
            self.save()

    def rename(self, id: str, name: str) -> Dataset:
        ds = self.get(id)
        name = name.strip()
        if not name:
            raise UserError("Type a name.")
        with self.lock:
            ds.name = name
            # Queries and joins refer to a table by its variable name, so keep it once something does.
            used = any(ds.var in s.uses for d in self.items.values() for s in d.steps) or any(s.op == "sql" for s in ds.steps)
            if not used:
                ds.var = identifier(name, [d.var for d in self.items.values() if d is not ds])
            self.save()
        return ds

    # -- persistence --------------------------------------------------------

    def save(self) -> None:
        with self.lock:
            data = {"format": 1, "board": self.board, "tables": [
                {"id": d.id, "name": d.name, "var": d.var, "source": asdict(d.source), "cursor": d.cursor, "steps": [asdict(s) for s in d.steps]} for d in self.items.values()]}
            tmp = self.folder / "workspace.tmp"
            tmp.write_text(json.dumps(data, default=str), encoding="utf-8")
            tmp.replace(self.folder / "workspace.json")

    def restore(self) -> None:
        path = self.folder / "workspace.json"
        if not path.exists():
            return
        try:
            self._take(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, KeyError, TypeError):
            path.replace(self.folder / "workspace.broken.json")  # keep it for recovery, start fresh

    def _take(self, data: dict[str, Any]) -> None:
        self.items, self.board = {}, list(data.get("board") or [])
        for t in data["tables"]:
            if not self.path(t["source"]["file"]).exists():
                continue
            ds = Dataset(self, t["name"], t["var"], Source(**t["source"]), t["id"])
            ds.steps = [Step(**s) for s in t["steps"]]
            ds.cursor = min(int(t["cursor"]), len(ds.steps))
            self.items[ds.id] = ds

    def export_project(self, target: Path) -> None:
        self.save()
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(self.folder / "workspace.json", "workspace.json")
            z.writestr("made-by", self._seal((self.folder / "workspace.json").read_bytes()))
            for d in self.items.values():
                z.write(self.path(d.source.file), f"files/{d.source.file}")

    def _seal(self, data: bytes) -> str:
        """A signature only this computer can make. The steps in a project are code, so a file
        without it opens only after the user says they trust where it came from."""
        key = self.folder / "key"
        if not key.exists():
            key.write_bytes(secrets.token_bytes(32))
        return hmac.new(key.read_bytes(), data, hashlib.sha256).hexdigest()

    def made_here(self, source: Path) -> bool:
        try:
            with zipfile.ZipFile(source) as z:
                return hmac.compare_digest(z.read("made-by").decode("ascii", "replace"), self._seal(z.read("workspace.json")))
        except (zipfile.BadZipFile, KeyError):
            return False

    def import_project(self, source: Path) -> None:
        """Open a saved project in place of the current tables. The old workspace is kept as a backup."""
        try:
            with zipfile.ZipFile(source) as z, self.lock:
                data = json.loads(z.read("workspace.json"))
                inside = set(z.namelist())
                tables = [t for t in data["tables"] if f"files/{t['source']['file']}" in inside]
                if self.items:
                    self.export_project(self.folder / "before-last-open.nuqta")
                shutil.rmtree(self.folder / "files", ignore_errors=True)
                for t in tables:
                    path = self.path(t["source"]["file"]).resolve()
                    if (self.folder / "files").resolve() not in path.parents:
                        raise UserError("This project file has unsafe paths, so it was not opened.")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(z.read(f"files/{t['source']['file']}"))
                self._take({**data, "tables": tables})
                self.save()
        except (zipfile.BadZipFile, KeyError, ValueError, TypeError) as e:
            raise UserError("This is not a Nuqta project file.") from e

    # -- exported code ------------------------------------------------------

    def script(self, ds: Dataset, upto: int | None = None, seen: set[tuple[str, int]] | None = None) -> list[tuple[str, str]]:
        """(title, code) blocks that rebuild this table from its file, including the tables it uses."""
        seen = seen if seen is not None else set()
        ds.load()
        steps, first, own = ds.steps[: ds.cursor if upto is None else upto], [], [(f"Load {ds.name}", ds.load_code)]
        for s in steps:
            for var, step_id in s.uses.items():
                other = self.by_var(var)
                if not other:
                    continue
                i = other.step_index(step_id)
                i = other.cursor if i is None else i
                if (var, i) not in seen:
                    seen.add((var, i))
                    first += self.script(other, i, seen) + [(f"Keep {other.name} for later", f"{var} = df")]
            own.append((s.title, s.code))
        return first + own


def mentions(op: str, params: dict[str, Any], code: str, names: list[str]) -> list[str]:
    """Which other tables an action reads."""
    if op == "merge":
        return [n for n in names if n == params.get("other")]
    if op == "append":
        return [n for n in names if n in (params.get("others") or [])]
    if op == "sql":
        return used_tables(params.get("query") or "", names)
    if op == "python":
        return [n for n in names if re.search(rf"\b{re.escape(n)}\b", code)]
    return []


def change_summary(before: pd.DataFrame, after: pd.DataFrame, limit: int = 12) -> dict[str, Any]:
    """What an action would do: counts, plus a few rows with the changed cells marked."""
    b_cols, a_cols = list(before.columns), list(after.columns)
    added, removed = [c for c in a_cols if c not in b_cols], [c for c in b_cols if c not in a_cols]
    out: dict[str, Any] = {"rows": [len(before), len(after)], "cols": [len(b_cols), len(a_cols)], "missing": [int(before.isna().sum().sum()), int(after.isna().sum().sum())],
                           "added": added, "removed": removed, "retyped": [], "changed_cells": 0}
    changed: dict[str, pd.Series] = {}
    shared = [c for c in a_cols if c in b_cols]
    for c in shared:
        if str(before[c].dtype) != str(after[c].dtype):
            kinds = [kind_of(before[c]), kind_of(after[c])]
            if kinds[0] != kinds[1]:
                out["retyped"].append({"column": c, "from": kinds[0], "to": kinds[1]})
    same_rows = len(before) == len(after)
    if same_rows:
        for c in shared:
            a, b = before[c], after[c]
            if a is b:
                continue
            both = a.isna() & b.isna()
            try:
                diff = (a.isna() != b.isna()) | ~((a == b) | both) if str(a.dtype) == str(b.dtype) or kind_of(a) == kind_of(b) == "number" else (a.astype(object).astype(str) != b.astype(object).astype(str)) & ~both
                diff = diff.fillna(True).astype(bool)
            except (TypeError, ValueError):
                diff = a.astype(str) != b.astype(str)
            if diff.any():
                changed[c] = diff
        out["changed_cells"] = int(sum(int(m.sum()) for m in changed.values()))
    if changed:
        any_row = pd.concat(changed.values(), axis=1).any(axis=1)
        rows = list(after.index[any_row][:limit])
    else:
        rows = list(after.index[:limit])
    first = [c for c in a_cols if c in changed or c in added]
    context = [c for c in a_cols if c not in first]
    show = (context[:2] + first + context[2:])[:10] if first else a_cols[:10]
    show = [c for c in a_cols if c in show]
    part = after.loc[rows, show]
    dates = {c: is_dateonly(after[c]) for c in show if kind_of(after[c]) == "date"}

    def text(c: str, v: Any) -> Any:
        v = cell(v)
        return v[:10] if isinstance(v, str) and dates.get(c) else v

    grid = []
    for r in rows:
        line = []
        for c in show:
            item: dict[str, Any] = {"v": text(c, part.at[r, c])}
            if c in added:
                item["new"] = True
            elif c in changed and bool(changed[c].loc[r]):
                item["old"] = cell(before.at[r, c])
                item["hit"] = True
            line.append(item)
        grid.append(line)
    out["sample"] = {"columns": [{"name": c, "kind": kind_of(after[c]), "new": c in added} for c in show], "rows": grid, "row_numbers": [int(r) + 1 for r in rows]}
    out["hidden_cols"] = max(0, len(a_cols) - len(show))
    return out


__all__ = ["Workspace", "Dataset", "change_summary"]
