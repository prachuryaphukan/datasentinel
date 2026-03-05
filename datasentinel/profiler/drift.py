"""
Drift and anomaly detection.

Compares latest profile values against historical baseline to detect
significant changes that may indicate data quality issues.

Detection methods:
  - Z-score: flags when latest value is > N standard deviations from mean
  - Percentage change: flags when absolute % change exceeds threshold
"""

import math
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class AnomalyEvent:
    """Represents a detected data quality anomaly."""
    tenant_id: int
    tenant_name: str
    table_name: str
    column_name: str
    metric_name: str
    current_value: float
    baseline_mean: float
    baseline_stddev: float
    z_score: float
    pct_change: float
    severity: str  # critical, high, medium, low
    description: str


def compute_baseline(history: list[float]) -> tuple[float, float]:
    """
    Compute mean and standard deviation from a list of historical values.
    Returns (mean, stddev). If insufficient data, returns (mean, 0.0).
    """
    if not history:
        return 0.0, 0.0

    n = len(history)
    mean = sum(history) / n

    if n < 2:
        return mean, 0.0

    variance = sum((x - mean) ** 2 for x in history) / (n - 1)
    stddev = math.sqrt(variance)
    return mean, stddev


def classify_severity(z_score: float, pct_change: float) -> str:
    """Classify anomaly severity based on z-score and percentage change."""
    abs_z = abs(z_score)
    abs_pct = abs(pct_change)

    if abs_z >= 5.0 or abs_pct >= 200:
        return "critical"
    elif abs_z >= 4.0 or abs_pct >= 100:
        return "high"
    elif abs_z >= 3.0 or abs_pct >= 50:
        return "medium"
    else:
        return "low"


def detect_anomalies(
    tenant_id: int,
    tenant_name: str,
    current_profiles: list[dict],
    historical_profiles: list[dict],
    zscore_threshold: float = 3.0,
    pct_change_threshold: float = 50.0,
) -> list[AnomalyEvent]:
    """
    Compare current profile metrics against historical baseline.

    Args:
        current_profiles: Latest metrics [{table_name, column_name, metric_name, metric_value}, ...]
        historical_profiles: Past metrics with the same structure
        zscore_threshold: Z-score cutoff for flagging anomalies
        pct_change_threshold: Percentage change cutoff

    Returns:
        List of AnomalyEvent objects for detected issues.
    """
    # Build history lookup: (table, column, metric) → [values]
    history_map: dict[tuple[str, str, str], list[float]] = {}
    for p in historical_profiles:
        key = (p["table_name"], p["column_name"], p["metric_name"])
        val = p.get("metric_value")
        if val is not None:
            history_map.setdefault(key, []).append(float(val))

    anomalies: list[AnomalyEvent] = []

    for profile in current_profiles:
        key = (profile["table_name"], profile["column_name"], profile["metric_name"])
        current_val = profile.get("metric_value")
        if current_val is None:
            continue
        current_val = float(current_val)

        history = history_map.get(key, [])
        if len(history) < 2:
            # Not enough history to detect drift
            continue

        mean, stddev = compute_baseline(history)

        # Z-score
        if stddev > 0:
            z_score = (current_val - mean) / stddev
        else:
            z_score = 0.0 if current_val == mean else float("inf")

        # Percentage change from mean
        if mean != 0:
            pct_change = ((current_val - mean) / abs(mean)) * 100
        else:
            pct_change = 100.0 if current_val != 0 else 0.0

        # Check thresholds
        if abs(z_score) >= zscore_threshold or abs(pct_change) >= pct_change_threshold:
            severity = classify_severity(z_score, pct_change)
            table = profile["table_name"]
            column = profile["column_name"]
            metric = profile["metric_name"]

            description = (
                f"Column '{column}' in table '{table}': {metric} changed from "
                f"baseline {mean:.2f} (±{stddev:.2f}) to {current_val:.2f} "
                f"(z-score: {z_score:.2f}, Δ{pct_change:+.1f}%)"
            )

            anomalies.append(AnomalyEvent(
                tenant_id=tenant_id,
                tenant_name=tenant_name,
                table_name=table,
                column_name=column,
                metric_name=metric,
                current_value=current_val,
                baseline_mean=mean,
                baseline_stddev=stddev,
                z_score=round(z_score, 2),
                pct_change=round(pct_change, 1),
                severity=severity,
                description=description,
            ))

    return anomalies
