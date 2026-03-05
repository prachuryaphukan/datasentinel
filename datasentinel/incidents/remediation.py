"""
Safe remediation proposal engine.

Generates SQL/dbt fix proposals that run in EXPLAIN/dry-run mode only.
Never generates data-mutating statements.
"""

import json
from typing import Optional


def generate_remediation_proposals(
    table_name: str,
    column_name: str,
    metric_name: str,
    root_cause: str,
    current_value: float,
    baseline_value: float,
) -> list[dict]:
    """
    Generate safe remediation proposals based on the anomaly type.

    Each proposal includes:
    - action: human-readable description
    - sql_preview: EXPLAIN-mode SQL (read-only, never mutates)
    - risk: low|medium|high
    """
    proposals = []

    if metric_name == "null_rate":
        proposals.append({
            "action": f"Identify records with NULL {column_name} for manual review",
            "sql_preview": (
                f'EXPLAIN SELECT * FROM "{table_name}" '
                f'WHERE "{column_name}" IS NULL '
                f'ORDER BY rowid DESC LIMIT 100'
            ),
            "risk": "low"
        })
        proposals.append({
            "action": f"Check if NULLs correlate with a specific time range or source",
            "sql_preview": (
                f'EXPLAIN SELECT DATE(created_at) as dt, '
                f'COUNT(*) as total, '
                f'SUM(CASE WHEN "{column_name}" IS NULL THEN 1 ELSE 0 END) as null_count '
                f'FROM "{table_name}" GROUP BY dt ORDER BY dt DESC'
            ),
            "risk": "low"
        })

    elif metric_name == "row_count":
        if current_value > baseline_value:
            proposals.append({
                "action": "Check for duplicate records that may need deduplication",
                "sql_preview": (
                    f'EXPLAIN SELECT *, COUNT(*) as dup_count FROM "{table_name}" '
                    f'GROUP BY {column_name} HAVING COUNT(*) > 1'
                ),
                "risk": "medium"
            })
        else:
            proposals.append({
                "action": "Investigate missing records — check for deletion or pipeline failures",
                "sql_preview": (
                    f'EXPLAIN SELECT DATE(created_at) as dt, COUNT(*) as cnt '
                    f'FROM "{table_name}" GROUP BY dt ORDER BY dt DESC'
                ),
                "risk": "low"
            })

    elif metric_name == "distinct_count":
        proposals.append({
            "action": f"Review value distribution changes in {column_name}",
            "sql_preview": (
                f'EXPLAIN SELECT "{column_name}", COUNT(*) as cnt '
                f'FROM "{table_name}" GROUP BY "{column_name}" '
                f'ORDER BY cnt DESC LIMIT 50'
            ),
            "risk": "low"
        })

    elif metric_name == "freshness_seconds":
        proposals.append({
            "action": "Check if the data pipeline has stalled",
            "sql_preview": (
                f'EXPLAIN SELECT MAX("{column_name}") as latest, '
                f'MIN("{column_name}") as earliest, '
                f'COUNT(*) as total_rows '
                f'FROM "{table_name}"'
            ),
            "risk": "low"
        })

    elif metric_name in ("mean", "stddev", "min", "max"):
        proposals.append({
            "action": f"Analyze distribution shift in {column_name}",
            "sql_preview": (
                f'EXPLAIN SELECT '
                f'MIN("{column_name}") as min_val, '
                f'MAX("{column_name}") as max_val, '
                f'AVG("{column_name}") as avg_val, '
                f'COUNT(*) as cnt '
                f'FROM "{table_name}" WHERE "{column_name}" IS NOT NULL'
            ),
            "risk": "low"
        })
        proposals.append({
            "action": f"Identify outlier values in {column_name}",
            "sql_preview": (
                f'EXPLAIN SELECT * FROM "{table_name}" '
                f'WHERE "{column_name}" > {baseline_value * 3} '
                f'OR "{column_name}" < {baseline_value * -1} '
                f'LIMIT 50'
            ),
            "risk": "low"
        })

    # Always add a general exploration proposal
    if not proposals:
        proposals.append({
            "action": f"Explore recent data in {table_name} for anomalies",
            "sql_preview": (
                f'EXPLAIN SELECT * FROM "{table_name}" '
                f'ORDER BY rowid DESC LIMIT 50'
            ),
            "risk": "low"
        })

    return proposals
