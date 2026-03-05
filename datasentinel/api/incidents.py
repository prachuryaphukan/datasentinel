"""Incident management API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from datasentinel.database import get_db
from datasentinel.models import Incident, IncidentStatus, Tenant
from datasentinel.schemas import IncidentResponse, IncidentListResponse
from datasentinel.incidents.reporter import generate_report
from datasentinel.tenant_context import require_tenant_id

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentListResponse])
async def list_incidents(
    severity: str = Query(None),
    status: str = Query(None),
    limit: int = Query(50),
    db: AsyncSession = Depends(get_db),
):
    """List incidents for the current tenant."""
    tenant_id = require_tenant_id()

    query = select(Incident).where(Incident.tenant_id == tenant_id)
    if severity:
        query = query.where(Incident.severity == severity)
    if status:
        query = query.where(Incident.status == status)

    query = query.order_by(Incident.created_at.desc()).limit(limit)
    result = await db.execute(query)
    incidents = result.scalars().all()

    return [
        IncidentListResponse(
            id=i.id,
            tenant_id=i.tenant_id,
            severity=i.severity.value,
            title=i.title,
            status=i.status.value,
            created_at=i.created_at,
        )
        for i in incidents
    ]


@router.get("/{incident_id}")
async def get_incident(incident_id: int, db: AsyncSession = Depends(get_db)):
    """Get full incident details with agent runs and report."""
    tenant_id = require_tenant_id()

    result = await db.execute(
        select(Incident)
        .options(selectinload(Incident.agent_runs))
        .where(Incident.id == incident_id, Incident.tenant_id == tenant_id)
    )
    incident = result.scalar()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    # Get tenant name for report
    tenant_result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    tenant = tenant_result.scalar()

    # Generate full report
    report = generate_report(incident, tenant.name if tenant else "Unknown")

    # Agent steps
    agent_steps = []
    for run in incident.agent_runs:
        agent_steps.extend(run.steps)

    return {
        "id": incident.id,
        "tenant_id": incident.tenant_id,
        "severity": incident.severity.value,
        "title": incident.title,
        "description_md": incident.description_md,
        "root_cause": incident.root_cause,
        "remediation": incident.remediation,
        "status": incident.status.value,
        "created_at": str(incident.created_at),
        "updated_at": str(incident.updated_at) if incident.updated_at else None,
        "report_md": report,
        "agent_steps": agent_steps,
    }


@router.post("/{incident_id}/acknowledge")
async def acknowledge_incident(incident_id: int, db: AsyncSession = Depends(get_db)):
    """Mark an incident as acknowledged."""
    tenant_id = require_tenant_id()

    result = await db.execute(
        select(Incident).where(Incident.id == incident_id, Incident.tenant_id == tenant_id)
    )
    incident = result.scalar()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    incident.status = IncidentStatus.ACKNOWLEDGED
    await db.commit()
    return {"status": "acknowledged", "incident_id": incident_id}


@router.post("/{incident_id}/resolve")
async def resolve_incident(incident_id: int, db: AsyncSession = Depends(get_db)):
    """Mark an incident as resolved."""
    tenant_id = require_tenant_id()

    result = await db.execute(
        select(Incident).where(Incident.id == incident_id, Incident.tenant_id == tenant_id)
    )
    incident = result.scalar()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    incident.status = IncidentStatus.RESOLVED
    await db.commit()
    return {"status": "resolved", "incident_id": incident_id}
