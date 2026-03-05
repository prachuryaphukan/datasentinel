"""Warehouse connector abstraction + SQLite implementation."""

import os
import sqlite3
from abc import ABC, abstractmethod
from typing import Any
from datasentinel.config import settings


class WarehouseConnector(ABC):
    """Abstract base class for warehouse connections."""

    @abstractmethod
    def execute(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        """Execute a read-only SQL query and return results as list of dicts."""
        ...

    @abstractmethod
    def get_tables(self) -> list[str]:
        """Return list of table names in the warehouse."""
        ...

    @abstractmethod
    def get_columns(self, table: str) -> list[dict[str, str]]:
        """Return column info for a table: [{name, type}, ...]."""
        ...

    @abstractmethod
    def get_row_count(self, table: str) -> int:
        """Return the row count for a table."""
        ...


class SQLiteWarehouseConnector(WarehouseConnector):
    """
    SQLite-based warehouse connector.
    Each tenant gets its own SQLite file under WAREHOUSE_DIR.
    """

    def __init__(self, tenant_name: str, db_path: str | None = None):
        self.tenant_name = tenant_name
        if db_path:
            self.db_path = db_path
        else:
            os.makedirs(settings.WAREHOUSE_DIR, exist_ok=True)
            self.db_path = os.path.join(settings.WAREHOUSE_DIR, f"{tenant_name}.db")

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=settings.SQL_TIMEOUT_SECONDS)
        conn.row_factory = sqlite3.Row
        return conn

    def execute(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        """Execute SQL and return results as list of dicts."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(sql, params)
            if cursor.description:
                columns = [desc[0] for desc in cursor.description]
                rows = cursor.fetchall()
                return [dict(zip(columns, row)) for row in rows]
            return []
        finally:
            conn.close()

    def get_tables(self) -> list[str]:
        """List all user tables in the warehouse."""
        results = self.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        return [r["name"] for r in results]

    def get_columns(self, table: str) -> list[dict[str, str]]:
        """Get column names and types for a table."""
        results = self.execute(f"PRAGMA table_info('{table}')")
        return [{"name": r["name"], "type": r["type"]} for r in results]

    def get_row_count(self, table: str) -> int:
        """Get row count for a table."""
        results = self.execute(f"SELECT COUNT(*) as cnt FROM \"{table}\"")
        return results[0]["cnt"] if results else 0


def get_connector(tenant_name: str, dsn: str | None = None) -> WarehouseConnector:
    """Factory: return the appropriate connector for a tenant."""
    # For now, always SQLite. Extend here for Postgres/BigQuery/Snowflake.
    return SQLiteWarehouseConnector(tenant_name, db_path=dsn)
