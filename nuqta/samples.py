"""Made-up datasets for trying the app. They contain typical mistakes on purpose."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SAMPLES = {
    "orders": {"name": "Shop orders", "file": "shop_orders.csv", "about": "A messy online shop: gaps, duplicates, mixed spellings, prices as text", "size": "1,224 rows"},
    "staff": {"name": "Staff survey", "file": "staff_survey.csv", "about": "Salaries, teams and satisfaction for comparing groups", "size": "480 rows"},
    "weather": {"name": "Daily weather", "file": "daily_weather.csv", "about": "Three years of daily readings for trends and forecasts", "size": "1,096 rows"},
}


def orders() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    n = 1200
    cities = rng.choice(["Karachi", "Lahore", "Islamabad", "Faisalabad", "Hyderabad", "Multan"], n, p=[0.36, 0.25, 0.14, 0.1, 0.08, 0.07])
    price = {"Clothing": 2400, "Electronics": 18500, "Grocery": 950, "Home": 5200, "Books": 780}
    cat = rng.choice(list(price), n, p=[0.3, 0.14, 0.3, 0.16, 0.1])
    unit = np.array([price[c] for c in cat]) * rng.lognormal(0, 0.35, n)
    qty = rng.integers(1, 7, n)
    day = pd.Timestamp("2025-01-01") + pd.to_timedelta(np.sort((rng.beta(1.5, 1.1, n) * 364).astype(int)), unit="D")
    df = pd.DataFrame({"Order ID": np.arange(10001, 10001 + n), "Order Date": day.strftime("%d/%m/%Y"), "City": cities, "Category": cat, "Unit Price": [f"Rs {v:,.0f}" for v in unit], "Quantity": qty.astype(float),
                       "Payment": rng.choice(["Cash on delivery", "Card", "Wallet"], n, p=[0.6, 0.25, 0.15]), "Customer Age": rng.normal(33, 9.5, n).clip(17, 74).round(), "Rating": rng.choice([1, 2, 3, 4, 5], n, p=[0.05, 0.08, 0.17, 0.4, 0.3]).astype(float),
                       "Returned": rng.choice(["yes", "no"], n, p=[0.09, 0.91])})
    for wrong, right, k in ((" karachi", "Karachi", 22), ("KARACHI", "Karachi", 18), ("lahore ", "Lahore", 20), ("ISLAMABAD", "Islamabad", 9)):
        rows = rng.choice(np.flatnonzero(df["City"] == right), k, replace=False)
        df.loc[rows, "City"] = wrong
    for col, k in (("Customer Age", 96), ("Quantity", 31), ("Rating", 142)):
        df.loc[rng.choice(n, k, replace=False), col] = np.nan
    df.loc[rng.choice(n, 24, replace=False), "Payment"] = "N/A"
    df.loc[rng.choice(n, 5, replace=False), "Quantity"] = [120, 95, 150, 80, 110]
    df["Notes"] = ""
    df.loc[rng.choice(n, 40, replace=False), "Notes"] = "gift wrap"
    return pd.concat([df, df.sample(24, random_state=3)]).sort_values("Order ID", kind="stable")


def staff() -> pd.DataFrame:
    rng = np.random.default_rng(11)
    n = 480
    team = rng.choice(["Sales", "Engineering", "Support", "Finance", "Marketing"], n, p=[0.28, 0.27, 0.22, 0.1, 0.13])
    years = rng.gamma(2.1, 2.4, n).round(1)
    base = pd.Series(team).map({"Sales": 95_000, "Engineering": 165_000, "Support": 72_000, "Finance": 120_000, "Marketing": 104_000}).to_numpy()
    salary = (base * (1 + 0.055 * years) * rng.normal(1, 0.13, n)).round(-2)
    remote = rng.integers(0, 6, n)
    training = rng.poisson(14, n)
    score = (5.2 + 0.32 * remote + 0.05 * training + (salary - salary.mean()) / salary.std() * 0.45 + rng.normal(0, 1.05, n)).clip(1, 10).round(1)
    leave = 1 / (1 + np.exp(1.25 * (score - 5.4)))
    return pd.DataFrame({"employee_id": [f"E{i:04d}" for i in range(1, n + 1)], "team": team, "city": rng.choice(["Karachi", "Lahore", "Remote"], n, p=[0.5, 0.3, 0.2]), "years_here": years, "salary": salary, "remote_days": remote, "training_hours": training, "satisfaction": score,
                         "left_company": np.where(rng.random(n) < leave, "yes", "no")})


def weather() -> pd.DataFrame:
    rng = np.random.default_rng(5)
    day = pd.date_range("2023-01-01", "2025-12-31")
    t = np.arange(len(day))
    season = np.sin((day.day_of_year.to_numpy() - 105) / 365.25 * 2 * np.pi)
    drift = np.zeros(len(day))
    for i in range(1, len(day)):
        drift[i] = 0.7 * drift[i - 1] + rng.normal(0, 0.9)
    high = 32 + 5.2 * season + 0.0006 * t + drift
    monsoon = np.isin(day.month, [7, 8]) * 0.22 + 0.015
    rain = np.where(rng.random(len(day)) < monsoon, rng.gamma(1.1, 14, len(day)), 0)
    return pd.DataFrame({"date": day.strftime("%Y-%m-%d"), "high_c": high.round(1), "low_c": (high - rng.normal(9.5, 1.3, len(day)) + 3 * np.isin(day.month, [6, 7, 8])).round(1), "humidity_pct": (58 + 14 * season + rng.normal(0, 7, len(day))).clip(15, 99).round(), "rain_mm": rain.round(1), "wind_kmh": (15 + 5 * season + rng.normal(0, 3.6, len(day))).clip(2).round(1)})


def write(key: str, folder: Path) -> Path:
    path = folder / SAMPLES[key]["file"]
    {"orders": orders, "staff": staff, "weather": weather}[key]().to_csv(path, index=False)
    return path


def catalog() -> list[dict[str, str]]:
    return [{"id": k, "name": v["name"], "about": v["about"], "size": v["size"]} for k, v in SAMPLES.items()]
