"""
Query feedback loop monitor.

Ingests query logs from Text2SQL or BI layers, detects failures and anomalous
patterns, and auto-creates incidents when thresholds are exceeded.
"""

import datetime
import logging
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.models import QueryLog, Incident, IncidentSeverity, IncidentStatus

logger = logging.getLogger(__name__)

# Thresholds
FAILURE_RATE_THRESHOLD = 0.20  # 20% failure rate triggers alert
SUDDEN_CHANGE_WINDOW_HOURS = 6


async def ingest_query_log(
    session: AsyncSession,
    tenant_id: int,
    query_text: str,
    status: str = "success",
    error_msg: str = None,
    result_summary: str = None,
) -> QueryLog:
    """Store a query log entry and check for anomalous patterns."""
    log = QueryLog(
        tenant_id=tenant_id,
        query_text=query_text,
        status=status,
        error_msg=error_msg,
        result_summary=result_summary,
        logged_at=datetime.datetime.now(datetime.UTC),
    )
    session.add(log)
    await session.flush()
    return log


async def check_query_health(session: AsyncSession, tenant_id: int) -> list[dict]:
    """
    Analyze recent query logs for a tenant and detect issues.

    Returns a list of detected issues, each with type, description, and severity.
    """
    issues = []
    now = datetime.datetime.now(datetime.UTC)
    window = now - datetime.timedelta(hours=SUDDEN_CHANGE_WINDOW_HOURS)

    # Check failure rate in recent window
    result = await session.execute(
        select(
            func.count().label("total"),
            func.sum(
                func.case((QueryLog.status != "success", 1), else_=0)
            ).label("failed"),
        ).where(
            QueryLog.tenant_id == tenant_id,
            QueryLog.logged_at >= window,
        )
    )
    row = result.first()
    if row and row.total and row.total > 5:
        failure_rate = (row.failed or 0) / row.total
        if failure_rate >= FAILURE_RATE_THRESHOLD:
            issues.append({
                "type": "high_failure_rate",
                "description": (
                    f"Query failure rate is {failure_rate:.0%} in the last "
                    f"{SUDDEN_CHANGE_WINDOW_HOURS}h ({row.failed}/{row.total} queries failed)"
                ),
                "severity": "high" if failure_rate >= 0.5 else "medium",
            })

    # Check for repeated error patterns
    result = await session.execute(
        select(
            QueryLog.error_msg,
            func.count().label("cnt"),
        ).where(
            QueryLog.tenant_id == tenant_id,
            QueryLog.logged_at >= window,
            QueryLog.status != "success",
            QueryLog.error_msg.isnot(None),
        ).group_by(QueryLog.error_msg).having(func.count() >= 3)
    )
    for row in result:
        issues.append({
            "type": "repeated_error",
            "description": (
                f"Error occurring {row.cnt} times: {row.error_msg[:200]}"
            ),
            "severity": "medium",
        })

    return issues


async def auto_create_incidents_from_queries(
    session: AsyncSession, tenant_id: int
) -> list[Incident]:
    """Check query health and create incidents for any detected issues."""
    issues = await check_query_health(session, tenant_id)
    incidents = []

    for issue in issues:
        severity_map = {
            "critical": IncidentSeverity.CRITICAL,
            "high": IncidentSeverity.HIGH,
            "medium": IncidentSeverity.MEDIUM,
            "low": IncidentSeverity.LOW,
        }
        incident = Incident(
            tenant_id=tenant_id,
            severity=severity_map.get(issue["severity"], IncidentSeverity.MEDIUM),
            title=f"Query health alert: {issue['type']}",
            description_md=issue["description"],
            status=IncidentStatus.OPEN,
        )
        session.add(incident)
        incidents.append(incident)

    if incidents:
        await session.flush()

    return incidents
