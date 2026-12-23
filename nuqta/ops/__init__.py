"""Every data-changing button in the app."""

from __future__ import annotations

from typing import Any

import pandas as pd

from ..core import UserError
from . import clean, shape  # noqa: F401  (importing registers the operations)
from .base import OPS, Params
from .clean import day_first, guess_type

NEEDS_OTHERS = {"merge", "append", "sql"}


def build(op_id: str, params: Params, df: pd.DataFrame, others: dict[str, pd.DataFrame] | None = None) -> str:
    o = OPS.get(op_id)
    if not o:
        raise UserError("This action does not exist.")
    return o.build(params, df, others or {}) if o.id in NEEDS_OTHERS else o.build(params, df)


def title_for(op_id: str, params: Params) -> str:
    o = OPS[op_id]
    try:
        return (o.describe(params) if o.describe else o.title).strip() or o.title
    except Exception:
        return o.title


def catalog() -> list[dict[str, Any]]:
    return [o.spec() for o in OPS.values() if not o.hidden]


__all__ = ["OPS", "build", "catalog", "day_first", "guess_type", "title_for"]
