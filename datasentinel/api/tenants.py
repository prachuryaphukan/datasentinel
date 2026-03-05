"""Tenant management API endpoints."""

import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.database import get_db
from datasentinel.models import Tenant, Incident, TableProfile
from datasentinel.schemas import TenantCreate, TenantResponse
from datasentinel.config import settings

router = APIRouter(prefix="/api/tenants", tags=["tenants"])


@router.post("", response_model=TenantResponse)
async def create_tenant(payload: TenantCreate, db: AsyncSession = Depends(get_db)):
    """Create a new tenant with warehouse configuration."""
    # Check uniqueness
    existing = await db.execute(select(Tenant).where(Tenant.name == payload.name))
    if existing.scalar():
        raise HTTPException(status_code=409, detail=f"Tenant '{payload.name}' already exists")

    # Auto-generate warehouse DSN if needed
    dsn = payload.warehouse_dsn
    if dsn == "auto":
        os.makedirs(settings.WAREHOUSE_DIR, exist_ok=True)
        dsn = os.path.join(settings.WAREHOUSE_DIR, f"{payload.name}.db")

    tenant = Tenant(
        name=payload.name,
        warehouse_dsn=dsn,
    )
    tenant.config = payload.config
    db.add(tenant)
    await db.flush()

    return TenantResponse(
        id=tenant.id,
        name=tenant.name,
        warehouse_dsn=tenant.warehouse_dsn,
        config=tenant.config,
        created_at=tenant.created_at,
    )


@router.get("", response_model=list[TenantResponse])
async def list_tenants(db: AsyncSession = Depends(get_db)):
    """List all tenants."""
    result = await db.execute(select(Tenant).order_by(Tenant.created_at.desc()))
    tenants = result.scalars().all()

    responses = []
    for t in tenants:
        # Get counts
        inc_result = await db.execute(
            select(func.count()).select_from(Incident).where(Incident.tenant_id == t.id)
        )
        prof_result = await db.execute(
            select(func.count()).select_from(TableProfile).where(TableProfile.tenant_id == t.id)
        )
        responses.append(TenantResponse(
            id=t.id,
            name=t.name,
            warehouse_dsn=t.warehouse_dsn,
            config=t.config,
            created_at=t.created_at,
            incident_count=inc_result.scalar() or 0,
            profile_count=prof_result.scalar() or 0,
        ))

    return responses


@router.get("/{tenant_id}", response_model=TenantResponse)
async def get_tenant(tenant_id: int, db: AsyncSession = Depends(get_db)):
    """Get tenant details."""
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    tenant = result.scalar()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    inc_result = await db.execute(
        select(func.count()).select_from(Incident).where(Incident.tenant_id == tenant.id)
    )
    prof_result = await db.execute(
        select(func.count()).select_from(TableProfile).where(TableProfile.tenant_id == tenant.id)
    )

    return TenantResponse(
        id=tenant.id,
        name=tenant.name,
        warehouse_dsn=tenant.warehouse_dsn,
        config=tenant.config,
        created_at=tenant.created_at,
        incident_count=inc_result.scalar() or 0,
        profile_count=prof_result.scalar() or 0,
    )
