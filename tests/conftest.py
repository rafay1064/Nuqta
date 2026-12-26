import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nuqta.server import create_app
from nuqta.workspace import Workspace


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "home")


@pytest.fixture
def client(ws):
    with TestClient(create_app(ws), base_url="http://localhost", headers={"x-nuqta": "1"}) as c:
        yield c


@pytest.fixture
def mixed():
    """A frame with every kind of column, gaps, awkward names and awkward values."""
    n = 60
    rng = np.random.default_rng(1)
    df = pd.DataFrame({
        "id": range(1, n + 1),
        "city": rng.choice(["Karachi", " karachi", "Lahore", "Multan"], n),
        "team name": rng.choice(["A", "B"], n),
        "price": rng.normal(100, 20, n).round(2),
        "qty": rng.integers(1, 9, n),
        "it's odd": rng.normal(5, 1, n),
        "text price": [f"Rs {v:,.0f}" for v in rng.normal(2000, 300, n)],
        "when": pd.date_range("2024-01-15", periods=n, freq="9D"),
        "until": pd.date_range("2024-01-20", periods=n, freq="10D"),
        "date text": pd.date_range("2024-01-15", periods=n, freq="D").strftime("%d/%m/%Y"),
        "member": rng.choice([True, False], n),
        "tags": rng.choice(["red, blue", "green", "blue"], n),
        "notes": rng.choice(["Call 0300-1234567 now", "mail a.b@c.com (vip)", "ok 12.5 kg"], n),
    })
    df.loc[[2, 5, 9], "price"] = np.nan
    df.loc[[3, 4], "city"] = None
    df.loc[[7], "when"] = pd.NaT
    df.loc[[8], "price"] = 900.0
    df.loc[[1], "tags"] = "N/A"
    return pd.concat([df, df.iloc[[0]]], ignore_index=True)
