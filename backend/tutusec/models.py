"""Persistence model.

A Finding belongs to an application and is identified by a stable fingerprint, so the same issue seen in
several assessments is one finding with several occurrences. That is what makes retesting meaningful.
"""
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(UTC)


def uid() -> str:
    return str(uuid.uuid4())


class UTCDateTime(TypeDecorator):
    """Always hand back timezone-aware UTC, including on SQLite which drops the offset."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    # Remote target and proof of authorisation
    target_url: Mapped[str | None] = mapped_column(String(500))
    target_token: Mapped[str] = mapped_column(String(64), default=lambda: uuid.uuid4().hex)
    target_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    target_verified_by: Mapped[str | None] = mapped_column(String(40))
    target_active_allowed: Mapped[bool] = mapped_column(Boolean, default=False)

    artifacts: Mapped[list["Artifact"]] = relationship(cascade="all, delete-orphan", order_by="Artifact.created_at.desc()")
    assessments: Mapped[list["Assessment"]] = relationship(cascade="all, delete-orphan", order_by="Assessment.created_at.desc()", back_populates="application")
    findings: Mapped[list["Finding"]] = relationship(cascade="all, delete-orphan", back_populates="application")


class Artifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))  # source | android | ios
    detection: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class Assessment(Base):
    __tablename__ = "assessments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    artifact_id: Mapped[str | None] = mapped_column(ForeignKey("artifacts.id", ondelete="SET NULL"))
    # queued | running | completed | completed_with_gaps | failed | cancelled
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    categories: Mapped[list] = mapped_column(JSON, default=list)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    # Login details for functional QA, encrypted. Erased as soon as the run ends and never returned by the API.
    secrets: Mapped[dict | None] = mapped_column(JSON)
    retest_finding_id: Mapped[str | None] = mapped_column(String(36))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ai_summary: Mapped[dict | None] = mapped_column(JSON)

    application: Mapped[Application] = relationship(back_populates="assessments")
    artifact: Mapped[Artifact | None] = relationship()
    runs: Mapped[list["EngineRun"]] = relationship(cascade="all, delete-orphan", order_by="EngineRun.position")
    occurrences: Mapped[list["Occurrence"]] = relationship(cascade="all, delete-orphan", back_populates="assessment")
    qa_results: Mapped[list["QAResult"]] = relationship(cascade="all, delete-orphan")


class EngineRun(Base):
    __tablename__ = "engine_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    engine: Mapped[str] = mapped_column(String(40))
    categories: Mapped[list] = mapped_column(JSON, default=list)
    position: Mapped[int] = mapped_column(Integer, default=0)
    # pending | running | completed | failed | unavailable | skipped | cancelled
    status: Mapped[str] = mapped_column(String(16), default="pending")
    reason: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str | None] = mapped_column(String(120))
    step: Mapped[str | None] = mapped_column(String(200))
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (UniqueConstraint("application_id", "fingerprint"), Index("ix_findings_sev", "severity", "status"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    engine: Mapped[str] = mapped_column(String(40))
    scope: Mapped[str] = mapped_column(String(80), default="")  # which run scopes can prove this resolved
    rule_id: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    severity: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[str] = mapped_column(String(16))
    classification: Mapped[str] = mapped_column(String(16))  # confirmed | potential | informational | unverified
    component: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(1000))
    line: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str] = mapped_column(Text, default="")
    impact: Mapped[str] = mapped_column(Text, default="")
    business_impact: Mapped[str] = mapped_column(Text, default="")
    remediation: Mapped[str] = mapped_column(Text, default="")
    references: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="open")
    detected_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    last_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_check: Mapped[str | None] = mapped_column(String(16))  # detected | not_detected
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ai_analysis: Mapped[dict | None] = mapped_column(JSON)

    application: Mapped[Application] = relationship(back_populates="findings")
    occurrences: Mapped[list["Occurrence"]] = relationship(cascade="all, delete-orphan", back_populates="finding")
    events: Mapped[list["FindingEvent"]] = relationship(cascade="all, delete-orphan", order_by="FindingEvent.at")


class Occurrence(Base):
    """What one assessment established about one finding."""

    __tablename__ = "occurrences"
    __table_args__ = (UniqueConstraint("finding_id", "assessment_id"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), index=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    result: Mapped[str] = mapped_column(String(16))  # detected | not_detected
    line: Mapped[int | None] = mapped_column(Integer)
    evidence: Mapped[str] = mapped_column(Text, default="")

    finding: Mapped[Finding] = relationship(back_populates="occurrences")
    assessment: Mapped[Assessment] = relationship(back_populates="occurrences")


class FindingEvent(Base):
    __tablename__ = "finding_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)
    kind: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str] = mapped_column(Text, default="")


class QAResult(Base):
    __tablename__ = "qa_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    engine: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(12))  # passed | failed | warning | skipped
    severity: Mapped[str | None] = mapped_column(String(16))
    detail: Mapped[str] = mapped_column(Text, default="")
    remediation: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str | None] = mapped_column(String(1000))
    help_url: Mapped[str | None] = mapped_column(String(500))
    screenshot: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, index=True)
    actor: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(60))
    subject: Mapped[str] = mapped_column(String(300), default="")
    client: Mapped[str] = mapped_column(String(64), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class KV(Base):
    """Small operational state: worker heartbeat with engine availability, and engine on/off switches."""

    __tablename__ = "kv"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=now, onupdate=now)
