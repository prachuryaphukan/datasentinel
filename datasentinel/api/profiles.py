"""Profile and drift history API endpoints."""

import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.database import get_db
from datasentinel.models import TableProfile
from datasentinel.schemas import ProfileResponse
from datasentinel.tenant_context import require_tenant_id

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


@router.get("", response_model=list[ProfileResponse])
async def get_latest_profiles(
    table: str = Query(None),
    column: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Get the latest profile metrics. Optionally filter by table/column."""
    tenant_id = require_tenant_id()

    query = select(TableProfile).where(TableProfile.tenant_id == tenant_id)
    if table:
        query = query.where(TableProfile.table_name == table)
    if column:
        query = query.where(TableProfile.column_name == column)

    query = query.order_by(TableProfile.scanned_at.desc()).limit(200)
    result = await db.execute(query)
    profiles = result.scalars().all()

    return [ProfileResponse.model_validate(p) for p in profiles]


@router.get("/history")
async def get_profile_history(
    table: str = Query(...),
    column: str = Query(...),
    metric: str = Query(...),
    days: int = Query(7),
    db: AsyncSession = Depends(get_db),
):
    """Get profile metric history over time for trend analysis."""
    tenant_id = require_tenant_id()
    cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days)

    result = await db.execute(
        select(TableProfile).where(
            TableProfile.tenant_id == tenant_id,
            TableProfile.table_name == table,
            TableProfile.column_name == column,
            TableProfile.metric_name == metric,
            TableProfile.scanned_at >= cutoff,
        ).order_by(TableProfile.scanned_at.asc())
    )
    profiles = result.scalars().all()

    return {
        "table": table,
        "column": column,
        "metric": metric,
        "data_points": [
            {"timestamp": str(p.scanned_at), "value": p.metric_value}
            for p in profiles
        ],
    }
