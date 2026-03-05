"""
DataSentinel – Main FastAPI Application

Entry point that assembles all routers, middleware, and startup tasks.
"""

import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from starlette.middleware.cors import CORSMiddleware

from datasentinel.config import settings
from datasentinel.database import init_db
from datasentinel.tenant_context import TenantMiddleware

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("datasentinel")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle: run startup and shutdown tasks."""
    logger.info("🚀 DataSentinel starting up...")

    # Initialize database tables
    await init_db()
    logger.info("✅ Database initialized")

    # Ensure warehouse directory exists
    os.makedirs(settings.WAREHOUSE_DIR, exist_ok=True)

    # Start APScheduler for periodic profiling
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from datasentinel.profiler.scheduler import scan_all_tenants

        scheduler = AsyncIOScheduler()
        scheduler.add_job(
            scan_all_tenants,
            "interval",
            minutes=settings.DEFAULT_SCAN_INTERVAL_MINUTES,
            id="profiling_scan",
            name="Periodic data quality scan",
        )
        scheduler.start()
        logger.info(
            f"⏱️  Scheduler started: scanning every {settings.DEFAULT_SCAN_INTERVAL_MINUTES} min"
        )
    except Exception as e:
        logger.warning(f"⚠️  Scheduler setup failed (non-critical): {e}")

    yield

    logger.info("👋 DataSentinel shutting down...")


# Create FastAPI app
app = FastAPI(
    title="DataSentinel",
    description=(
        "Agentic LLM copilot for continuous data quality monitoring. "
        "Detects anomalies, investigates root causes via SQL, and proposes safe remediation."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# ── Middleware ────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TenantMiddleware)

# ── API Routers ──────────────────────────────────────────────────────────────

from datasentinel.api.tenants import router as tenants_router
from datasentinel.api.profiles import router as profiles_router
from datasentinel.api.incidents import router as incidents_router
from datasentinel.api.agent import router as agent_router
from datasentinel.api.dashboard import router as dashboard_router

app.include_router(tenants_router)
app.include_router(profiles_router)
app.include_router(incidents_router)
app.include_router(agent_router)
app.include_router(dashboard_router)

# ── Static Files (Dashboard) ────────────────────────────────────────────────

dashboard_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dashboard")
if os.path.isdir(dashboard_dir):
    app.mount("/static", StaticFiles(directory=dashboard_dir), name="static")


@app.get("/")
async def serve_dashboard():
    """Serve the dashboard HTML."""
    index_path = os.path.join(dashboard_dir, "index.html")
    if os.path.isfile(index_path):
        return FileResponse(index_path)
    return {"message": "DataSentinel API is running. Dashboard not found."}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "DataSentinel", "version": "0.1.0"}


# ── Run with: python -m datasentinel.main ────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "datasentinel.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
        log_level=settings.LOG_LEVEL.lower(),
    )
