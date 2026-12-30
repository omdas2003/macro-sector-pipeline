# Macro Sector Pipeline

![Daily ETL](https://github.com/YOUR-USERNAME/macro-sector-pipeline/actions/workflows/etl.yml/badge.svg)

An end-to-end data pipeline and dashboard that compares how US and Canadian sector ETFs have performed across Bank of Canada interest-rate regimes.

**Live dashboard:** [ADD STREAMLIT LINK HERE]

## What it does

1. **Extract**: downloads about five years of daily prices for sector ETFs and two benchmarks (XLK, XLF, XLE, XLV, SPY, XIU.TO) from Yahoo Finance via `yfinance`, and the Bank of Canada target overnight rate from the Bank of Canada Valet API.
2. **Transform** (`pandas`, `numpy`): cleans and aligns the two sources, labels each day with a rate regime (hiking / cutting / hold), and computes daily returns, cumulative return, 30-day rolling volatility, 90-day rolling Sharpe ratio, and drawdown.
3. **Load** (`SQLAlchemy`, SQLite): writes a small star schema: `dim_assets`, `fact_macro`, and `fact_market_metrics`, with primary and foreign keys. The load is a full refresh, so it can be re-run safely.
4. **Test and refresh**: `pytest` data-quality checks run on every refresh, and a GitHub Actions workflow re-runs the pipeline on weekdays and commits the updated database.
5. **Dashboard** (`Streamlit`, `Plotly`): sector performance, drawdowns, returns by rate regime, correlations, and a risk/return scorecard, with filters for date range, region, and ticker.

## Architecture

```
Yahoo Finance (yfinance) --\
                            >-- src/extract.py --> data/raw/*.csv
Bank of Canada Valet API --/
                                     |
                              src/transform.py --> data/processed/*.csv
                                     |
                                src/load.py --> data/macro_sector.db (SQLite star schema)
                                     |
                                  app.py --> Streamlit dashboard

.github/workflows/etl.yml: runs extract -> transform -> load -> pytest on weekdays
```

## Run it locally

```bash
git clone https://github.com/YOUR-USERNAME/macro-sector-pipeline.git
cd macro-sector-pipeline
python -m venv venv
venv\Scripts\activate          # Windows; on macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

python src/extract.py
python src/transform.py
python src/load.py
pytest
streamlit run app.py
```

Run all commands from the repository root.

## Key findings

> [ADD 2-3 SENTENCES FROM YOUR OWN ANALYSIS, e.g. which sector held up best in each regime, with the numbers shown in the dashboard.]

## Known limitations

- Prices come from `yfinance`, an unofficial wrapper around Yahoo Finance, so availability and adjustments can change.
- The window covers about five years, which includes only one completed hiking cycle and one cutting cycle. Differences between regimes are descriptive and not statistically tested.
- A regime stays "Hiking" or "Cutting" until the opposite move happens, so long pauses between moves are labelled with the previous regime.
- US ETFs (USD) and XIU.TO (CAD) are not currency-adjusted, and the Sharpe ratio uses the Bank of Canada rate as the risk-free rate for all tickers.
- If the Bank of Canada API fails, the extract step falls back to the US 10-year Treasury yield and records that in `rate_source`.
- Only four sector ETFs and two benchmarks are covered.

## Project structure

```
app.py                      Streamlit dashboard
src/extract.py              API downloads
src/transform.py            cleaning, regimes, risk metrics
src/load.py                 SQLite schema and load
tests/test_pipeline.py      data-quality tests
data/macro_sector.db        committed database used by the dashboard
.github/workflows/etl.yml   scheduled refresh
```
