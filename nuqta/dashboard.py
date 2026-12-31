"""Export a dashboard as an Excel workbook with charts linked to its data."""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .core import UserError
from .workspace import Workspace


def _sheet_name(name: str, taken: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]+", " ", name).strip().strip("'")[:31] or "Data"
    title, n = base, 2
    while title.casefold() in taken:
        suffix = f" {n}"
        title, n = base[: 31 - len(suffix)] + suffix, n + 1
    taken.add(title.casefold())
    return title


def _excel_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (list, dict, set, tuple)):
        return str(value)
    if isinstance(value, np.generic):
        value = value.item()
    try:
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and missing:
            return None
    except (TypeError, ValueError):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value
    return value


def _column_name(index: int) -> str:
    name = ""
    while index >= 0:
        index, remainder = divmod(index, 26)
        name = chr(65 + remainder) + name
        index -= 1
    return name


def _write_data_sheets(workbook: Any, ws: Workspace) -> dict[str, dict[str, Any]]:
    from .exporters import _plain

    tables: dict[str, dict[str, Any]] = {}
    taken = {"dashboard"}
    for i, item in enumerate(ws.board, 1):
        dataset_id = item["dataset"]
        if dataset_id in tables:
            continue
        ds = ws.get(dataset_id)
        frame = _plain(ds.df)
        if len(frame) >= 1_048_576 or frame.shape[1] >= 16_384:
            raise UserError(f"“{ds.name}” is too large to include in an Excel workbook.")
        if frame.empty:
            raise UserError(f"“{ds.name}” has no rows to include in an Excel workbook.")
        if not len(frame.columns):
            raise UserError(f"“{ds.name}” has no columns to include in an Excel workbook.")

        sheet_name = _sheet_name(f"Data - {ds.name}", taken)
        table_name = f"NuqtaData{i}"
        sheet = workbook.add_worksheet(sheet_name)
        originals = list(frame.columns)
        headers, seen_headers = [], set()
        for j, column in enumerate(originals):
            base = str(column) or f"Column {j + 1}"
            header, suffix = base, 2
            while header.casefold() in seen_headers:
                header, suffix = f"{base} {suffix}", suffix + 1
            seen_headers.add(header.casefold())
            headers.append(header)
        marker = "NuqtaRow"
        while marker.casefold() in seen_headers:
            marker += "_"
        rows = [[*[_excel_value(value) for value in row], 1] for row in frame.itertuples(index=False, name=None)]
        sheet.add_table(0, 0, max(1, len(rows)), len(headers), {
            "name": table_name,
            "columns": [*({"header": header} for header in headers), {"header": marker, "formula": "=1"}],
            "data": rows,
            "style": "Table Style Medium 2",
        })
        sheet.freeze_panes(1, 0)
        for col, header in enumerate(headers):
            sample = frame.iloc[:200, col].astype(str).str.len()
            width = sample.quantile(0.9) if len(sample) else 0
            sheet.set_column(col, col, min(48, max(len(header) + 2, float(width or 0) + 2)))
        sheet.set_column(len(headers), len(headers), None, None, {"hidden": True})

        columns = {}
        sheet_ref = sheet_name.replace("'", "''")
        for col, (original, header) in enumerate(zip(originals, headers)):
            name = f"{table_name}Column{col}"
            formula = f"=OFFSET('{sheet_ref}'!${_column_name(col)}$2,0,0,COUNTA({table_name}[{marker}]),1)"
            workbook.define_name(name, formula)
            columns[original] = {"name": name, "ref": name, "index": col}
        tables[dataset_id] = {"sheet": sheet_name, "table": table_name, "columns": columns, "frame": frame}
    return tables


def _column(table: dict[str, Any], name: Any) -> dict[str, Any] | None:
    if not isinstance(name, str):
        return None
    return table["columns"].get(name)


def _numeric_column(table: dict[str, Any], params: dict[str, Any], excluded: set[str]) -> str | None:
    for name in params.get("y", []) if isinstance(params.get("y"), list) else [params.get("y")]:
        col = _column(table, name)
        if col and name not in excluded:
            return name
    for name, col in table["columns"].items():
        if name not in excluded and pd.api.types.is_numeric_dtype(table["frame"][name]):
            return name
    return None


def _aggregate_formula(table: dict[str, Any], x: str, y: str | None, agg: str, category_cell: str, hue: str | None = None, hue_cell: str | None = None) -> str:
    xref = _column(table, x)["ref"]
    criteria = f"{xref},{category_cell}"
    conditions = f"({xref}={category_cell})"
    if hue and hue_cell:
        href = _column(table, hue)["ref"]
        criteria += f",{href},{hue_cell}"
        conditions += f"*({href}={hue_cell})"
    if not y:
        return f"COUNTIF({xref},{category_cell})" if not hue else f"COUNTIFS({criteria})"
    yref = _column(table, y)["ref"]
    if agg == "count":
        return f"COUNTIFS({criteria},{yref},\"<>\")"
    if agg == "nunique":
        return f"ROWS(_xlfn.UNIQUE(_xlfn._xlws.FILTER({yref},{conditions}*({yref}<>\"\"))))"
    if agg in ("median", "std"):
        function = "MEDIAN" if agg == "median" else "STDEV.S"
        return f"{function}(_xlfn._xlws.FILTER({yref},{conditions}))"
    function = {"mean": "AVERAGEIFS", "min": "MINIFS", "max": "MAXIFS"}.get(agg, "SUMIFS")
    return f"{function}({yref},{criteria})"


def _chart_kind(item: dict[str, Any]) -> tuple[str, str | None]:
    kind, params = item.get("type"), item.get("params") or {}
    if kind == "facets":
        facet_kind = params.get("kind")
        if facet_kind == "scatter":
            return "scatter", None
        if facet_kind == "line":
            return "line", None
    if kind == "pie":
        return "doughnut" if params.get("shape", "donut") == "donut" else "pie", None
    if kind in ("scatter", "hexbin", "density2d", "joint", "pair"):
        return "scatter", None
    if kind == "scatter3d":
        return "scatter", None
    if kind in ("line", "ecdf", "kde", "ridge", "calendar", "corr"):
        return "line", None
    if kind == "area":
        return "area", "percent_stacked" if params.get("share") else "stacked"
    if kind == "bar" and params.get("mode") == "share":
        return "bar", "percent_stacked"
    if kind == "bar" and params.get("mode") == "stacked":
        return "bar", "stacked"
    return "bar", None


def _write_helper_table(sheet: Any, start_col: int, headers: list[str], rows: list[list[Any]], formats: dict[str, Any]) -> tuple[int, int, int]:
    sheet.write_row(0, start_col, headers, formats["header"])
    for row_index, row in enumerate(rows, 1):
        for col_index, value in enumerate(row):
            if isinstance(value, tuple):
                formula, cached = value
                sheet.write_formula(row_index, start_col + col_index, formula, None, cached)
            else:
                fmt = formats.get("date") if isinstance(value, (date, datetime)) else None
                sheet.write(row_index, start_col + col_index, _excel_value(value), fmt)
    return start_col, 1, len(rows)


def _category_rows(item: dict[str, Any], table: dict[str, Any], start_col: int, sheet: Any, formats: dict[str, Any]) -> tuple[list[dict[str, Any]], tuple[int, int, int]]:
    params, frame = item.get("params") or {}, table["frame"]
    kind = item.get("type")
    if kind == "heatmap":
        x, y = params.get("x"), params.get("y")
        z = params.get("z")
        if not _column(table, x) or not _column(table, y):
            raise UserError(f"“{item.get('title', 'Chart')}” is missing a chart column.")
        categories = list(frame[x].dropna().drop_duplicates())[:50]
        groups = list(frame[y].dropna().drop_duplicates())[:8]
        if not categories or not groups:
            raise UserError(f"“{item.get('title', 'Chart')}” has no data to chart.")
        headers = [str(x), *groups]
        rows = []
        for row_idx, category in enumerate(categories, 1):
            series = []
            for group_idx, group in enumerate(groups, 1):
                cell = f"{_column_name(start_col)}{row_idx + 1}"
                group_cell = f"{_column_name(start_col + group_idx)}$1"
                if z and _column(table, z):
                    agg = params.get("agg", "sum")
                    expr = _aggregate_formula(table, x, z, agg, cell, y, group_cell)
                    values = frame.loc[(frame[x] == category) & (frame[y] == group), z]
                    cached = getattr(values, {"mean": "mean", "median": "median", "min": "min", "max": "max", "count": "count", "nunique": "nunique", "std": "std"}.get(agg, "sum"))()
                else:
                    expr = f"COUNTIFS({_column(table, x)['ref']},{cell},{_column(table, y)['ref']},{group_cell})"
                    cached = int(((frame[x] == category) & (frame[y] == group)).sum())
                series.append((f"=IFERROR({expr},0)", float(cached) if pd.notna(cached) else 0))
            rows.append([category, *series])
        _write_helper_table(sheet, start_col, headers, rows, formats)
        return [{"name": str(group), "col": start_col + i} for i, group in enumerate(groups, 1)], (start_col, 1, len(rows))

    x = params.get("x") or (params.get("facet") if kind == "facets" else None)
    if not _column(table, x):
        raise UserError(f"“{item.get('title', 'Chart')}” is missing its category or x-axis column.")
    y_values = params.get("y")
    y_names = [y for y in y_values if _column(table, y)] if isinstance(y_values, list) else ([y_values] if _column(table, y_values) else [])
    if not y_names:
        y = _numeric_column(table, params, {x, params.get("hue")})
        y_names = [y] if y else []
    hue_name = params.get("hue") or (params.get("facet") if kind == "facets" and params.get("kind") == "line" else None)
    hue = hue_name if _column(table, hue_name) and hue_name != x else None
    if hue:
        groups = list(frame[hue].dropna().drop_duplicates())[:8]
    else:
        groups = []
    categories = list(frame[x].dropna().drop_duplicates())
    if kind in ("bar", "lollipop", "pareto", "waterfall", "pie"):
        limit = min(60, max(1, int(params.get("top", 15 if kind != "lollipop" else 20))))
        categories = categories[:limit]
    else:
        categories = categories[:100]
    if not categories:
        raise UserError(f"“{item.get('title', 'Chart')}” has no data to chart.")

    series_defs: list[tuple[str, str | None, Any, str | None]] = []
    if groups:
        series_defs.extend((str(group), hue, group, y_names[0] if y_names else None) for group in groups)
    else:
        series_defs.extend((str(name), None, None, name) for name in y_names)
        if not series_defs:
            series_defs.append(("Rows", None, None, None))
    headers = [str(x), *[group_value if group_col else name for name, group_col, group_value, _ in series_defs]]
    rows = []
    agg = params.get("agg", "sum")
    for row_idx, category in enumerate(categories, 1):
        category_cell = f"{_column_name(start_col)}{row_idx + 1}"
        values = []
        for group_idx, (_, group_col, group_value, y) in enumerate(series_defs, 1):
            group_cell = f"{_column_name(start_col + group_idx)}$1" if group_col else None
            expr = _aggregate_formula(table, x, y, agg, category_cell, group_col, group_cell)
            mask = frame[x].eq(category)
            if group_col:
                mask &= frame[group_col].eq(group_value)
            series = frame.loc[mask, y] if y else frame.loc[mask]
            if y:
                cached = {"mean": "mean", "median": "median", "min": "min", "max": "max", "count": "count", "nunique": "nunique"}.get(agg, "sum")
                cached = getattr(series, cached)()
            else:
                cached = len(series)
            formula = f"=IFERROR({expr},0)"
            values.append((formula, float(cached) if pd.notna(cached) else 0))
        rows.append([category, *values])
    _, first_row, count = _write_helper_table(sheet, start_col, headers, rows, formats)

    return [{"name": name, "col": start_col + i} for i, (name, _, _, _) in enumerate(series_defs, 1)], (start_col, first_row, count)


def _histogram_rows(item: dict[str, Any], table: dict[str, Any], start_col: int, sheet: Any, formats: dict[str, Any]) -> tuple[list[dict[str, Any]], tuple[int, int, int]]:
    params, frame = item.get("params") or {}, table["frame"]
    x = params.get("y") if item.get("type") in ("box", "violin", "strip") else params.get("x")
    if not _column(table, x) or not pd.api.types.is_numeric_dtype(frame[x]):
        x = next((name for name in frame.columns if pd.api.types.is_numeric_dtype(frame[name])), None)
    if not x:
        raise UserError(f"“{item.get('title', 'Chart')}” needs a numeric data column.")
    values = pd.to_numeric(frame[x], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if values.empty:
        raise UserError(f"“{item.get('title', 'Chart')}” has no numeric data to chart.")
    bins = min(100, max(5, int(params.get("bins", 30))))
    edges = np.linspace(float(values.min()), float(values.max()) or float(values.min()) + 1, bins + 1)
    headers = ["Range", "Rows"]
    rows = []
    xref = _column(table, x)["ref"]
    for i in range(bins):
        low, high = float(edges[i]), float(edges[i + 1])
        label = f"{low:.4g} – {high:.4g}"
        if i == bins - 1:
            expr = f"COUNTIFS({xref},\">=\"&{low!r},{xref},\"<=\"&{high!r})"
        else:
            expr = f"COUNTIFS({xref},\">=\"&{low!r},{xref},\"<\"&{high!r})"
        count = int(((values >= low) & ((values <= high) if i == bins - 1 else (values < high))).sum())
        rows.append([label, (f"=IFERROR({expr},0)", count)])
    _write_helper_table(sheet, start_col, headers, rows, formats)
    return [{"name": "Rows", "col": start_col + 1}], (start_col, 1, len(rows))


def _special_chart_rows(item: dict[str, Any], table: dict[str, Any], start_col: int, sheet: Any, formats: dict[str, Any]) -> tuple[list[dict[str, Any]], tuple[int, int, int]]:
    kind, params, frame = item.get("type"), item.get("params") or {}, table["frame"]
    names = params.get("columns") if isinstance(params.get("columns"), list) else []
    names = [name for name in names if _column(table, name)]
    if kind == "missing":
        names = names or list(table["columns"])
        headers, rows = ["Column", "Missing"], []
        for name in names[:50]:
            current = int(frame[name].isna().sum())
            rows.append([name, (f"=COUNTBLANK({_column(table, name)['ref']})", current)])
        _write_helper_table(sheet, start_col, headers, rows, formats)
        return [{"name": "Missing", "col": start_col + 1}], (start_col, 1, len(rows))

    if kind == "corr":
        numeric = [name for name in names if pd.api.types.is_numeric_dtype(frame[name])]
        if len(numeric) < 2:
            raise UserError(f"“{item.get('title', 'Chart')}” needs at least two numeric columns.")
        target = numeric[0]

        headers, rows = ["Column", f"Correlation with {target}"], []
        for name in numeric[1:7]:
            current = frame[target].corr(frame[name], method=params.get("method", "pearson"))
            formula = f"=IFERROR(CORREL({_column(table, target)['ref']},{_column(table, name)['ref']}),0)"
            rows.append([name, (formula, float(current) if pd.notna(current) else 0)])
        _write_helper_table(sheet, start_col, headers, rows, formats)
        return [{"name": headers[1], "col": start_col + 1}], (start_col, 1, len(rows))
    return _category_rows(item, table, start_col, sheet, formats)


def _direct_chart_series(item: dict[str, Any], table: dict[str, Any], chart: Any, chart_type: str) -> bool:
    params, frame, kind = item.get("params") or {}, table["frame"], item.get("type")
    x, y = params.get("x"), params.get("y")
    if kind == "pair":
        names = [name for name in params.get("columns", []) if _column(table, name)]
        x, y = names[:2] if len(names) >= 2 else (None, None)
    if not _column(table, x):
        x = next((name for name in frame.columns if pd.api.types.is_numeric_dtype(frame[name])), None)
    if isinstance(y, list):
        y = next((name for name in y if _column(table, name)), None)
    if not _column(table, y):
        y = _numeric_column(table, params, {x} if x else set())
    if not x or not y:
        return False
    series = {
        "name": str(y),
        "categories": f"={table['columns'][x]['name']}",
        "values": f"={table['columns'][y]['name']}",
    }
    if chart_type == "bubble":
        z = params.get("z")
        if not _column(table, z):
            z = y
        series["sizes"] = f"={table['columns'][z]['name']}"
    chart.add_series(series)
    return True


def export_dashboard(ws: Workspace, path: Path, title: str = "Dashboard") -> None:
    """Create an .xlsx copy with current data and linked Excel charts."""
    if not ws.board:
        raise UserError("The dashboard is empty. Add a chart or a number first.")
    from . import charts as chart_module
    from .report import kpi

    import xlsxwriter

    with xlsxwriter.Workbook(path, {
        "strings_to_formulas": False,
        "strings_to_urls": False,
        "nan_inf_to_errors": True,
    }) as workbook:
        workbook.set_calc_mode("auto")
        dashboard = workbook.add_worksheet("Dashboard")
        tables = _write_data_sheets(workbook, ws)
        dashboard.activate()
        dashboard.set_column("A:Z", 12)
        dashboard.set_column("AD:XFD", None, None, {"hidden": True})
        formats = {
            "header": workbook.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#22356F"}),
            "kpi_title": workbook.add_format({"bold": True, "font_color": "#4B5672"}),
            "kpi_value": workbook.add_format({"bold": True, "font_size": 18, "num_format": "#,##0.##"}),
            "date": workbook.add_format({"num_format": "yyyy-mm-dd"}),
        }
        dashboard.write("A1", title or "Dashboard", workbook.add_format({"bold": True, "font_size": 20, "font_color": "#22356F"}))
        kpis = [item for item in ws.board if item.get("kind") == "kpi"]
        chart_items = [item for item in ws.board if item.get("kind") == "chart"]
        for i, item in enumerate(kpis):
            table = tables[item["dataset"]]
            params = item.get("params") or {}
            how, column = params.get("how", "count"), params.get("column")
            target = _column(table, column) if column else None
            result = kpi(table["frame"], params)
            formula = f"=ROWS({_column(table, next(iter(table['columns'])))['ref']})"
            cached = result["value"]
            if target:
                formula = {
                    "sum": f"=SUM({target['ref']})",
                    "mean": f"=AVERAGE({target['ref']})",
                    "median": f"=MEDIAN({target['ref']})",
                    "min": f"=MIN({target['ref']})",
                    "max": f"=MAX({target['ref']})",
                    "count": f"=COUNTA({target['ref']})",
                    "nunique": f"=SUMPRODUCT(({target['ref']}<>\"\")/COUNTIF({target['ref']},{target['ref']}&\"\"))",
                }.get(how, formula)
            cell_col = (i % 4) * 4
            cell_row = 2 + (i // 4) * 4
            dashboard.write(cell_row, cell_col, item.get("title") or "Number", formats["kpi_title"])
            dashboard.write_formula(cell_row + 1, cell_col, formula, formats["kpi_value"], float(cached) if pd.notna(cached) else 0)

        next_helper_col = 29
        chart_start_row = max(6, 3 + math.ceil(len(kpis) / 4) * 4)
        for i, item in enumerate(chart_items):
            if item.get("dataset") not in tables:
                raise UserError("A chart refers to a table that is no longer open.")
            table = tables[item["dataset"]]
            params = item.get("params") or {}
            chart_module.build(item.get("type") or "", params, table["frame"])
            chart_type, subtype = _chart_kind(item)
            chart = workbook.add_chart({"type": chart_type, **({"subtype": subtype} if subtype else {})})
            chart.show_hidden_data()
            helper_range = None
            series = []
            facet_kind = params.get("kind") if item.get("type") == "facets" else None
            if item.get("type") in ("scatter", "scatter3d", "hexbin", "density2d", "joint", "pair") or facet_kind == "scatter":
                if not _direct_chart_series(item, table, chart, chart_type):
                    raise UserError(f"“{item.get('title', 'Chart')}” does not have two usable data columns.")
            else:
                if item.get("type") in ("hist", "kde", "ridge", "ecdf", "box", "violin", "strip") or facet_kind == "hist":
                    series, helper_range = _histogram_rows(item, table, next_helper_col, dashboard, formats)
                elif item.get("type") in ("missing", "corr", "heatmap"):
                    series, helper_range = _special_chart_rows(item, table, next_helper_col, dashboard, formats)
                else:
                    series, helper_range = _category_rows(item, table, next_helper_col, dashboard, formats)
                first_col, first_row, count = helper_range
                for definition in series:
                    chart.add_series({
                        "name": definition["name"],
                        "categories": ["Dashboard", first_row, first_col, first_row + count - 1, first_col],
                        "values": ["Dashboard", first_row, definition["col"], first_row + count - 1, definition["col"]],
                        **({"data_labels": {"category": True, "percentage": True}} if chart_type in ("pie", "doughnut") else {}),
                    })
                next_helper_col += max(3, len(series) + 2)

            chart.set_title({"name": item.get("title") or "Chart"})
            chart.set_size({"width": 600, "height": 340})
            if chart_type in ("pie", "doughnut"):
                chart.set_legend({"position": "right"})
            else:
                chart.set_legend({"position": "bottom"} if len(series) > 1 else {"none": True})
            if chart_type not in ("pie", "doughnut"):
                chart.set_x_axis({"name": params.get("xlabel") or None})
                chart.set_y_axis({"name": params.get("ylabel") or None, "major_gridlines": {"visible": True}})
            chart.set_style(10)
            row = chart_start_row + (i // 2) * 24
            col = 0 if i % 2 == 0 else 8
            dashboard.insert_chart(row, col, chart)
        dashboard.set_landscape()
        dashboard.fit_to_pages(1, 0)
