import os
import pandas as pd
from sqlalchemy import create_engine, text

PROCESSED_DATA_DIR = os.path.join("data", "processed")
DB_PATH = os.path.join("data", "macro_sector.db")
DB_URL = f"sqlite:///{DB_PATH}"


def get_engine():
    """Creates and returns a SQLAlchemy engine connected to our SQLite database."""
    return create_engine(DB_URL)


def create_tables(engine):
    """Creates normalized dimension and fact tables with primary and foreign keys."""
    print("Initializing relational database schema...")
    with engine.begin() as conn:
        # Enable foreign key support in SQLite
        conn.execute(text("PRAGMA foreign_keys = ON;"))

        # 1. Dimension Table: Asset Metadata
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS dim_assets (
                ticker TEXT PRIMARY KEY,
                sector TEXT NOT NULL,
                region TEXT NOT NULL,
                asset_type TEXT NOT NULL
            );
        """))

        # 2. Fact Table: Daily Macroeconomic Indicators
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS fact_macro (
                date TEXT PRIMARY KEY,
                policy_rate REAL NOT NULL,
                rate_change_bps REAL,
                monetary_regime TEXT,
                rate_source TEXT
            );
        """))

        # 3. Fact Table: Daily Market Prices & Risk Metrics
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS fact_market_metrics (
                date TEXT NOT NULL,
                ticker TEXT NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL NOT NULL,
                volume INTEGER,
                daily_return REAL,
                cumulative_return REAL,
                rolling_vol_30d REAL,
                rolling_sharpe_90d REAL,
                running_max REAL,
                drawdown REAL,
                PRIMARY KEY (date, ticker),
                FOREIGN KEY (ticker) REFERENCES dim_assets(ticker),
                FOREIGN KEY (date) REFERENCES fact_macro(date)
            );
        """))


def load_data():
    """Loads cleaned CSV datasets into the SQLite star schema idempotently."""
    engine = get_engine()
    create_tables(engine)

    prices_path = os.path.join(PROCESSED_DATA_DIR, "sector_metrics_clean.csv")
    macro_path = os.path.join(PROCESSED_DATA_DIR, "macro_daily_clean.csv")

    prices_df = pd.read_csv(prices_path)
    macro_df = pd.read_csv(macro_path)

    # 1. Prepare and load dim_assets
    print("Loading dim_assets...")
    assets_df = prices_df[["Ticker", "Sector"]].drop_duplicates().copy()
    assets_df.columns = ["ticker", "sector"]
    assets_df["region"] = assets_df["ticker"].apply(lambda t: "Canada" if t.endswith(".TO") else "US")
    assets_df["asset_type"] = assets_df["sector"].apply(lambda s: "Benchmark" if "Benchmark" in s else "Sector ETF")

    # 2. Prepare and load fact_macro
    print("Loading fact_macro...")
    macro_clean = macro_df[[
        "Date", "Policy_Rate", "Rate_Change_Bps", "Monetary_Regime", "Rate_Source"
    ]].copy()
    macro_clean.columns = ["date", "policy_rate", "rate_change_bps", "monetary_regime", "rate_source"]

    # 3. Prepare and load fact_market_metrics
    print("Loading fact_market_metrics...")
    market_clean = prices_df[[
        "Date", "Ticker", "Open", "High", "Low", "Close", "Volume",
        "Daily_Return", "Cumulative_Return", "Rolling_Vol_30D",
        "Rolling_Sharpe_90D", "Running_Max", "Drawdown"
    ]].copy()
    market_clean.columns = [
        "date", "ticker", "open", "high", "low", "close", "volume",
        "daily_return", "cumulative_return", "rolling_vol_30d",
        "rolling_sharpe_90d", "running_max", "drawdown"
    ]

    # Idempotent refresh: clear child table first, then parent tables, and reload cleanly
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM fact_market_metrics;"))
        conn.execute(text("DELETE FROM fact_macro;"))
        conn.execute(text("DELETE FROM dim_assets;"))

    assets_df.to_sql("dim_assets", con=engine, if_exists="append", index=False)
    macro_clean.to_sql("fact_macro", con=engine, if_exists="append", index=False)
    market_clean.to_sql("fact_market_metrics", con=engine, if_exists="append", index=False)

    # 4. Run a quick verification query to confirm row counts and joins work
    with engine.connect() as conn:
        asset_count = conn.execute(text("SELECT COUNT(*) FROM dim_assets;")).scalar()
        macro_count = conn.execute(text("SELECT COUNT(*) FROM fact_macro;")).scalar()
        market_count = conn.execute(text("SELECT COUNT(*) FROM fact_market_metrics;")).scalar()

    print("\nDatabase verification:")
    print(f"  -> dim_assets:          {asset_count} rows")
    print(f"  -> fact_macro:          {macro_count} rows")
    print(f"  -> fact_market_metrics: {market_count} rows")
    print(f"Database saved successfully at: {DB_PATH}")


if __name__ == "__main__":
    load_data()
    print("Load complete!")
