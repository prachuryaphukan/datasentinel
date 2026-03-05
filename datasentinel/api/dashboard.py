"""Dashboard and stats API endpoints."""

import datetime
from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.database import get_db
from datasentinel.models import (
    Tenant, Incident, TableProfile, AgentRun,
    IncidentStatus, IncidentSeverity, AgentRunStatus,
)
from datasentinel.schemas import DashboardStats, QueryLogCreate, QueryLogResponse
from datasentinel.feedback.query_monitor import ingest_query_log, auto_create_incidents_from_queries
from datasentinel.tenant_context import get_current_tenant_id

router = APIRouter(tags=["dashboard"])


@router.get("/api/stats", response_model=DashboardStats)
async def get_dashboard_stats(db: AsyncSession = Depends(get_db)):
    """Get aggregate dashboard statistics across all tenants."""
    total_tenants = (await db.execute(
        select(func.count()).select_from(Tenant)
    )).scalar() or 0

    total_incidents = (await db.execute(
        select(func.count()).select_from(Incident)
    )).scalar() or 0

    open_incidents = (await db.execute(
        select(func.count()).select_from(Incident).where(
            Incident.status == IncidentStatus.OPEN
        )
    )).scalar() or 0

    critical_incidents = (await db.execute(
        select(func.count()).select_from(Incident).where(
            Incident.severity == IncidentSeverity.CRITICAL
        )
    )).scalar() or 0

    total_profiles = (await db.execute(
        select(func.count()).select_from(TableProfile)
    )).scalar() or 0

    # Recent scans = distinct scan times in last 24h
    cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=24)
    recent_scans = (await db.execute(
        select(func.count(func.distinct(TableProfile.scanned_at))).where(
            TableProfile.scanned_at >= cutoff
        )
    )).scalar() or 0

    active_investigations = (await db.execute(
        select(func.count()).select_from(AgentRun).where(
            AgentRun.status == AgentRunStatus.RUNNING
        )
    )).scalar() or 0

    return DashboardStats(
        total_tenants=total_tenants,
        total_incidents=total_incidents,
        open_incidents=open_incidents,
        critical_incidents=critical_incidents,
        total_profiles=total_profiles,
        recent_scans=recent_scans,
        active_investigations=active_investigations,
    )


@router.post("/api/query-logs")
async def log_query(payload: QueryLogCreate, db: AsyncSession = Depends(get_db)):
    """Ingest a query log entry from Text2SQL or BI layer."""
    tenant_id = get_current_tenant_id()
    if not tenant_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="X-Tenant-Id required")

    log = await ingest_query_log(
        session=db,
        tenant_id=tenant_id,
        query_text=payload.query_text,
        status=payload.status,
        error_msg=payload.error_msg,
        result_summary=payload.result_summary,
    )

    # Auto-check for query health issues
    new_incidents = await auto_create_incidents_from_queries(db, tenant_id)
    await db.commit()

    return {
        "log_id": log.id,
        "new_incidents_created": len(new_incidents),
    }


@router.post("/api/scan")
async def trigger_scan(db: AsyncSession = Depends(get_db)):
    """Manually trigger a profiling scan of all tenants."""
    from datasentinel.profiler.scheduler import scan_all_tenants
    import asyncio

    # Run scan in background
    asyncio.create_task(scan_all_tenants())
    return {"status": "scan_triggered", "message": "Profiling scan started in background"}
