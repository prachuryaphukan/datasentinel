"""
Data quality profiling engine.

Scans warehouse tables and computes per-column metrics:
  - null_rate: fraction of NULLs
  - distinct_count: number of unique values
  - row_count: total rows in the table
  - min, max, mean, stddev: for numeric columns
  - freshness_seconds: seconds since the most recent timestamp value
"""

import datetime
import logging
from datasentinel.warehouse.connector import WarehouseConnector

logger = logging.getLogger(__name__)

# Metrics computed for every column
UNIVERSAL_METRICS = ["null_rate", "distinct_count"]

# Metrics only for numeric columns
NUMERIC_METRICS = ["min", "max", "mean", "stddev"]

# SQLite numeric type keywords
_NUMERIC_TYPES = {"integer", "real", "float", "double", "numeric", "decimal", "int", "bigint", "smallint"}

# SQLite timestamp-like type keywords
_TIMESTAMP_TYPES = {"datetime", "timestamp", "date"}


def _is_numeric(col_type: str) -> bool:
    return col_type.lower().split("(")[0].strip() in _NUMERIC_TYPES


def _is_timestamp(col_type: str) -> bool:
    return col_type.lower().split("(")[0].strip() in _TIMESTAMP_TYPES


def profile_column(
    connector: WarehouseConnector,
    table: str,
    column_name: str,
    column_type: str,
    total_rows: int,
) -> list[dict]:
    """
    Compute all applicable metrics for a single column.
    Returns a list of {metric_name, metric_value} dicts.
    """
    metrics = []

    # ── Null rate ────────────────────────────────────────────────────
    try:
        result = connector.execute(
            f'SELECT COUNT(*) as cnt FROM "{table}" WHERE "{column_name}" IS NULL'
        )
        null_count = result[0]["cnt"] if result else 0
        null_rate = (null_count / total_rows * 100) if total_rows > 0 else 0.0
        metrics.append({"metric_name": "null_rate", "metric_value": round(null_rate, 4)})
    except Exception as e:
        logger.warning(f"Error computing null_rate for {table}.{column_name}: {e}")

    # ── Distinct count ───────────────────────────────────────────────
    try:
        result = connector.execute(
            f'SELECT COUNT(DISTINCT "{column_name}") as cnt FROM "{table}"'
        )
        distinct = result[0]["cnt"] if result else 0
        metrics.append({"metric_name": "distinct_count", "metric_value": float(distinct)})
    except Exception as e:
        logger.warning(f"Error computing distinct_count for {table}.{column_name}: {e}")

    # ── Numeric metrics ──────────────────────────────────────────────
    if _is_numeric(column_type):
        try:
            result = connector.execute(
                f'SELECT MIN("{column_name}") as min_val, '
                f'MAX("{column_name}") as max_val, '
                f'AVG("{column_name}") as mean_val '
                f'FROM "{table}" WHERE "{column_name}" IS NOT NULL'
            )
            if result:
                row = result[0]
                for metric in ["min_val", "max_val", "mean_val"]:
                    name = metric.replace("_val", "")
                    val = row.get(metric)
                    metrics.append({
                        "metric_name": name,
                        "metric_value": round(float(val), 4) if val is not None else None
                    })
        except Exception as e:
            logger.warning(f"Error computing numeric metrics for {table}.{column_name}: {e}")

        # stddev (SQLite doesn't have built-in STDDEV, compute manually)
        try:
            result = connector.execute(
                f'SELECT AVG("{column_name}") as mean_val FROM "{table}" '
                f'WHERE "{column_name}" IS NOT NULL'
            )
            mean_val = result[0]["mean_val"] if result else None
            if mean_val is not None:
                result = connector.execute(
                    f'SELECT AVG(("{column_name}" - {mean_val}) * ("{column_name}" - {mean_val})) as variance '
                    f'FROM "{table}" WHERE "{column_name}" IS NOT NULL'
                )
                variance = result[0]["variance"] if result else None
                if variance is not None and variance >= 0:
                    import math
                    stddev = math.sqrt(variance)
                    metrics.append({"metric_name": "stddev", "metric_value": round(stddev, 4)})
        except Exception as e:
            logger.warning(f"Error computing stddev for {table}.{column_name}: {e}")

    # ── Freshness (for timestamp columns) ────────────────────────────
    if _is_timestamp(column_type):
        try:
            result = connector.execute(
                f'SELECT MAX("{column_name}") as latest FROM "{table}"'
            )
            latest = result[0]["latest"] if result else None
            if latest:
                try:
                    latest_dt = datetime.datetime.fromisoformat(str(latest))
                    freshness = (datetime.datetime.now(datetime.UTC) - latest_dt.replace(tzinfo=datetime.UTC)).total_seconds()
                    metrics.append({
                        "metric_name": "freshness_seconds",
                        "metric_value": round(freshness, 0)
                    })
                except (ValueError, TypeError):
                    pass
        except Exception as e:
            logger.warning(f"Error computing freshness for {table}.{column_name}: {e}")

    return metrics


def profile_table(connector: WarehouseConnector, table: str) -> list[dict]:
    """
    Profile all columns in a table.
    Returns list of {table_name, column_name, metric_name, metric_value}.
    """
    columns = connector.get_columns(table)
    total_rows = connector.get_row_count(table)
    all_metrics = []

    # Table-level row count
    all_metrics.append({
        "table_name": table,
        "column_name": "__table__",
        "metric_name": "row_count",
        "metric_value": float(total_rows),
    })

    for col in columns:
        col_name = col["name"]
        col_type = col["type"]
        col_metrics = profile_column(connector, table, col_name, col_type, total_rows)
        for m in col_metrics:
            all_metrics.append({
                "table_name": table,
                "column_name": col_name,
                **m,
            })

    return all_metrics


def profile_warehouse(connector: WarehouseConnector) -> list[dict]:
    """Profile all tables in a warehouse. Returns flat list of metric dicts."""
    tables = connector.get_tables()
    all_metrics = []
    for table in tables:
        try:
            table_metrics = profile_table(connector, table)
            all_metrics.extend(table_metrics)
        except Exception as e:
            logger.error(f"Error profiling table {table}: {e}")
    return all_metrics
