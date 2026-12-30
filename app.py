import os
import sqlite3
import subprocess
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

DB_PATH = os.path.join("data", "macro_sector.db")
TRADING_DAYS_PER_YEAR = 252

st.set_page_config(
    page_title="North American Macro & Sector Rotation Dashboard",
    page_icon="📈",
    layout="wide"
)


@st.cache_data(ttl=3600)
def load_sql_data() -> pd.DataFrame:
    """Queries the SQLite star schema via a relational JOIN across fact and dimension tables."""
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()

    conn = sqlite3.connect(DB_PATH)
    query = """
        SELECT
            m.date,
            m.ticker,
            a.sector,
            a.region,
            a.asset_type,
            m.close,
            m.volume,
            m.daily_return,
            m.cumulative_return,
            m.rolling_vol_30d,
            m.rolling_sharpe_90d,
            m.drawdown,
            mac.policy_rate,
            mac.rate_change_bps,
            mac.monetary_regime,
            mac.rate_source
        FROM fact_market_metrics m
        INNER JOIN dim_assets a ON m.ticker = a.ticker
        INNER JOIN fact_macro mac ON m.date = mac.date
        ORDER BY m.date ASC, m.ticker ASC;
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    df["date"] = pd.to_datetime(df["date"])
    return df


def run_etl_pipeline():
    """Executes Extract -> Transform -> Load sequentially and clears dashboard cache."""
    scripts = ["src/extract.py", "src/transform.py", "src/load.py"]
    for script in scripts:
        result = subprocess.run(["python", script], capture_output=True, text=True)
        if result.returncode != 0:
            st.error(f"Pipeline failed at `{script}`:\n{result.stderr}")
            return False
    st.cache_data.clear()
    return True


# --- Header ---
st.title("📈 North American Macro & Sector Rotation Pipeline")
st.markdown(
    "End-to-end ETL pipeline analyzing **US & Canadian sector performance** across **Bank of Canada monetary policy cycles**."
)

df = load_sql_data()

if df.empty:
    st.warning("Database not found or empty. Click below to run the initial ETL pipeline.")
    if st.button("Run ETL Pipeline Now"):
        with st.spinner("Running Extract -> Transform -> Load..."):
            if run_etl_pipeline():
                st.success("Pipeline completed! Reloading dashboard...")
                st.rerun()
    st.stop()

# --- Sidebar Controls ---
st.sidebar.header("Filter Controls")

min_date = df["date"].min().date()
max_date = df["date"].max().date()

date_range = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

regions = st.sidebar.multiselect(
    "Region",
    options=sorted(df["region"].unique()),
    default=sorted(df["region"].unique())
)

available_tickers = df[df["region"].isin(regions)]["ticker"].unique().tolist()
selected_tickers = st.sidebar.multiselect(
    "Select Tickers / Benchmarks",
    options=available_tickers,
    default=available_tickers
)

st.sidebar.divider()
if st.sidebar.button("🔄 Refresh Live Data (Run ETL)"):
    with st.spinner("Fetching fresh market & Bank of Canada data..."):
        if run_etl_pipeline():
            st.sidebar.success("Database updated!")
            st.rerun()

# Validate date selection
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_dt, end_dt = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
else:
    start_dt, end_dt = pd.to_datetime(min_date), pd.to_datetime(max_date)

filtered_df = df[
    (df["date"] >= start_dt) &
    (df["date"] <= end_dt) &
    (df["ticker"].isin(selected_tickers))
].copy()

if filtered_df.empty:
    st.warning("No data matches your current filter selection. Please select at least one ticker and valid date range.")
    st.stop()

# Re-base cumulative return dynamically to the start of the selected date range
filtered_df["period_cum_return"] = (
    filtered_df.groupby("ticker")["daily_return"]
    .transform(lambda r: (1 + r).cumprod() - 1)
)
filtered_df["label"] = filtered_df["ticker"] + " (" + filtered_df["sector"] + ")"

# --- Top KPI Metrics Row ---
latest_period_returns = filtered_df.groupby("label")["period_cum_return"].last()
best_asset = latest_period_returns.idxmax()
best_return = latest_period_returns.max()

latest_rate = filtered_df.sort_values("date")["policy_rate"].iloc[-1]
latest_regime = filtered_df.sort_values("date")["monetary_regime"].iloc[-1]
avg_vol = filtered_df["rolling_vol_30d"].mean()
worst_dd = filtered_df["drawdown"].min()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Top Performer (Selected Window)", best_asset.split(" ")[0], f"{best_return:.2%}")
col2.metric("Latest Policy Rate", f"{latest_rate:.2f}%", latest_regime)
col3.metric("Avg 30D Annualized Volatility", f"{avg_vol:.2%}")
col4.metric("Max Peak-to-Trough Drawdown", f"{worst_dd:.2%}")

st.divider()

# --- Main Analytical Tabs ---
tab1, tab2, tab3 = st.tabs([
    "📊 Sector Performance & Drawdowns",
    "🏦 Macro Regime & Rate Sensitivity",
    "🧮 Risk-Return Summary Table"
])

with tab1:
    st.subheader("Cumulative Return Comparison (Re-indexed to Window Start)")
    fig_cum = px.line(
        filtered_df,
        x="date",
        y="period_cum_return",
        color="label",
        labels={"period_cum_return": "Cumulative Return", "date": "Date", "label": "Asset"},
        template="plotly_white"
    )
    fig_cum.update_yaxes(tickformat=".0%")
    fig_cum.update_layout(hovermode="x unified", legend_title_text="")
    st.plotly_chart(fig_cum, width="stretch")

    st.subheader("Historical Drawdown (Downside Risk from Peak)")
    fig_dd = px.area(
        filtered_df,
        x="date",
        y="drawdown",
        color="label",
        labels={"drawdown": "Drawdown", "date": "Date", "label": "Asset"},
        template="plotly_white"
    )
    fig_dd.update_yaxes(tickformat=".0%")
    fig_dd.update_layout(hovermode="x unified", legend_title_text="")
    st.plotly_chart(fig_dd, width="stretch")

with tab2:
    st.subheader("Sector Returns vs. Policy Interest Rate Trajectory")
    fig_macro = make_subplots(specs=[[{"secondary_y": True}]])

    for label, group in filtered_df.groupby("label"):
        fig_macro.add_trace(
            go.Scatter(
                x=group["date"],
                y=group["period_cum_return"],
                name=label,
                mode="lines"
            ),
            secondary_y=False
        )

    macro_series = filtered_df[["date", "policy_rate"]].drop_duplicates().sort_values("date")
    fig_macro.add_trace(
        go.Scatter(
            x=macro_series["date"],
            y=macro_series["policy_rate"],
            name="Policy Rate (%)",
            line=dict(color="black", width=3, dash="dash")
        ),
        secondary_y=True
    )

    fig_macro.update_yaxes(title_text="Cumulative Return", tickformat=".0%", secondary_y=False)
    fig_macro.update_yaxes(title_text="Policy Rate (%)", ticksuffix="%", secondary_y=True)
    fig_macro.update_layout(template="plotly_white", hovermode="x unified")
    st.plotly_chart(fig_macro, width="stretch")

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Annualized Return by Monetary Regime")
        regime_perf = (
            filtered_df.groupby(["monetary_regime", "ticker"])["daily_return"]
            .mean()
            .mul(TRADING_DAYS_PER_YEAR)
            .reset_index()
            .rename(columns={"daily_return": "annualized_return"})
        )
        fig_regime = px.bar(
            regime_perf,
            x="ticker",
            y="annualized_return",
            color="monetary_regime",
            barmode="group",
            labels={"annualized_return": "Annualized Return", "ticker": "Ticker", "monetary_regime": "Regime"},
            template="plotly_white"
        )
        fig_regime.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig_regime, width="stretch")

    with col_right:
        st.subheader("Daily Return Correlation Matrix")
        pivot_returns = filtered_df.pivot(index="date", columns="ticker", values="daily_return")
        corr_matrix = pivot_returns.corr()
        fig_corr = px.imshow(
            corr_matrix,
            text_auto=".2f",
            color_continuous_scale="RdBu_r",
            zmin=-1,
            zmax=1,
            template="plotly_white"
        )
        st.plotly_chart(fig_corr, width="stretch")

with tab3:
    st.subheader("Quantitative Risk & Performance Scorecard")
    summary_rows = []
    for (ticker, sector, region), group in filtered_df.groupby(["ticker", "sector", "region"]):
        ann_return = group["daily_return"].mean() * TRADING_DAYS_PER_YEAR
        ann_vol = group["daily_return"].std() * np.sqrt(TRADING_DAYS_PER_YEAR)
        avg_rf = (group["policy_rate"] / 100.0).mean()
        sharpe = (ann_return - avg_rf) / ann_vol if ann_vol > 0 else np.nan
        max_dd = group["drawdown"].min()
        total_ret = group["period_cum_return"].iloc[-1]

        summary_rows.append({
            "Ticker": ticker,
            "Sector": sector,
            "Region": region,
            "Total Return": f"{total_ret:.2%}",
            "Annualized Return": f"{ann_return:.2%}",
            "Annualized Volatility": f"{ann_vol:.2%}",
            "Sharpe Ratio": round(sharpe, 2),
            "Max Drawdown": f"{max_dd:.2%}"
        })

    summary_df = pd.DataFrame(summary_rows)
    st.dataframe(summary_df, width="stretch", hide_index=True)

    with st.expander("Preview Raw SQL Joined Records (Latest 50 Rows)"):
        st.dataframe(
            filtered_df.sort_values("date", ascending=False).head(50),
            width="stretch",
            hide_index=True
        )
