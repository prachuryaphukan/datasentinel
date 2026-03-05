"""Pydantic schemas for API request/response serialization."""

import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field


# ── Tenant ──────────────────────────────────────────────────────────────────

class TenantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    warehouse_dsn: str = Field(default="auto", description="Warehouse DSN or 'auto' for SQLite")
    config: dict = Field(default_factory=dict)


class TenantResponse(BaseModel):
    id: int
    name: str
    warehouse_dsn: str
    config: dict
    created_at: datetime.datetime
    incident_count: int = 0
    profile_count: int = 0

    model_config = {"from_attributes": True}


# ── Profile ─────────────────────────────────────────────────────────────────

class ProfileResponse(BaseModel):
    id: int
    tenant_id: int
    table_name: str
    column_name: str
    metric_name: str
    metric_value: Optional[float]
    scanned_at: datetime.datetime

    model_config = {"from_attributes": True}


class ProfileHistoryRequest(BaseModel):
    table_name: str
    column_name: str
    metric_name: str
    days: int = 7


# ── Incident ────────────────────────────────────────────────────────────────

class IncidentResponse(BaseModel):
    id: int
    tenant_id: int
    severity: str
    title: str
    description_md: str
    root_cause: str
    remediation: list
    status: str
    created_at: datetime.datetime
    updated_at: Optional[datetime.datetime]
    agent_steps: list = Field(default_factory=list)

    model_config = {"from_attributes": True}


class IncidentListResponse(BaseModel):
    id: int
    tenant_id: int
    severity: str
    title: str
    status: str
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


# ── Agent ───────────────────────────────────────────────────────────────────

class InvestigateRequest(BaseModel):
    incident_id: int


class AgentRunResponse(BaseModel):
    id: int
    incident_id: int
    tenant_id: int
    steps: list
    status: str
    started_at: datetime.datetime
    finished_at: Optional[datetime.datetime]

    model_config = {"from_attributes": True}


class AgentStepDetail(BaseModel):
    step_number: int
    phase: str  # plan, act, observe, reflect
    content: str
    tool_name: Optional[str] = None
    tool_input: Optional[str] = None
    tool_output: Optional[str] = None
    timestamp: str


# ── Query Log ───────────────────────────────────────────────────────────────

class QueryLogCreate(BaseModel):
    query_text: str
    status: str = "success"
    error_msg: Optional[str] = None
    result_summary: Optional[str] = None


class QueryLogResponse(BaseModel):
    id: int
    tenant_id: int
    query_text: str
    status: str
    error_msg: Optional[str]
    result_summary: Optional[str]
    logged_at: datetime.datetime

    model_config = {"from_attributes": True}


# ── Dashboard Stats ─────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    total_tenants: int
    total_incidents: int
    open_incidents: int
    critical_incidents: int
    total_profiles: int
    recent_scans: int
    active_investigations: int
