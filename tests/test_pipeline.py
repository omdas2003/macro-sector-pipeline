import os
import sqlite3
import pandas as pd

DB_PATH = os.path.join("data", "macro_sector.db")


def test_database_exists():
    assert os.path.exists(DB_PATH), "SQLite database file was not created."


def test_tables_populated():
    conn = sqlite3.connect(DB_PATH)
    assets_count = int(pd.read_sql_query("SELECT COUNT(*) AS cnt FROM dim_assets;", conn)["cnt"].squeeze())
    macro_count = int(pd.read_sql_query("SELECT COUNT(*) AS cnt FROM fact_macro;", conn)["cnt"].squeeze())
    market_count = int(pd.read_sql_query("SELECT COUNT(*) AS cnt FROM fact_market_metrics;", conn)["cnt"].squeeze())
    conn.close()

    assert assets_count == 6, f"Expected 6 assets, found {assets_count}"
    assert macro_count > 1000, "Expected >1000 macro rows"
    assert market_count > 5000, "Expected >5000 market rows"


def test_no_null_or_negative_prices():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        "SELECT close, policy_rate FROM fact_market_metrics m JOIN fact_macro mac ON m.date = mac.date;",
        conn
    )
    conn.close()

    assert df["close"].isna().sum() == 0, "Found null closing prices"
    assert (df["close"] <= 0).sum() == 0, "Found zero or negative closing prices"
    assert df["policy_rate"].isna().sum() == 0, "Found null policy rates"
