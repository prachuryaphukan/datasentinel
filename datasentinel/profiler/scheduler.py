"""
Scheduled profiling jobs.

Uses APScheduler to periodically scan all tenant warehouses,
compute profiles, detect drift, and auto-create incidents.
"""

import datetime
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from datasentinel.config import settings
from datasentinel.database import async_session
from datasentinel.models import Tenant, TableProfile, Incident, IncidentSeverity, IncidentStatus
from datasentinel.warehouse.connector import get_connector
from datasentinel.profiler.engine import profile_warehouse
from datasentinel.profiler.drift import detect_anomalies

logger = logging.getLogger(__name__)


async def scan_tenant(tenant: Tenant, session: AsyncSession):
    """Run a full profile scan for a single tenant and detect anomalies."""
    logger.info(f"Scanning tenant: {tenant.name} (id={tenant.id})")

    # Get warehouse connector
    connector = get_connector(tenant.name, dsn=tenant.warehouse_dsn if tenant.warehouse_dsn != "auto" else None)

    # Compute current profiles
    try:
        current_profiles = profile_warehouse(connector)
    except Exception as e:
        logger.error(f"Failed to profile warehouse for tenant {tenant.name}: {e}")
        return

    if not current_profiles:
        logger.info(f"No profiles computed for tenant {tenant.name}")
        return

    now = datetime.datetime.now(datetime.UTC)

    # Store profiles in DB
    for p in current_profiles:
        profile = TableProfile(
            tenant_id=tenant.id,
            table_name=p["table_name"],
            column_name=p["column_name"],
            metric_name=p["metric_name"],
            metric_value=p["metric_value"],
            scanned_at=now,
        )
        session.add(profile)

    await session.flush()

    # Fetch historical profiles (last 7 days) for drift detection
    seven_days_ago = now - datetime.timedelta(days=7)
    result = await session.execute(
        select(TableProfile).where(
            TableProfile.tenant_id == tenant.id,
            TableProfile.scanned_at >= seven_days_ago,
            TableProfile.scanned_at < now,  # exclude current scan
        )
    )
    historical = result.scalars().all()
    hist_dicts = [
        {
            "table_name": h.table_name,
            "column_name": h.column_name,
            "metric_name": h.metric_name,
            "metric_value": h.metric_value,
        }
        for h in historical
    ]

    # Get per-tenant thresholds (or use defaults)
    tenant_config = tenant.config
    zscore_thresh = tenant_config.get("zscore_threshold", settings.DRIFT_ZSCORE_THRESHOLD)
    pct_thresh = tenant_config.get("pct_change_threshold", settings.DRIFT_PCT_CHANGE_THRESHOLD)

    # Detect anomalies
    anomalies = detect_anomalies(
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        current_profiles=current_profiles,
        historical_profiles=hist_dicts,
        zscore_threshold=zscore_thresh,
        pct_change_threshold=pct_thresh,
    )

    # Create incidents for anomalies
    for anomaly in anomalies:
        severity_map = {
            "critical": IncidentSeverity.CRITICAL,
            "high": IncidentSeverity.HIGH,
            "medium": IncidentSeverity.MEDIUM,
            "low": IncidentSeverity.LOW,
        }
        incident = Incident(
            tenant_id=tenant.id,
            severity=severity_map.get(anomaly.severity, IncidentSeverity.MEDIUM),
            title=f"Drift detected: {anomaly.table_name}.{anomaly.column_name} ({anomaly.metric_name})",
            description_md=anomaly.description,
            status=IncidentStatus.OPEN,
        )
        session.add(incident)
        logger.warning(f"Incident created for tenant {tenant.name}: {anomaly.description}")

    await session.commit()
    logger.info(
        f"Tenant {tenant.name}: {len(current_profiles)} metrics stored, "
        f"{len(anomalies)} anomalies detected"
    )


async def scan_all_tenants():
    """Scan all tenants' warehouses for data quality issues."""
    logger.info("Starting scheduled scan of all tenants...")
    async with async_session() as session:
        result = await session.execute(select(Tenant))
        tenants = result.scalars().all()

        for tenant in tenants:
            try:
                await scan_tenant(tenant, session)
            except Exception as e:
                logger.error(f"Error scanning tenant {tenant.name}: {e}")

    logger.info("Scheduled scan complete.")
