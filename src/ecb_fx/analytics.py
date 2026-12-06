from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import fsum, sqrt
from typing import Any


@dataclass(frozen=True)
class FxRatePoint:
    reference_date: str
    quote_currency: str
    exchange_rate: float


def summarize_series(points: Sequence[FxRatePoint]) -> dict[str, float | str | int | None]:
    """Calculates basic statistics on variation and volatility for a date-ordered series."""
    if not points:
        return {
            "start_date": None,
            "end_date": None,
            "observations": 0,
            "first_rate": None,
            "last_rate": None,
            "min_rate": None,
            "max_rate": None,
            "mean_rate": None,
            "pct_change": None,
            "spread_abs": None,
            "volatility": None,
        }

    ordered = sorted(points, key=lambda p: p.reference_date)
    rates = [float(p.exchange_rate) for p in ordered]

    first_rate = rates[0]
    last_rate = rates[-1]
    min_rate = min(rates)
    max_rate = max(rates)
    mean_rate = fsum(rates) / len(rates)

    pct_change = ((last_rate - first_rate) / first_rate) * 100 if first_rate else 0.0
    spread_abs = max_rate - min_rate

    if len(rates) > 1:
        variance = fsum((r - mean_rate) ** 2 for r in rates) / (len(rates) - 1)
        volatility = sqrt(variance)
    else:
        volatility = 0.0

    return {
        "start_date": ordered[0].reference_date,
        "end_date": ordered[-1].reference_date,
        "observations": len(rates),
        "first_rate": round(first_rate, 6),
        "last_rate": round(last_rate, 6),
        "min_rate": round(min_rate, 6),
        "max_rate": round(max_rate, 6),
        "mean_rate": round(mean_rate, 6),
        "pct_change": round(pct_change, 2),
        "spread_abs": round(spread_abs, 6),
        "volatility": round(volatility, 6),
    }


def compare_against_baseline(
    current_points: Sequence[FxRatePoint],
    baseline_points: Sequence[FxRatePoint],
) -> dict[str, float | str | None]:
    """Compares the latest current rate against the average and the closing value of a base series (e.g., November)."""
    current_summary = summarize_series(current_points)
    baseline_summary = summarize_series(baseline_points)

    last_current = current_summary["last_rate"]
    baseline_mean = baseline_summary["mean_rate"]
    baseline_last = baseline_summary["last_rate"]

    diff_vs_mean_pct: float | None = None
    if isinstance(last_current, (int, float)) and isinstance(baseline_mean, (int, float)) and baseline_mean:
        diff_vs_mean_pct = round(((last_current - baseline_mean) / baseline_mean) * 100, 2)

    diff_vs_baseline_close_pct: float | None = None
    if isinstance(last_current, (int, float)) and isinstance(baseline_last, (int, float)) and baseline_last:
        diff_vs_baseline_close_pct = round(((last_current - baseline_last) / baseline_last) * 100, 2)

    return {
        "currency": current_points[0].quote_currency
        if current_points
        else (baseline_points[0].quote_currency if baseline_points else None),
        "current_date": current_summary["end_date"],
        "current_rate": last_current,
        "baseline_start_date": baseline_summary["start_date"],
        "baseline_end_date": baseline_summary["end_date"],
        "baseline_mean_rate": baseline_mean,
        "baseline_close_rate": baseline_last,
        "baseline_volatility": baseline_summary["volatility"],
        "pct_vs_baseline_mean": diff_vs_mean_pct,
        "pct_vs_baseline_close": diff_vs_baseline_close_pct,
    }


def filter_by_currency(records: Iterable[Mapping[str, Any]], quote_currency: str) -> list[FxRatePoint]:
    """Filter tabular records (e.g., from Parquet) for a specific currency."""
    target = quote_currency.strip().upper()
    filtered: list[FxRatePoint] = []
    for row in records:
        if str(row.get("quote_currency", "")).strip().upper() == target:
            filtered.append(
                FxRatePoint(
                    reference_date=str(row["reference_date"]),
                    quote_currency=target,
                    exchange_rate=float(row["exchange_rate"]),
                )
            )
    return sorted(filtered, key=lambda p: p.reference_date)
