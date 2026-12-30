import os
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

# Define the tickers we want to track (US Sectors + Canadian Benchmark)
TICKERS = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLE": "Energy",
    "XLV": "Healthcare",
    "SPY": "S&P 500 Benchmark",
    "XIU.TO": "TSX 60 Benchmark"
}

RAW_DATA_DIR = os.path.join("data", "raw")


def ensure_directories():
    """Creates the raw data directory if it doesn't exist."""
    os.makedirs(RAW_DATA_DIR, exist_ok=True)


def extract_market_data(years: int = 5) -> pd.DataFrame:
    """Fetches historical daily closing prices from Yahoo Finance."""
    print("Fetching market data from Yahoo Finance...")
    end_date = datetime.today()
    start_date = end_date - timedelta(days=years * 365)

    all_data = []

    for ticker, sector_name in TICKERS.items():
        print(f"  -> Downloading {ticker} ({sector_name})...")
        df = yf.download(
            ticker,
            start=start_date.strftime("%Y-%m-%d"),
            end=end_date.strftime("%Y-%m-%d"),
            progress=False
        )

        if df.empty:
            print(f"  [!] Warning: No data returned for {ticker}")
            continue

        # Flatten multi-index columns if yfinance returns them
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        df = df.reset_index()
        df["Ticker"] = ticker
        df["Sector"] = sector_name
        
        # Keep only the columns we need
        df = df[["Date", "Ticker", "Sector", "Open", "High", "Low", "Close", "Volume"]]
        all_data.append(df)

    combined_df = pd.concat(all_data, ignore_index=True)
    output_path = os.path.join(RAW_DATA_DIR, "market_prices_raw.csv")
    combined_df.to_csv(output_path, index=False)
    print(f"Saved {len(combined_df)} rows of market data to {output_path}\n")
    return combined_df


def extract_boc_policy_rate(years: int = 5) -> pd.DataFrame:
    """Fetches the historical Target for the Overnight Rate from the Bank of Canada API."""
    print("Fetching Bank of Canada Overnight Rate...")
    end_date = datetime.today().strftime("%Y-%m-%d")
    start_date = (datetime.today() - timedelta(days=years * 365)).strftime("%Y-%m-%d")

    # V39079 is the official Bank of Canada series code for the Target Overnight Rate
    domain = "www.bankofcanada.ca"
    base_url = f"https://{domain}/valet/observations/V39079/json"

    params = {
        "start_date": start_date,
        "end_date": end_date
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json"
    }

    try:
        response = requests.get(base_url, params=params, headers=headers, timeout=15)
        response.raise_for_status()
        data = response.json()

        observations = data.get("observations", [])
        records = []

        for obs in observations:
            date_str = obs.get("d")
            rate_val = obs.get("V39079", {}).get("v")
            if date_str and rate_val is not None:
                records.append({
                    "Date": date_str,
                    "Policy_Rate": float(rate_val),
                    "Rate_Source": "BoC_Overnight_Rate"
                })

        if not records:
            raise ValueError("Empty observations returned from Bank of Canada API.")

        macro_df = pd.DataFrame(records)

    except Exception as e:
        print(f"  [!] BoC API warning ({e}). Falling back to US 10-Year Treasury Yield (^TNX)...")
        tnx = yf.download("^TNX", start=start_date, end=end_date, progress=False)
        if isinstance(tnx.columns, pd.MultiIndex):
            tnx.columns = tnx.columns.get_level_values(0)
        tnx = tnx.reset_index()
        macro_df = pd.DataFrame({
            "Date": tnx["Date"].dt.strftime("%Y-%m-%d"),
            "Policy_Rate": tnx["Close"].round(4),
            "Rate_Source": "US_10Y_Treasury_Yield"
        })

    output_path = os.path.join(RAW_DATA_DIR, "boc_rate_raw.csv")
    macro_df.to_csv(output_path, index=False)
    print(f"Saved {len(macro_df)} rows of macro data ({macro_df['Rate_Source'].iloc[0]}) to {output_path}\n")
    return macro_df



if __name__ == "__main__":
    ensure_directories()
    extract_market_data(years=5)
    extract_boc_policy_rate(years=5)
    print("Extraction complete!")

