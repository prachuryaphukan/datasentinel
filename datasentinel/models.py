"""SQLAlchemy ORM models for the application database."""

import datetime
import json
from sqlalchemy import (
    Column, Integer, String, Float, Text, DateTime, ForeignKey, Enum as SAEnum
)
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


def _utc_now():
    return datetime.datetime.now(datetime.UTC)


class Base(DeclarativeBase):
    pass


class IncidentSeverity(str, enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class IncidentStatus(str, enum.Enum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class AgentRunStatus(str, enum.Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False, unique=True)
    warehouse_dsn = Column(String(1024), nullable=False)
    config_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=_utc_now)

    incidents = relationship("Incident", back_populates="tenant", cascade="all, delete-orphan")
    profiles = relationship("TableProfile", back_populates="tenant", cascade="all, delete-orphan")
    query_logs = relationship("QueryLog", back_populates="tenant", cascade="all, delete-orphan")

    @property
    def config(self) -> dict:
        return json.loads(self.config_json or "{}")

    @config.setter
    def config(self, value: dict):
        self.config_json = json.dumps(value)


class TableProfile(Base):
    __tablename__ = "table_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    table_name = Column(String(255), nullable=False, index=True)
    column_name = Column(String(255), nullable=False)
    metric_name = Column(String(100), nullable=False)
    metric_value = Column(Float, nullable=True)
    scanned_at = Column(DateTime, default=_utc_now, index=True)

    tenant = relationship("Tenant", back_populates="profiles")


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    severity = Column(SAEnum(IncidentSeverity), default=IncidentSeverity.MEDIUM)
    title = Column(String(500), nullable=False)
    description_md = Column(Text, default="")
    root_cause = Column(Text, default="")
    remediation_json = Column(Text, default="[]")
    status = Column(SAEnum(IncidentStatus), default=IncidentStatus.OPEN)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)

    tenant = relationship("Tenant", back_populates="incidents")
    agent_runs = relationship("AgentRun", back_populates="incident", cascade="all, delete-orphan")

    @property
    def remediation(self) -> list:
        return json.loads(self.remediation_json or "[]")

    @remediation.setter
    def remediation(self, value: list):
        self.remediation_json = json.dumps(value)


class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    query_text = Column(Text, nullable=False)
    status = Column(String(50), default="success")
    error_msg = Column(Text, nullable=True)
    result_summary = Column(Text, nullable=True)
    logged_at = Column(DateTime, default=_utc_now)

    tenant = relationship("Tenant", back_populates="query_logs")


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    steps_json = Column(Text, default="[]")
    status = Column(SAEnum(AgentRunStatus), default=AgentRunStatus.RUNNING)
    started_at = Column(DateTime, default=_utc_now)
    finished_at = Column(DateTime, nullable=True)

    incident = relationship("Incident", back_populates="agent_runs")

    @property
    def steps(self) -> list:
        return json.loads(self.steps_json or "[]")

    @steps.setter
    def steps(self, value: list):
        self.steps_json = json.dumps(value)
