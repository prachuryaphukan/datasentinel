"""Tests for the profiling engine."""

import os
import sqlite3
import tempfile
import pytest
from datasentinel.warehouse.connector import SQLiteWarehouseConnector
from datasentinel.profiler.engine import profile_column, profile_table, profile_warehouse


@pytest.fixture
def sample_warehouse():
    """Create a temporary SQLite warehouse with test data."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)

    conn = sqlite3.connect(path)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE test_table (
            id INTEGER PRIMARY KEY,
            name TEXT,
            score REAL,
            created_at DATETIME
        )
    """)

    # Insert test data with known characteristics
    rows = [
        (1, "Alice", 85.5, "2025-01-15 10:00:00"),
        (2, "Bob", 92.0, "2025-01-16 11:00:00"),
        (3, None, 78.3, "2025-01-17 12:00:00"),  # NULL name
        (4, "Dave", None, "2025-01-18 13:00:00"),  # NULL score
        (5, "Eve", 95.1, None),                     # NULL timestamp
    ]
    c.executemany("INSERT INTO test_table VALUES (?, ?, ?, ?)", rows)

    conn.commit()
    conn.close()

    connector = SQLiteWarehouseConnector("test", db_path=path)
    yield connector, path

    os.unlink(path)


class TestProfileEngine:
    def test_profile_table_returns_metrics(self, sample_warehouse):
        connector, _ = sample_warehouse
        metrics = profile_table(connector, "test_table")

        assert len(metrics) > 0

        # Should have row_count
        row_count = [m for m in metrics if m["metric_name"] == "row_count"]
        assert len(row_count) == 1
        assert row_count[0]["metric_value"] == 5.0

    def test_null_rate_computed(self, sample_warehouse):
        connector, _ = sample_warehouse
        metrics = profile_table(connector, "test_table")

        # name column has 1 NULL out of 5 = 20%
        name_null = [m for m in metrics if m["column_name"] == "name" and m["metric_name"] == "null_rate"]
        assert len(name_null) == 1
        assert abs(name_null[0]["metric_value"] - 20.0) < 0.01

    def test_distinct_count(self, sample_warehouse):
        connector, _ = sample_warehouse
        metrics = profile_table(connector, "test_table")

        name_distinct = [m for m in metrics if m["column_name"] == "name" and m["metric_name"] == "distinct_count"]
        assert len(name_distinct) == 1
        assert name_distinct[0]["metric_value"] == 4.0  # Alice, Bob, Dave, Eve (NULLs may or may not count)

    def test_numeric_metrics(self, sample_warehouse):
        connector, _ = sample_warehouse
        metrics = profile_table(connector, "test_table")

        # score column metrics
        score_metrics = {m["metric_name"]: m["metric_value"]
                         for m in metrics if m["column_name"] == "score"}

        assert "min" in score_metrics
        assert "max" in score_metrics
        assert "mean" in score_metrics
        assert score_metrics["min"] == pytest.approx(78.3, abs=0.1)
        assert score_metrics["max"] == pytest.approx(95.1, abs=0.1)

    def test_profile_warehouse(self, sample_warehouse):
        connector, _ = sample_warehouse
        metrics = profile_warehouse(connector)
        assert len(metrics) > 0
        tables = set(m["table_name"] for m in metrics)
        assert "test_table" in tables
