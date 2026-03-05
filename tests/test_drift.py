"""Tests for drift / anomaly detection."""

import pytest
from datasentinel.profiler.drift import (
    compute_baseline,
    classify_severity,
    detect_anomalies,
    AnomalyEvent,
)


class TestBaseline:
    def test_empty_history(self):
        mean, stddev = compute_baseline([])
        assert mean == 0.0
        assert stddev == 0.0

    def test_single_value(self):
        mean, stddev = compute_baseline([10.0])
        assert mean == 10.0
        assert stddev == 0.0

    def test_normal_values(self):
        values = [10.0, 12.0, 11.0, 13.0, 10.5]
        mean, stddev = compute_baseline(values)
        assert 10 < mean < 12
        assert 0 < stddev < 2


class TestSeverityClassification:
    def test_critical(self):
        assert classify_severity(6.0, 250) == "critical"

    def test_high(self):
        assert classify_severity(4.5, 120) == "high"

    def test_medium(self):
        assert classify_severity(3.5, 60) == "medium"

    def test_low(self):
        assert classify_severity(1.0, 10) == "low"


class TestAnomalyDetection:
    def test_detects_spike(self):
        # Historical: null_rate around 1%
        history = [
            {"table_name": "orders", "column_name": "cust_id", "metric_name": "null_rate", "metric_value": 1.0},
            {"table_name": "orders", "column_name": "cust_id", "metric_name": "null_rate", "metric_value": 1.2},
            {"table_name": "orders", "column_name": "cust_id", "metric_name": "null_rate", "metric_value": 0.8},
            {"table_name": "orders", "column_name": "cust_id", "metric_name": "null_rate", "metric_value": 1.1},
            {"table_name": "orders", "column_name": "cust_id", "metric_name": "null_rate", "metric_value": 0.9},
        ]

        # Current: null_rate spiked to 23%
        current = [
            {"table_name": "orders", "column_name": "cust_id", "metric_name": "null_rate", "metric_value": 23.0},
        ]

        anomalies = detect_anomalies(
            tenant_id=1, tenant_name="test", current_profiles=current,
            historical_profiles=history, zscore_threshold=3.0, pct_change_threshold=50.0,
        )

        assert len(anomalies) == 1
        assert anomalies[0].metric_name == "null_rate"
        assert anomalies[0].severity in ("critical", "high")

    def test_no_anomaly_within_range(self):
        history = [
            {"table_name": "t", "column_name": "c", "metric_name": "null_rate", "metric_value": 1.0},
            {"table_name": "t", "column_name": "c", "metric_name": "null_rate", "metric_value": 1.1},
            {"table_name": "t", "column_name": "c", "metric_name": "null_rate", "metric_value": 0.9},
        ]
        current = [
            {"table_name": "t", "column_name": "c", "metric_name": "null_rate", "metric_value": 1.05},
        ]

        anomalies = detect_anomalies(
            tenant_id=1, tenant_name="test", current_profiles=current,
            historical_profiles=history, zscore_threshold=3.0, pct_change_threshold=50.0,
        )

        assert len(anomalies) == 0

    def test_insufficient_history(self):
        history = [
            {"table_name": "t", "column_name": "c", "metric_name": "null_rate", "metric_value": 1.0},
        ]
        current = [
            {"table_name": "t", "column_name": "c", "metric_name": "null_rate", "metric_value": 100.0},
        ]

        # Should not flag — need at least 2 history points
        anomalies = detect_anomalies(
            tenant_id=1, tenant_name="test", current_profiles=current,
            historical_profiles=history,
        )

        assert len(anomalies) == 0
