"""Agent investigation API endpoints."""

import asyncio
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.database import get_db, async_session
from datasentinel.models import Incident, Tenant, AgentRun
from datasentinel.schemas import InvestigateRequest, AgentRunResponse
from datasentinel.agent.orchestrator import investigate
from datasentinel.tenant_context import require_tenant_id

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/investigate")
async def trigger_investigation(
    payload: InvestigateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Trigger an agentic investigation for an incident."""
    tenant_id = require_tenant_id()

    # Fetch incident
    result = await db.execute(
        select(Incident).where(
            Incident.id == payload.incident_id,
            Incident.tenant_id == tenant_id,
        )
    )
    incident = result.scalar()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    # Fetch tenant
    tenant_result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    tenant = tenant_result.scalar()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    # Run investigation (in the same session for demo; production would use background task)
    agent_run = await investigate(incident, tenant, db)

    return {
        "agent_run_id": agent_run.id,
        "incident_id": incident.id,
        "status": agent_run.status.value,
        "steps_count": len(agent_run.steps),
        "finished_at": str(agent_run.finished_at) if agent_run.finished_at else None,
    }


@router.get("/runs/{run_id}")
async def get_agent_run(run_id: int, db: AsyncSession = Depends(get_db)):
    """Get details of an agent investigation run."""
    tenant_id = require_tenant_id()

    result = await db.execute(
        select(AgentRun).where(
            AgentRun.id == run_id,
            AgentRun.tenant_id == tenant_id,
        )
    )
    run = result.scalar()
    if not run:
        raise HTTPException(status_code=404, detail="Agent run not found")

    return {
        "id": run.id,
        "incident_id": run.incident_id,
        "tenant_id": run.tenant_id,
        "steps": run.steps,
        "status": run.status.value,
        "started_at": str(run.started_at),
        "finished_at": str(run.finished_at) if run.finished_at else None,
    }
