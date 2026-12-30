import os
import numpy as np
import pandas as pd

RAW_DATA_DIR = os.path.join("data", "raw")
PROCESSED_DATA_DIR = os.path.join("data", "processed")
TRADING_DAYS_PER_YEAR = 252


def ensure_directories():
    """Creates the processed data directory if it doesn't exist."""
    os.makedirs(PROCESSED_DATA_DIR, exist_ok=True)


def transform_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cleans raw market and macro data and engineers financial risk/return metrics."""
    print("Loading raw datasets...")
    prices_path = os.path.join(RAW_DATA_DIR, "market_prices_raw.csv")
    macro_path = os.path.join(RAW_DATA_DIR, "boc_rate_raw.csv")

    prices_df = pd.read_csv(prices_path)
    macro_df = pd.read_csv(macro_path)

    # 1. Standardize Date columns and sort chronologically
    prices_df["Date"] = pd.to_datetime(prices_df["Date"]).dt.tz_localize(None)
    macro_df["Date"] = pd.to_datetime(macro_df["Date"]).dt.tz_localize(None)

    prices_df = prices_df.sort_values(["Ticker", "Date"]).drop_duplicates(subset=["Ticker", "Date"])
    macro_df = macro_df.sort_values("Date").drop_duplicates(subset=["Date"])

    # 2. Engineer Macro Regime features (Rate Hike vs. Cut vs. Hold)
    macro_df["Rate_Change_Bps"] = (macro_df["Policy_Rate"].diff() * 100).round(0).fillna(0)
    
    # Track the active monetary regime based on the last non-zero rate move
    regime = []
    current_regime = "Hold / Initial"
    for change in macro_df["Rate_Change_Bps"]:
        if change > 0:
            current_regime = "Hiking Cycle"
        elif change < 0:
            current_regime = "Cutting Cycle"
        regime.append(current_regime)
    macro_df["Monetary_Regime"] = regime

    # 3. Merge market prices with macro data (forward-fill rates across US/CA holiday gaps)
    all_dates = pd.DataFrame({"Date": pd.date_range(prices_df["Date"].min(), prices_df["Date"].max(), freq="D")})
    macro_daily = pd.merge(all_dates, macro_df, on="Date", how="left")
    macro_daily["Policy_Rate"] = macro_daily["Policy_Rate"].ffill().bfill()
    macro_daily["Rate_Source"] = macro_daily["Rate_Source"].ffill().bfill()
    macro_daily["Monetary_Regime"] = macro_daily["Monetary_Regime"].ffill().bfill()
    macro_daily["Rate_Change_Bps"] = macro_daily["Rate_Change_Bps"].fillna(0)

    merged_df = pd.merge(prices_df, macro_daily, on="Date", how="left")

    # 4. Calculate Financial Metrics per Ticker
    print("Calculating returns, rolling volatility, Sharpe ratios, and drawdowns...")
    transformed_groups = []

    for ticker, group in merged_df.groupby("Ticker", sort=False):
        g = group.copy().sort_values("Date")

        # Daily percentage return
        g["Daily_Return"] = g["Close"].pct_change().fillna(0)

        # Cumulative return from start of period
        g["Cumulative_Return"] = (1 + g["Daily_Return"]).cumprod() - 1

        # 30-day annualized rolling volatility
        g["Rolling_Vol_30D"] = g["Daily_Return"].rolling(window=30).std() * np.sqrt(TRADING_DAYS_PER_YEAR)

        # 90-day annualized rolling Sharpe ratio using live Policy Rate as risk-free rate
        daily_rf = (g["Policy_Rate"] / 100.0) / TRADING_DAYS_PER_YEAR
        excess_return = g["Daily_Return"] - daily_rf
        rolling_excess_mean = excess_return.rolling(window=90).mean() * TRADING_DAYS_PER_YEAR
        rolling_excess_std = excess_return.rolling(window=90).std() * np.sqrt(TRADING_DAYS_PER_YEAR)
        g["Rolling_Sharpe_90D"] = np.where(rolling_excess_std > 0, rolling_excess_mean / rolling_excess_std, np.nan)

        # Running peak and Drawdown (%)
        g["Running_Max"] = g["Close"].cummax()
        g["Drawdown"] = (g["Close"] / g["Running_Max"]) - 1.0

        transformed_groups.append(g)

    final_df = pd.concat(transformed_groups, ignore_index=True)

    # Format Date back to clean YYYY-MM-DD string for SQL/CSV compatibility
    final_df["Date"] = final_df["Date"].dt.strftime("%Y-%m-%d")
    macro_daily["Date"] = macro_daily["Date"].dt.strftime("%Y-%m-%d")

    # 5. Save cleaned datasets
    clean_prices_path = os.path.join(PROCESSED_DATA_DIR, "sector_metrics_clean.csv")
    clean_macro_path = os.path.join(PROCESSED_DATA_DIR, "macro_daily_clean.csv")

    final_df.to_csv(clean_prices_path, index=False)
    macro_daily.to_csv(clean_macro_path, index=False)

    print(f"Saved {len(final_df)} transformed market rows to {clean_prices_path}")
    print(f"Saved {len(macro_daily)} aligned macro rows to {clean_macro_path}")
    return final_df, macro_daily


if __name__ == "__main__":
    ensure_directories()
    transform_data()
    print("Transformation complete!")
