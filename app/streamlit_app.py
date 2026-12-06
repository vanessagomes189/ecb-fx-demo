from __future__ import annotations

from pathlib import Path
from statistics import mean, stdev
from typing import Any

import altair as alt
import pyarrow.parquet as pq
import streamlit as st

import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ecb_fx.analytics import compare_against_baseline, filter_by_currency, summarize_series

BACKFILL_DIR = Path("data/backfill")
CURRENCIES = ["USD", "GBP", "BRL", "CHF", "CNY", "JPY"]


def get_available_periods(backfill_dir: Path) -> list[str]:
    if not backfill_dir.exists():
        return []

    periods: set[str] = set()
    for file_path in backfill_dir.glob("ecb_rates_????-??.parquet"):
        period = file_path.stem.removeprefix("ecb_rates_")
        parts = period.split("-")
        if len(parts) == 2 and all(part.isdigit() for part in parts):
            periods.add(period)

    return sorted(periods, reverse=True)


def load_local_parquet_file(file_path: Path) -> list[dict[str, Any]]:
    if not file_path.exists():
        return []
    table = pq.read_table(file_path)
    return table.to_pylist()


def metrics_to_table(data: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "Metric": str(key).replace("_", " ").capitalize(),
            "Value": "—" if val is None else str(val),
        }
        for key, val in data.items()
    ]


def generate_business_insights(
    target_points: list[Any],
    baseline_points: list[Any],
    comparison: dict[str, Any],
    currency: str,
    transaction_amount: float = 10_000,
) -> dict[str, Any]:
    target_rates = [float(p.exchange_rate) for p in target_points]
    baseline_rates = [float(p.exchange_rate) for p in baseline_points]

    target_mean = mean(target_rates)
    baseline_mean = mean(baseline_rates)

    target_volatility = stdev(target_rates) if len(target_rates) > 1 else None
    baseline_volatility = stdev(baseline_rates) if len(baseline_rates) > 1 else None

    if baseline_mean == 0:
        movement_pct = None
    else:
        movement_pct = ((target_mean - baseline_mean) / baseline_mean) * 100

    if movement_pct is None:
        movement = "Insufficient data to determine currency movement."
    elif movement_pct > 0:
        movement = (
            f"The euro appreciated against {currency} by "
            f"{movement_pct:.2f}% compared with the baseline average."
        )
    elif movement_pct < 0:
        movement = (
            f"The euro depreciated against {currency} by "
            f"{abs(movement_pct):.2f}% compared with the baseline average."
        )
    else:
        movement = f"The EUR/{currency} exchange rate remained stable."

    if target_volatility is None or baseline_volatility is None:
        volatility = "Insufficient data to compare volatility."
        volatility_change = None
    elif baseline_volatility == 0:
        volatility = "Baseline volatility is zero; comparison is unavailable."
        volatility_change = None
    else:
        volatility_change = ((target_volatility - baseline_volatility) / baseline_volatility) * 100

        if volatility_change > 0:
            volatility = f"Exchange rate volatility increased by {volatility_change:.2f}% compared with the baseline."
        elif volatility_change < 0:
            volatility = (
                f"Exchange rate volatility decreased by {abs(volatility_change):.2f}% compared with the baseline."
            )
        else:
            volatility = "Exchange rate volatility remained unchanged."

    # ECB rates represent units of foreign currency per EUR.
    baseline_cost = transaction_amount / baseline_mean
    target_cost = transaction_amount / target_mean
    potential_saving = baseline_cost - target_cost

    return {
        "movement": movement,
        "movement_pct": movement_pct,
        "volatility": volatility,
        "volatility_change": volatility_change,
        "target_volatility": target_volatility,
        "baseline_volatility": baseline_volatility,
        "baseline_cost": baseline_cost,
        "target_cost": target_cost,
        "potential_saving": potential_saving,
        "transaction_amount": transaction_amount,
        "target_mean": target_mean,
        "baseline_mean": baseline_mean,
    }


def main() -> None:
    st.set_page_config(
        page_title="ECB — Exchange Rate Monitor",
        layout="wide",
    )
    st.title("ECB — Exchange Rate Monitor")
    st.caption("Monthly EUR exchange rate comparison for business managers.")

    available_periods = get_available_periods(BACKFILL_DIR)
    if not available_periods:
        st.warning("No local Parquet files found under data/backfill/.")
        return

    default_target_idx = 0
    default_baseline_idx = 1 if len(available_periods) > 1 else 0

    col1, col2, col3 = st.columns(3)
    with col1:
        currency = st.selectbox("Quote currency", CURRENCIES, index=0)
    with col2:
        target_code = st.selectbox("Target period", available_periods, index=default_target_idx)
    with col3:
        baseline_code = st.selectbox("Baseline period", available_periods, index=default_baseline_idx)

    target_file = BACKFILL_DIR / f"ecb_rates_{target_code}.parquet"
    baseline_file = BACKFILL_DIR / f"ecb_rates_{baseline_code}.parquet"

    try:
        target_rows = load_local_parquet_file(target_file)
        baseline_rows = load_local_parquet_file(baseline_file)
    except Exception as exc:
        st.error(f"Failed to read local Parquet data: {exc}")
        return

    target_points = filter_by_currency(target_rows, currency)
    baseline_points = filter_by_currency(baseline_rows, currency)

    if not target_points or not baseline_points:
        st.warning(
            f"Missing local monthly data for EUR/{currency} ({target_code} vs. {baseline_code}). "
            "Check that Parquet files exist under data/backfill/."
        )
        return

    comparison = compare_against_baseline(target_points, baseline_points)
    target_summary = summarize_series(target_points)

    # 1. Executive Snapshot
    st.divider()
    st.subheader(f"Executive Snapshot — EUR/{currency}: {target_code} vs. {baseline_code}")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(
        f"{target_code} close",
        comparison["current_rate"] if comparison["current_rate"] is not None else "—",
        help=f"Latest daily EUR/{currency} reference rate recorded in {target_code}.",
    )
    m2.metric(
        f"Vs. {baseline_code} avg",
        f"{comparison['pct_vs_baseline_mean']}%" if comparison["pct_vs_baseline_mean"] is not None else "—",
        help=(f"Percentage difference between the {target_code} average rate and the {baseline_code} average rate."),
    )
    m3.metric(
        f"Vs. {baseline_code} close",
        f"{comparison['pct_vs_baseline_close']}%" if comparison["pct_vs_baseline_close"] is not None else "—",
        help=(f"Percentage difference between the {target_code} closing rate and the {baseline_code} closing rate."),
    )
    m4.metric(
        f"{baseline_code} volatility",
        comparison["baseline_volatility"] if comparison["baseline_volatility"] is not None else "—",
        help="Reported as sample standard deviation over the baseline month.",
    )

    # 2. Daily movement
    st.divider()
    st.subheader(f"Daily movement — {target_code}")
    chart_col, table_col = st.columns([2, 1], gap="large")

    chart_data: list[dict[str, Any]] = []
    previous_rate: float | None = None

    for p in target_points:
        current_rate = float(p.exchange_rate)
        if previous_rate is None or previous_rate == 0:
            daily_pct_str = "—"
        else:
            daily_pct = ((current_rate - previous_rate) / previous_rate) * 100
            daily_pct_str = f"{daily_pct:+.2f}%"

        chart_data.append(
            {
                "Reference date": p.reference_date,
                "Exchange rate": current_rate,
                "Daily %": daily_pct_str,
            }
        )
        previous_rate = current_rate

    with chart_col:
        dates_list = [row["Reference date"] for row in chart_data]
        step_ticks = dates_list[::5]

        base_chart = alt.Chart(alt.Data(values=chart_data)).encode(
            x=alt.X(
                "Reference date:N",
                title="Reference date",
                axis=alt.Axis(
                    values=step_ticks,
                    labelAngle=-35,
                ),
            ),
            y=alt.Y(
                "Exchange rate:Q",
                title=f"EUR/{currency}",
                scale=alt.Scale(zero=False),
            ),
            tooltip=[
                "Reference date:N",
                alt.Tooltip("Exchange rate:Q", format=".6f"),
            ],
        )
        line = base_chart.mark_line(color="#10b981", strokeWidth=2.5, opacity=1)
        points = base_chart.mark_point(
            color="#DB9D00",
            filled=True,
            fillOpacity=1,
            opacity=1,
            size=65,
        )
        chart = (line + points).properties(height=340)
        st.altair_chart(chart, use_container_width=True)

    with table_col:
        st.dataframe(
            chart_data,
            use_container_width=True,
            hide_index=True,
            height=340,
            column_config={
                "Exchange rate": st.column_config.NumberColumn(format="%.6f"),
                "Daily %": st.column_config.TextColumn(
                    "Daily %",
                    help="Percentage change compared to the previous trading day in the selected period.",
                ),
            },
        )

    # 3. Business Insights & Cost Simulation
    st.divider()
    st.subheader("Business Insights")

    input_col, _spacer = st.columns([1, 3])
    with input_col:
        transaction_amount = st.number_input(
            f"Simulated transaction amount ({currency})",
            min_value=100.0,
            value=10_000.0,
            step=1_000.0,
            help=(
                f"Minimum simulated amount is 100.00 {currency}. Entering a lower value automatically clamps to 100.00."
            ),
        )

    insights = generate_business_insights(
        target_points,
        baseline_points,
        comparison,
        currency,
        transaction_amount,
    )

    movement_pct = insights["movement_pct"]
    if movement_pct is None:
        movement_value, movement_delta = "N/A", "Insufficient data"
    elif movement_pct > 0:
        movement_value, movement_delta = f"+{movement_pct:.2f}%", "EUR appreciated"
    elif movement_pct < 0:
        movement_value, movement_delta = f"{movement_pct:.2f}%", "EUR depreciated"
    else:
        movement_value, movement_delta = "0.00%", "Unchanged"

    volatility_change = insights["volatility_change"]
    if volatility_change is None:
        volatility_value, volatility_delta = "N/A", "Insufficient data"
    elif volatility_change > 0:
        volatility_value, volatility_delta = f"+{volatility_change:.2f}%", "Increased volatility"
    elif volatility_change < 0:
        volatility_value, volatility_delta = f"{volatility_change:.2f}%", "Decreased volatility"
    else:
        volatility_value, volatility_delta = "0.00%", "Unchanged"

    saving = insights["potential_saving"]
    saving_formatted = f"-€{abs(saving):,.2f}" if saving < 0 else f"€{saving:,.2f}"
    if saving > 0:
        impact_status = "Potential saving"
    elif saving < 0:
        impact_status = "Additional cost"
    else:
        impact_status = "No change"

    insight_col1, insight_col2, insight_col3 = st.columns(3)
    insight_col1.metric(
        "Currency movement",
        movement_value,
        delta=movement_delta,
        help=(
            "Percentage change between the target period average EUR exchange rate "
            "and the baseline period average rate. Positive values indicate EUR appreciation; "
            "negative values indicate depreciation."
        ),
    )
    insight_col2.metric(
        "Exchange rate volatility",
        volatility_value,
        delta=volatility_delta,
        delta_color="inverse",
        help=(
            "Percentage change in the standard deviation of daily exchange rates "
            "compared with the baseline period. An increase indicates greater variability."
        ),
    )
    insight_col3.metric(
        "Potential business impact",
        saving_formatted,
        delta=impact_status,
        help=(
            "Difference between the simulated transaction cost in the baseline period "
            "and the target period. Positive savings indicate a lower EUR cost."
        ),
    )

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
    st.divider()

    impact_col1, impact_col2, impact_col3 = st.columns(3)
    impact_col1.metric(
        "Baseline cost (EUR)",
        f"€{insights['baseline_cost']:,.2f}",
    )
    impact_col2.metric(
        "Target cost (EUR)",
        f"€{insights['target_cost']:,.2f}",
    )
    impact_col3.metric(
        "Potential saving (EUR)",
        saving_formatted,
        delta=f"{saving:+,.2f} EUR",
    )

    st.caption(
        f"Simulation based on the average EUR/{currency} exchange rate "
        f"for {baseline_code} and {target_code}. "
        "Excludes transaction fees, spreads and hedging costs."
    )

    with st.expander("Statistical details (target month & baseline)"):
        stat_col1, stat_col2 = st.columns(2, gap="large")
        with stat_col1:
            st.markdown(f"**Target month summary ({target_code})**")
            st.dataframe(
                metrics_to_table(target_summary),
                use_container_width=True,
                hide_index=True,
            )
        with stat_col2:
            st.markdown(f"**Baseline comparison details ({target_code} vs. {baseline_code})**")
            st.dataframe(
                metrics_to_table(comparison),
                use_container_width=True,
                hide_index=True,
            )


if __name__ == "__main__":
    main()
