"""The Python page: run pandas/numpy/matplotlib code against the open table."""

from __future__ import annotations

import ast
import base64
import contextlib
import ctypes
import io
import threading
import time
import traceback
import warnings
from typing import Any

import numpy as np
import pandas as pd

from .charts import house_style
from .core import cell, table, tidy

_running: dict[str, int] = {}


class Stopped(BaseException):
    """Raised inside a running cell when the user presses Stop."""


def stop(key: str) -> bool:
    tid = _running.get(key)
    if tid is None:
        return False
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(tid), ctypes.py_object(Stopped))
    return True


def _trace(err: BaseException) -> str:
    """The error with the user's own line numbers, without our internals."""
    lines = [f"Line {fr.lineno}" for fr in traceback.extract_tb(err.__traceback__) if fr.filename == "<your code>"]
    if isinstance(err, SyntaxError):
        lines = [f"Line {err.lineno}"] if err.lineno else []
        return f"{lines[0] + ': ' if lines else ''}{err.msg}"
    return f"{lines[-1] + ': ' if lines else ''}{type(err).__name__}: {err}"


def run(code: str, df: pd.DataFrame, others: dict[str, pd.DataFrame], key: str, lock: Any, var: str = "df") -> dict[str, Any]:
    import matplotlib.pyplot as plt
    import seaborn as sns

    out: dict[str, Any] = {"stdout": "", "error": None, "result": None, "figures": [], "changed": False, "ms": 0}
    ns: dict[str, Any] = {"pd": pd, "np": np, "plt": plt, "sns": sns, **{k: v.copy(deep=False) for k, v in others.items()}, "df": df.copy(deep=False)}
    ns.setdefault(var, ns["df"])  # the open table also answers to its own name
    before = ns["df"]
    signature = (before.shape, tuple(before.columns), tuple(map(str, before.dtypes)))
    buffer = io.StringIO()
    start = time.perf_counter()
    with lock, plt.rc_context(), contextlib.redirect_stdout(buffer), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        plt.close("all")
        house_style()
        _running[key] = threading.get_ident()
        try:
            tree = ast.parse(code, "<your code>")
            last = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
            exec(compile(tree, "<your code>", "exec"), ns)
            value = eval(compile(ast.Expression(last.value), "<your code>", "eval"), ns) if last else None
            if isinstance(value, pd.Series):
                value = value.rename(value.name if value.name is not None else "value")
                value = value.to_frame() if isinstance(value.index, pd.RangeIndex) else value.rename_axis(index=lambda n: n if n != value.name else f"{n}_").reset_index()
            if isinstance(value, pd.DataFrame):
                shown = value.reset_index() if not isinstance(value.index, pd.RangeIndex) else value
                out["result"] = {"type": "table", **table(tidy(shown)[0], 500)}
            elif value is not None and not type(value).__module__.startswith("matplotlib"):
                out["result"] = {"type": "text", "text": str(cell(value)) if np.isscalar(value) else repr(value)[:20_000]}
            for num in plt.get_fignums():
                png = io.BytesIO()
                plt.figure(num).savefig(png, format="png", dpi=150, bbox_inches="tight")
                out["figures"].append(base64.b64encode(png.getvalue()).decode())
        except Stopped:
            out["error"] = "Stopped."
        except BaseException as e:  # noqa: BLE001  (user code can raise anything, including SystemExit)
            out["error"] = _trace(e)
        finally:
            _running.pop(key, None)
            plt.close("all")
    after = ns.get("df")
    if out["error"] is None and isinstance(after, pd.DataFrame):
        same = after is before and signature == (after.shape, tuple(after.columns), tuple(map(str, after.dtypes)))
        out["changed"] = not (same and after.equals(df))
        out["shape"] = list(after.shape)
    out["stdout"] = buffer.getvalue()[:50_000]
    out["ms"] = round((time.perf_counter() - start) * 1000, 1)
    return out
