"""
Secure SQL execution sandbox.

Enforces:
  1. Read-only: blocks INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/GRANT/REVOKE
  2. Single-statement only: blocks semicolons (multi-statement injection)
  3. Auto LIMIT injection if missing
  4. CTE-only policy (optional): only allows WITH … SELECT
  5. Execution through the warehouse connector
"""

import re
from datasentinel.config import settings
from datasentinel.warehouse.connector import WarehouseConnector


class SQLSandboxError(Exception):
    """Raised when a SQL query violates sandbox rules."""
    pass


# Dangerous SQL keywords (case-insensitive)
_BLOCKED_PATTERNS = [
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bDELETE\b",
    r"\bDROP\b",
    r"\bALTER\b",
    r"\bCREATE\b",
    r"\bTRUNCATE\b",
    r"\bGRANT\b",
    r"\bREVOKE\b",
    r"\bEXEC\b",
    r"\bEXECUTE\b",
    r"\bMERGE\b",
    r"\bREPLACE\b",
    r"\bATTACH\b",
    r"\bDETACH\b",
    r"\bPRAGMA\b",
]

_BLOCKED_RE = re.compile("|".join(_BLOCKED_PATTERNS), re.IGNORECASE)
_LIMIT_RE = re.compile(r"\bLIMIT\s+\d+", re.IGNORECASE)
_CTE_RE = re.compile(r"^\s*WITH\b", re.IGNORECASE)
_SELECT_RE = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)


def validate_sql(sql: str, cte_only: bool = False) -> str:
    """
    Validate and sanitize a SQL query.
    Returns the (possibly modified) safe SQL string.
    Raises SQLSandboxError if the query is unsafe.
    """
    if not sql or not sql.strip():
        raise SQLSandboxError("Empty SQL query")

    cleaned = sql.strip().rstrip(";")

    # Block multi-statement queries (check for semicolons in the middle)
    if ";" in cleaned:
        raise SQLSandboxError(
            "Multi-statement queries are not allowed. Please submit one query at a time."
        )

    # Block dangerous keywords
    match = _BLOCKED_RE.search(cleaned)
    if match:
        raise SQLSandboxError(
            f"Forbidden SQL keyword detected: '{match.group()}'. "
            "Only SELECT queries are allowed."
        )

    # Must start with SELECT or WITH
    if not _SELECT_RE.match(cleaned):
        raise SQLSandboxError(
            "Query must begin with SELECT or WITH (CTE). "
            "Only read-only queries are allowed."
        )

    # CTE-only policy
    if cte_only and not _CTE_RE.match(cleaned):
        raise SQLSandboxError(
            "CTE-only policy is enabled. Query must begin with WITH."
        )

    # Auto-inject LIMIT if not present
    if not _LIMIT_RE.search(cleaned):
        cleaned = f"{cleaned} LIMIT {settings.MAX_SQL_ROWS}"

    return cleaned


def execute_safe(
    connector: WarehouseConnector,
    sql: str,
    cte_only: bool = False
) -> dict:
    """
    Validate and execute a SQL query through the sandbox.
    Returns {columns, rows, row_count, sql_executed}.
    """
    safe_sql = validate_sql(sql, cte_only=cte_only)
    try:
        results = connector.execute(safe_sql)
        columns = list(results[0].keys()) if results else []
        return {
            "columns": columns,
            "rows": results,
            "row_count": len(results),
            "sql_executed": safe_sql,
        }
    except Exception as e:
        raise SQLSandboxError(f"SQL execution error: {str(e)}")
