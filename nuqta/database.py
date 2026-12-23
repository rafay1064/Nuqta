"""Import tables from a database server."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .core import UserError

DRIVERS = {"postgresql": ("postgresql+psycopg", 5432), "mysql": ("mysql+pymysql", 3306), "mariadb": ("mariadb+pymysql", 3306)}


def _engine(p: dict[str, Any]):
    from sqlalchemy import URL, create_engine

    kind = p.get("kind") or "postgresql"
    if kind not in DRIVERS:
        raise UserError("Choose a database type.")
    if not p.get("host") or not p.get("database"):
        raise UserError("Type the server address and the database name.")
    driver, port = DRIVERS[kind]
    try:
        port = int(p.get("port") or port)
    except ValueError:
        raise UserError("The port must be a number.") from None
    url = URL.create(driver, username=p.get("user") or None, password=p.get("password") or None, host=p["host"], port=port, database=p["database"])
    return create_engine(url, connect_args={"connect_timeout": 10})


def _friendly(e: Exception) -> UserError:
    text = str(getattr(e, "orig", None) or e).strip().split("\n")[0]
    return UserError(f"The database answered: {text[:300]}")


def tables(p: dict[str, Any]) -> list[str]:
    from sqlalchemy import inspect
    from sqlalchemy.exc import SQLAlchemyError

    engine = _engine(p)
    try:
        look = inspect(engine)
        return sorted([*look.get_table_names(), *look.get_view_names()])
    except (SQLAlchemyError, OSError) as e:
        raise _friendly(e) from None
    finally:
        engine.dispose()


def fetch(p: dict[str, Any]) -> pd.DataFrame:
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError

    engine = _engine(p)
    query = (p.get("query") or "").strip()
    try:
        with engine.connect() as con:
            if not query:
                if not p.get("table"):
                    raise UserError("Choose a table or write a query.")
                query = f"SELECT * FROM {engine.dialect.identifier_preparer.quote(p['table'])}"
            return pd.read_sql(text(query), con)
    except (SQLAlchemyError, OSError) as e:
        raise _friendly(e) from None
    finally:
        engine.dispose()
