"""Open almost any tabular file and return a DataFrame plus the code that loads it."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import warnings
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as pt

from .core import UserError, plural, run_code, tidy

TEXT_EXT = {".csv", ".tsv", ".txt", ".dat", ".psv", ".tab", ".log"}
EXCEL_EXT = {".xlsx": "openpyxl", ".xlsm": "openpyxl", ".xltx": "openpyxl", ".xls": "xlrd", ".xlsb": "pyxlsb", ".ods": "odf"}
SQLITE_EXT = {".db", ".sqlite", ".sqlite3", ".db3"}
OTHER_EXT = SQLITE_EXT | {".json", ".jsonl", ".ndjson", ".geojson", ".parquet", ".pq", ".feather", ".arrow", ".orc", ".dta", ".sav", ".zsav", ".por", ".sas7bdat", ".xpt", ".xml", ".html", ".htm", ".duckdb", ".npy", ".zip"}
PACKED = {".gz", ".bz2", ".xz", ".zst"}
ALL_EXT = sorted(
    TEXT_EXT | set(EXCEL_EXT) | OTHER_EXT | PACKED
)


def ext_of(path: Path) -> str:
    e = path.suffix.lower()
    return Path(path.stem).suffix.lower() if e in PACKED else e


# -------------------------------------------------------------------- inspection


def _open_bytes(path: Path, size: int = 262_144) -> bytes:
    import bz2
    import gzip
    import lzma

    opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(path.suffix.lower(), open)
    with opener(path, "rb") as f:
        return f.read(size)


def guess_encoding(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    if raw[:3] == b"\xef\xbb\xbf":
        return "utf-8-sig"
    for enc in ("utf-8", "cp1252"):
        for cut in range(4):  # the sample may end in the middle of a character
            try:
                (raw[:-cut] if cut else raw).decode(enc)
                return enc
            except UnicodeDecodeError:
                if enc != "utf-8":
                    break
    return "latin-1"


def guess_delimiter(text: str) -> str:
    """Pick the separator that splits the lines most consistently."""
    lines = [ln for ln in text.splitlines() if ln.strip()][:60]
    if not lines:
        return ","
    best, best_score = ",", 0.0
    for d in (",", "\t", ";", "|"):
        try:
            widths = [len(r) for r in csv.reader(lines, delimiter=d)]
        except csv.Error:
            continue
        common = max(set(widths), key=widths.count)
        if common < 2:
            continue
        score = widths.count(common) / len(widths) * min(common, 50) ** 0.35
        if score > best_score:
            best, best_score = d, score
    return best


def _records(text: str, sep: str, most: int = 40) -> list[tuple[int, list[str]]]:
    """The first rows of a text file as (line it starts on, cells). Lines count from 0, blank ones included."""
    reader = csv.reader(text.splitlines(), delimiter=sep) if sep != " " else None
    out: list[tuple[int, list[str]]] = []
    if reader is None:
        return [(i, ln.split()) for i, ln in enumerate(text.splitlines()[:most])]
    start = 0
    try:
        for row in reader:
            out.append((start, [c.strip() for c in row]))
            start = reader.line_num
            if len(out) >= most:
                break
    except csv.Error:
        pass
    return out


NUMBER_LIKE = re.compile(r"[-+(]?[^\W\d_]{0,3}\.?\s*\d[\d.,/:\s-]*[%)]?")


def text_header_guess(text: str, sep: str) -> int:
    """How many lines come before the column names. Bank statements and reports often start with a title."""
    rows = _records(text, sep)
    width = max((sum(bool(c) for c in r) for _, r in rows), default=0)
    if width < 2:
        return 0
    for line, row in rows:
        filled = [c for c in row if c]
        if (len(filled) <= 1 and (width >= 3 or len(row) <= 1)) or len(filled) <= 0.4 * width:
            continue  # a title, a note or an empty line
        names = sum(not NUMBER_LIKE.fullmatch(c) for c in filled)
        return line if names >= 0.6 * len(filled) else 0
    return 0


def comma_decimals(text: str, sep: str) -> bool:
    """Are numbers written the European way, such as 1.234,50?"""
    if sep == ",":
        return False
    cells = [c for _, r in _records(text, sep, 300) for c in r]
    comma = sum(bool(re.fullmatch(r"[-+]?\d+,\d{1,2}|[-+]?\d{1,3}(\.\d{3})+,\d+", c)) for c in cells)
    point = sum(bool(re.fullmatch(r"[-+]?\d+\.\d{1,2}|[-+]?\d{1,3}(,\d{3})+\.\d+", c)) for c in cells)
    return comma > 0 and point == 0


def text_settings(path: Path, o: dict[str, Any]) -> dict[str, Any]:
    """How a text file will be read: what the user chose, and a guess for the rest."""
    raw = _open_bytes(path)
    enc = o.get("encoding") or guess_encoding(raw)
    text = raw.decode(enc, errors="replace")
    sep = o.get("delimiter") or guess_delimiter(text)
    if o.get("header_row"):
        skip = int(o["header_row"]) - 1
    elif o.get("skip_rows") is not None:
        skip = int(o["skip_rows"])
    else:
        skip = 0 if o.get("header") is False else text_header_guess(text, sep)
    return {"encoding": enc, "delimiter": sep, "skip": skip, "decimal": o.get("decimal") or ("," if comma_decimals(text, sep) else "."), "text": text}


def first_rows(path: Path, options: dict[str, Any], most: int = 12) -> dict[str, Any]:
    """The top of a file before any row is taken as headers, for the question "which row has the names?"."""
    ext, o = ext_of(path), dict(options)
    if ext in EXCEL_EXT:
        names = inspect(path)["choices"]
        sheet = o.get("choice") if o.get("choice") in names else names[0]
        probe = pd.read_excel(path, sheet_name=sheet, header=None, nrows=most, engine=EXCEL_EXT[ext])
        rows = [{"line": i + 1, "cells": ["" if pd.isna(v) else str(v) for v in r[:12]]} for i, r in enumerate(probe.to_numpy(dtype=object).tolist())]
        row = int(o["header_row"]) if o.get("header_row") else excel_header_guess(path, sheet) + 1
        return {"kind": "excel", "rows": rows, "settings": {"choice": sheet, "header": o.get("header") is not False, "header_row": row}, "choices": names}
    if ext in OTHER_EXT:
        return {"kind": "other", "rows": [], "settings": {}, "choices": []}
    s = text_settings(path, o)
    rows = [{"line": n + 1, "cells": r[:12]} for n, r in _records(s["text"], s["delimiter"], most) if any(r)]
    return {"kind": "text", "rows": rows, "settings": {**{k: s[k] for k in ("encoding", "delimiter", "decimal")}, "header": o.get("header") is not False, "header_row": s["skip"] + 1}, "choices": []}


def sqlite_tables(path: Path) -> list[str]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    except sqlite3.DatabaseError:
        raise UserError("This is not a SQLite database.") from None
    finally:
        con.close()
    return [r[0] for r in rows]


def excel_header_guess(path: Path, sheet: str) -> int:
    """Spreadsheets often start with a title. Find the row that looks like column names."""
    probe = pd.read_excel(path, sheet_name=sheet, header=None, nrows=15, engine=EXCEL_EXT[path.suffix.lower()])
    if probe.empty:
        return 0
    filled = probe.notna().sum(axis=1)
    width = int(filled.max())
    for i in range(len(probe)):
        row = probe.iloc[i].dropna()
        if len(row) >= max(1, 0.7 * width) and sum(isinstance(v, str) for v in row) >= 0.6 * len(row):
            return i
    return 0


def inspect(path: Path) -> dict[str, Any]:
    """What is inside the file, and does the user have to choose a sheet or table?"""
    ext = ext_of(path)
    if ext in EXCEL_EXT:
        try:
            with pd.ExcelFile(path, engine=EXCEL_EXT[ext]) as book:
                names = [str(n) for n in book.sheet_names]
        except (ValueError, zipfile.BadZipFile, KeyError, OSError) as e:
            raise UserError(f"This spreadsheet could not be opened. It may be damaged or password protected. ({e})") from None
        return {"kind": "excel", "label": "sheet", "choices": names}
    if ext in SQLITE_EXT:
        names = sqlite_tables(path)
        if not names:
            raise UserError("This database has no tables.")
        return {"kind": "sqlite", "label": "table", "choices": names}
    if ext == ".duckdb":
        import duckdb

        with duckdb.connect(str(path), read_only=True) as con:
            names = [r[0] for r in con.execute("SELECT table_name FROM information_schema.tables ORDER BY 1").fetchall()]
        if not names:
            raise UserError("This database has no tables.")
        return {"kind": "duckdb", "label": "table", "choices": names}
    if ext in {".html", ".htm"}:
        try:
            tables = pd.read_html(path)
        except ValueError:
            raise UserError("There are no tables on this page.") from None
        names = [f"Table {i + 1} ({len(t):,} × {t.shape[1]})" for i, t in enumerate(tables)]
        return {"kind": "html", "label": "table", "choices": names}
    if ext == ".zip":
        try:
            with zipfile.ZipFile(path) as z:
                names = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n and Path(n).suffix.lower() in ALL_EXT and not n.lower().endswith(".zip")]
        except zipfile.BadZipFile:
            raise UserError("This zip file is damaged and cannot be opened.") from None
        if not names:
            raise UserError("This zip has no data files that can be opened.")
        return {"kind": "zip", "label": "file", "choices": names}
    if ext in {".pkl", ".pickle", ".joblib"}:
        raise UserError("Pickle files can run hidden code when they are opened, so they are not supported. Save the data as Parquet or CSV instead.")
    return {"kind": "single", "label": "", "choices": []}


# ----------------------------------------------------------------------- loading


def _json_code(path: Path, name: str) -> str:
    raw = _open_bytes(path, 1 << 30)
    text = raw.decode(guess_encoding(raw[:262_144]))
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        lines = [ln for ln in text.splitlines() if ln.strip()]
        try:
            json.loads(lines[0]), json.loads(lines[-1])
        except (json.JSONDecodeError, IndexError):
            raise UserError("This JSON is not valid, so it cannot be read.") from None
        return f"df = pd.read_json({name!r}, lines=True)"
    head = f"import json\nwith open({name!r}, encoding='utf-8') as f:\n    records = json.load(f)\n"
    if isinstance(data, list):
        if data and all(isinstance(r, dict) for r in data):
            return head + "df = pd.json_normalize(records)"
        return head + "df = pd.DataFrame(records)"
    if isinstance(data, dict):
        lists = [(k, v) for k, v in data.items() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if lists:
            key = max(lists, key=lambda kv: len(kv[1]))[0]
            return head + f"df = pd.json_normalize(records[{key!r}])"
        columns = [v for v in data.values() if isinstance(v, list)]
        if columns and len(columns) == len(data) and len({len(v) for v in columns}) == 1:
            return head + "df = pd.DataFrame(records)"
        inner = list(data.values())
        if inner and all(isinstance(v, dict) for v in inner):
            if len({len(v) for v in inner}) == 1 and all(not isinstance(x, (dict, list)) for v in inner for x in v.values()):
                return head + "df = pd.DataFrame(records)"
            return head + "df = pd.DataFrame.from_dict(records, orient='index').reset_index(names='key')"
        return head + "df = pd.json_normalize(records)"
    raise UserError("This JSON holds a single value, not a table.")


def text_columns(text: str, sep: str, skip: int, decimal: str, o: dict[str, Any]) -> list[str]:
    """Columns to keep as text. Codes such as 0300 would lose their first zero, and with points as
    thousands marks pandas would read the date 01.02.2025 as a number."""
    try:
        head = pd.read_csv(io.StringIO(text), sep=r"\s+" if sep == " " else sep, dtype=str, nrows=2000, skiprows=skip, on_bad_lines="skip", engine="python")
    except (ValueError, pd.errors.ParserError):
        return []
    if o.get("header") is False:
        return []
    pattern = r"0\d+|\d{1,2}\.\d{1,2}\.\d{2,4}" if decimal == "," else r"0\d+"
    return [c for c in head.columns if head[c].str.fullmatch(pattern, na=False).any()]


def _text_code(path: Path, name: str, o: dict[str, Any]) -> str:
    raw = _open_bytes(path)
    if not raw.strip():
        raise UserError("This file is empty.")
    if b"\x00" in raw[:4096] and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise UserError("This file is not a table that can be read.")
    s = text_settings(path, o)
    enc, text, sep, skip = s["encoding"], s["text"], s["delimiter"], s["skip"]
    args = [repr(name)]
    if sep == " ":
        args.append(r"sep=r'\s+'")
    elif sep != ",":
        args.append(f"sep={sep!r}")
    if enc != "utf-8":
        args.append(f"encoding={enc!r}")
    if o.get("header") is False:
        args.append("header=None")
    if skip:
        args.append(f"skiprows={skip}")
    if s["decimal"] == ",":
        args.append("decimal=','")
        args.append("thousands='.'")
    zeros = text_columns(text, sep, skip, s["decimal"], o)
    if zeros:
        args.append(f"dtype={{{', '.join(f'{c!r}: str' for c in zeros)}}}")
    args.append("low_memory=False")
    return f"df = pd.read_csv({', '.join(args)})"


def load_code(path: Path, shown: str, o: dict[str, Any]) -> str:
    """The pandas code that reads this file. `shown` is the path written in the code."""
    ext = ext_of(path)
    n = repr(shown)
    choice = o.get("choice")
    if ext in EXCEL_EXT:
        engine = EXCEL_EXT[ext]
        header = o.get("header_row")
        head = excel_header_guess(path, choice) if header in (None, "") else int(header) - 1
        if o.get("header") is False:
            extra = ", header=None"
        else:
            extra = f", header={head}" if head else ""
        eng = f", engine={engine!r}" if engine in ("odf", "pyxlsb") else ""
        return f"df = pd.read_excel({n}, sheet_name={choice!r}{extra}{eng})\ndf = df.dropna(how='all').dropna(axis=1, how='all').reset_index(drop=True)"
    if ext in SQLITE_EXT:
        q = '"' + str(choice).replace('"', '""') + '"'
        return f"import sqlite3\nwith sqlite3.connect({n}) as con:\n    df = pd.read_sql({'SELECT * FROM ' + q!r}, con)"
    if ext == ".duckdb":
        q = '"' + str(choice).replace('"', '""') + '"'
        return f"import duckdb\nwith duckdb.connect({n}, read_only=True) as con:\n    df = con.execute({'SELECT * FROM ' + q!r}).df()"
    if ext in {".html", ".htm"}:
        i = int(re.search(r"\d+", str(choice or "Table 1")).group()) - 1
        return f"df = pd.read_html({n})[{i}]"
    if ext in {".json", ".geojson"}:
        return _json_code(path, shown)
    if ext in {".jsonl", ".ndjson"}:
        return f"df = pd.read_json({n}, lines=True)"
    if ext in {".parquet", ".pq"}:
        return f"df = pd.read_parquet({n})"
    if ext in {".feather", ".arrow"}:
        return f"df = pd.read_feather({n})"
    if ext == ".orc":
        return f"df = pd.read_orc({n})"
    if ext == ".dta":
        return f"df = pd.read_stata({n})"
    if ext in {".sav", ".zsav"}:
        return f"df = pd.read_spss({n})"
    if ext == ".por":
        return f"import pyreadstat\ndf, _ = pyreadstat.read_por({n})"
    if ext in {".sas7bdat", ".xpt"}:
        return f"df = pd.read_sas({n}, encoding='latin-1')"
    if ext == ".xml":
        return f"df = pd.read_xml({n})"
    if ext == ".npy":
        return f"values = np.load({n}, allow_pickle=False)\ndf = pd.DataFrame(np.atleast_2d(values.T).T)"
    return _text_code(path, shown, o)


FLATTEN = """for col in df.columns:
    nested = df[col].map(lambda v: isinstance(v, (list, dict, set, tuple, np.ndarray)))
    if nested.any():
        df[col] = df[col].map(lambda v: json.dumps(v, default=str, ensure_ascii=False) if isinstance(v, (list, dict, set, tuple, np.ndarray)) else v)"""


def _flatten(df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Lists and dictionaries inside cells cannot be grouped or counted, so store them as text."""
    for i in range(df.shape[1]):
        s = df.iloc[:, i]
        if pt.is_object_dtype(s.dtype):
            sample = s.dropna().head(200)
            if any(isinstance(v, (list, dict, set, tuple, np.ndarray)) for v in sample):
                code = "import json\n" + FLATTEN
                return run_code(code, df)["df"], code
    return df, ""


def load(path: Path, options: dict[str, Any] | None = None, shown: str | None = None) -> tuple[pd.DataFrame, str, list[str]]:
    """Read a file. Returns the frame, the code to show, and notes for the user."""
    o = dict(options or {})
    shown = shown or path.name
    notes: list[str] = []
    info_kind = ext_of(path)
    if info_kind == ".zip":
        raise UserError("Choose a file inside the zip first.")
    if o.get("choice") is None and info_kind in set(EXCEL_EXT) | SQLITE_EXT | {".duckdb"}:
        o["choice"] = inspect(path)["choices"][0]

    code = load_code(path, str(path), o)
    pretty = load_code(path, shown, o)
    try:
        ns = run_code(code, None)
    except UserError:
        raise
    except pd.errors.EmptyDataError:
        raise UserError("This file is empty.") from None
    except pd.errors.ParserError:
        # Some lines have too many cells. Keep the good ones and say how many were left out.
        code, pretty = (c[:-1].replace(", low_memory=False", "") + ", engine='python', on_bad_lines='skip')" for c in (code, pretty))
        try:
            ns = run_code(code, None)
        except Exception as e:
            raise UserError(f"This file could not be read as a table. ({str(e).splitlines()[0]})") from None
        raw_lines = sum(1 for ln in path.open("rb") if ln.strip()) if path.suffix.lower() not in PACKED else 0
        lost = max(0, raw_lines - 1 - len(ns["df"]))
        notes.append(f"{plural(lost, 'line')} had the wrong number of cells and were left out." if lost else "Some broken lines were left out.")
    except UnicodeDecodeError:
        fixed = dict(o, encoding="latin-1")
        code, pretty = load_code(path, str(path), fixed), load_code(path, shown, fixed)
        ns = run_code(code, None)
        notes.append("The text encoding was unclear, so it was read as Latin-1. Check names with accents.")
    except ImportError as e:
        raise UserError(f"This file type needs an extra package: {e}") from None
    except Exception as e:
        raise UserError(f"This file could not be opened. ({(str(e) or type(e).__name__).splitlines()[0]})") from None

    df = ns["df"]
    if not isinstance(df, pd.DataFrame) or df.shape[1] == 0:
        raise UserError("There is no table in this file.")
    df, extra1 = _flatten(df)
    df, extra2 = tidy(df)
    tail = "\n".join(x for x in (extra1, extra2) if x)
    if ext_of(path) in EXCEL_EXT and " header=" in pretty and "header=None" not in pretty:
        row = int(re.search(r"header=(\d+)", pretty).group(1)) + 1
        notes.append(f"Column names were found on row {row} of the sheet.")
    if "pd.read_csv" in pretty and not o.get("header_row") and (found := re.search(r"skiprows=(\d+)", pretty)):
        notes.append(f"Column names were found on line {int(found.group(1)) + 1} of the file.")
    return df, pretty + ("\n" + tail if tail else ""), notes


def text_to_file(text: str, folder: Path, name: str = "pasted") -> Path:
    """Save pasted cells so they behave like any other file."""
    text = text.strip("\n\r")
    if not text.strip():
        raise UserError("There is nothing to paste yet.")
    try:
        json.loads(text)
        path = folder / f"{name}.json"
    except json.JSONDecodeError:
        path = folder / f"{name}{'.tsv' if chr(9) in text else '.csv'}"
    path.write_text(text, encoding="utf-8")
    return path


def fetch_url(url: str, folder: Path) -> Path:
    """Download a file. Google Sheets share links are turned into their CSV export."""
    import urllib.error
    import urllib.parse
    import urllib.request

    url = sheet_export(url.strip())
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https"):
        raise UserError("The link must start with http:// or https://")
    req = urllib.request.Request(url, headers={"User-Agent": "Nuqta/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            limit = 1 << 30
            body = r.read(limit + 1)
            if len(body) > limit:
                raise UserError("This file is larger than 1 GB. Download it and open it from your computer.")
            ctype = r.headers.get("Content-Type", "").split(";")[0].strip()
            disp = r.headers.get("Content-Disposition", "")
    except urllib.error.HTTPError as e:
        raise UserError(f"The website answered with error {e.code}. Check that the link is public.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise UserError(f"The link could not be reached. ({getattr(e, 'reason', e)})") from None
    m = re.search(r'filename="?([^";]+)"?', disp)
    name = Path(m.group(1) if m else urllib.parse.unquote(Path(parts.path).name) or "download").name
    if Path(name).suffix.lower() not in ALL_EXT:
        by_type = {"text/csv": ".csv", "application/json": ".json", "text/html": ".html", "text/xml": ".xml", "application/xml": ".xml",
                   "text/tab-separated-values": ".tsv", "application/zip": ".zip",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx", "application/vnd.ms-excel": ".xls"}
        name += by_type.get(ctype, ".csv")
    path = folder / name
    path.write_bytes(body)
    return path


def sheet_export(url: str) -> str:
    m = re.match(r"https://docs\.google\.com/spreadsheets/d/([\w-]+)", url)
    if not m or "/export" in url:
        return url
    gid = re.search(r"[#?&]gid=(\d+)", url)
    return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv" + (f"&gid={gid.group(1)}" if gid else "")


def store_frame(df: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Keep a derived table (SQL result, grouped table) on disk as Parquet."""
    out = df.copy(deep=False)
    for c in out.columns:
        if pt.is_object_dtype(out[c].dtype):
            kinds = pt.infer_dtype(out[c], skipna=True)
            if kinds not in ("string", "boolean", "empty"):
                out[c] = out[c].astype(str).where(out[c].notna())
        elif isinstance(out[c].dtype, pd.CategoricalDtype) and not pt.is_string_dtype(out[c].cat.categories.dtype):
            out[c] = out[c].astype(str).where(out[c].notna())
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out.to_parquet(path, index=False)
    return pd.read_parquet(path)
