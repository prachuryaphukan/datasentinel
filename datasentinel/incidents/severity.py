"""
Severity scoring engine.

Classifies incident severity based on multiple signals:
  - Magnitude of drift
  - Number of affected rows
  - Whether the metric is a critical one (e.g. null_rate vs distinct_count)
"""

from datasentinel.models import IncidentSeverity


# Metrics considered high-impact
_CRITICAL_METRICS = {"null_rate", "row_count", "freshness_seconds"}


def score_severity(
    metric_name: str,
    z_score: float,
    pct_change: float,
    affected_rows: int = 0,
    total_rows: int = 0,
) -> IncidentSeverity:
    """
    Score the severity of an anomaly.

    Returns an IncidentSeverity enum value.
    """
    score = 0

    # Z-score contribution
    abs_z = abs(z_score)
    if abs_z >= 6.0:
        score += 4
    elif abs_z >= 4.5:
        score += 3
    elif abs_z >= 3.5:
        score += 2
    elif abs_z >= 3.0:
        score += 1

    # Percentage change contribution
    abs_pct = abs(pct_change)
    if abs_pct >= 300:
        score += 4
    elif abs_pct >= 150:
        score += 3
    elif abs_pct >= 75:
        score += 2
    elif abs_pct >= 50:
        score += 1

    # Critical metric boost
    if metric_name in _CRITICAL_METRICS:
        score += 1

    # Row impact boost
    if total_rows > 0:
        impact_pct = (affected_rows / total_rows) * 100
        if impact_pct >= 25:
            score += 2
        elif impact_pct >= 10:
            score += 1

    # Map score to severity
    if score >= 7:
        return IncidentSeverity.CRITICAL
    elif score >= 5:
        return IncidentSeverity.HIGH
    elif score >= 3:
        return IncidentSeverity.MEDIUM
    elif score >= 1:
        return IncidentSeverity.LOW
    else:
        return IncidentSeverity.INFO
