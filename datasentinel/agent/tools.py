"""
Agent tools — callable functions the LLM agent can invoke during investigation.

Each tool takes structured args and returns a string result suitable for LLM context.
"""

import datetime
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.warehouse.connector import WarehouseConnector
from datasentinel.warehouse.sandbox import execute_safe, SQLSandboxError
from datasentinel.models import TableProfile, Incident, QueryLog

logger = logging.getLogger(__name__)

# ── Tool definitions for the agent ───────────────────────────────────────────

TOOL_DEFINITIONS = [
    {
        "name": "run_sql",
        "description": (
            "Execute a read-only SQL query against the tenant's warehouse. "
            "Only SELECT/WITH queries allowed. Results auto-limited to 500 rows."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The SQL SELECT query to execute"
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "get_profile_history",
        "description": (
            "Get historical profile metrics for a specific table/column/metric "
            "over the last N days."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "table_name": {"type": "string"},
                "column_name": {"type": "string"},
                "metric_name": {"type": "string"},
                "days": {"type": "integer", "default": 7}
            },
            "required": ["table_name", "column_name", "metric_name"]
        }
    },
    {
        "name": "get_schema",
        "description": "Get the schema (tables and columns) of the tenant's warehouse.",
        "parameters": {
            "type": "object",
            "properties": {
                "table_name": {
                    "type": "string",
                    "description": "Optional — if provided, get columns for this table only"
                }
            }
        }
    },
    {
        "name": "get_recent_incidents",
        "description": "Get recent incidents for the current tenant.",
        "parameters": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "default": 7}
            }
        }
    },
    {
        "name": "get_query_logs",
        "description": "Get recent query logs, especially failed queries, for the tenant.",
        "parameters": {
            "type": "object",
            "properties": {
                "hours": {"type": "integer", "default": 24}
            }
        }
    },
]


def _format_table(rows: list[dict], max_rows: int = 20) -> str:
    """Format query results as a markdown table."""
    if not rows:
        return "_No results_"

    display_rows = rows[:max_rows]
    columns = list(display_rows[0].keys())

    # Header
    header = "| " + " | ".join(columns) + " |"
    separator = "| " + " | ".join(["---"] * len(columns)) + " |"
    body_lines = []
    for row in display_rows:
        vals = [str(row.get(c, "")) for c in columns]
        body_lines.append("| " + " | ".join(vals) + " |")

    result = "\n".join([header, separator] + body_lines)
    if len(rows) > max_rows:
        result += f"\n\n_...and {len(rows) - max_rows} more rows (truncated)_"
    return result


async def execute_tool(
    tool_name: str,
    arguments: dict,
    connector: WarehouseConnector,
    tenant_id: int,
    session: AsyncSession,
) -> str:
    """Execute a tool call and return the result as a string."""

    if tool_name == "run_sql":
        query = arguments.get("query", "")
        try:
            result = execute_safe(connector, query)
            return (
                f"**Query executed:** `{result['sql_executed']}`\n"
                f"**Rows returned:** {result['row_count']}\n\n"
                f"{_format_table(result['rows'])}"
            )
        except SQLSandboxError as e:
            return f"**SQL Error:** {str(e)}"

    elif tool_name == "get_profile_history":
        table_name = arguments.get("table_name", "")
        column_name = arguments.get("column_name", "")
        metric_name = arguments.get("metric_name", "")
        days = arguments.get("days", 7)

        cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days)
        result = await session.execute(
            select(TableProfile).where(
                TableProfile.tenant_id == tenant_id,
                TableProfile.table_name == table_name,
                TableProfile.column_name == column_name,
                TableProfile.metric_name == metric_name,
                TableProfile.scanned_at >= cutoff,
            ).order_by(TableProfile.scanned_at.desc())
        )
        profiles = result.scalars().all()
        if not profiles:
            return f"_No profile history found for {table_name}.{column_name} ({metric_name})_"

        rows = [
            {"scanned_at": str(p.scanned_at), "value": p.metric_value}
            for p in profiles
        ]
        return f"**Profile history for {table_name}.{column_name} ({metric_name}):**\n\n{_format_table(rows)}"

    elif tool_name == "get_schema":
        table_name = arguments.get("table_name")
        if table_name:
            columns = connector.get_columns(table_name)
            rows = [{"column": c["name"], "type": c["type"]} for c in columns]
            row_count = connector.get_row_count(table_name)
            return (
                f"**Table:** `{table_name}` ({row_count} rows)\n\n"
                f"{_format_table(rows)}"
            )
        else:
            tables = connector.get_tables()
            rows = []
            for t in tables:
                cols = connector.get_columns(t)
                rc = connector.get_row_count(t)
                rows.append({"table": t, "columns": len(cols), "rows": rc})
            return f"**Warehouse schema:**\n\n{_format_table(rows)}"

    elif tool_name == "get_recent_incidents":
        days = arguments.get("days", 7)
        cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days)
        result = await session.execute(
            select(Incident).where(
                Incident.tenant_id == tenant_id,
                Incident.created_at >= cutoff,
            ).order_by(Incident.created_at.desc()).limit(20)
        )
        incidents = result.scalars().all()
        if not incidents:
            return "_No recent incidents_"
        rows = [
            {"id": i.id, "severity": i.severity.value, "title": i.title, "status": i.status.value, "created": str(i.created_at)}
            for i in incidents
        ]
        return f"**Recent incidents:**\n\n{_format_table(rows)}"

    elif tool_name == "get_query_logs":
        hours = arguments.get("hours", 24)
        cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=hours)
        result = await session.execute(
            select(QueryLog).where(
                QueryLog.tenant_id == tenant_id,
                QueryLog.logged_at >= cutoff,
            ).order_by(QueryLog.logged_at.desc()).limit(20)
        )
        logs = result.scalars().all()
        if not logs:
            return "_No recent query logs_"
        rows = [
            {"status": l.status, "error": l.error_msg or "", "query": l.query_text[:80], "logged": str(l.logged_at)}
            for l in logs
        ]
        return f"**Recent query logs:**\n\n{_format_table(rows)}"

    else:
        return f"**Unknown tool:** {tool_name}"
