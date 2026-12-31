import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from pgvector.sqlalchemy import Vector
from api.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


DEFAULT_COMPANY_ID = "COMP-ACME"


class Company(Base):
    __tablename__ = "companies"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    allowed_domain = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Employee(Base):
    __tablename__ = "employees"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    company_id = Column(String(64), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, default=DEFAULT_COMPANY_ID, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    department = Column(String(100), nullable=False)
    manager_id = Column(String(64), nullable=True)
    role = Column(String(100), nullable=False)
    auth_role = Column(String(32), nullable=False, default="employee")  # employee | hr_reviewer | hr_leadership
    password_hash = Column(String(255), nullable=True)
    joined_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PolicyVersion(Base):
    __tablename__ = "policy_versions"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    company_id = Column(String(64), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, default=DEFAULT_COMPANY_ID, index=True)
    label = Column(String(255), nullable=False)
    source_filename = Column(String(255), nullable=False)
    ingested_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    is_active = Column(Boolean, default=True)


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    company_id = Column(String(64), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, default=DEFAULT_COMPANY_ID, index=True)
    policy_version_id = Column(String(64), ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False)
    clause_ref = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    token_count = Column(Integer, nullable=False)
    embedding = Column(Vector(384), nullable=False)


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    company_id = Column(String(64), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, default=DEFAULT_COMPANY_ID, index=True)
    employee_id = Column(String(64), ForeignKey("employees.id"), nullable=False)
    status = Column(String(50), nullable=False, default="intake_complete")
    severity = Column(String(50), nullable=False, default="minor")  # minor | moderate | severe
    category = Column(String(100), nullable=False)
    summary = Column(Text, nullable=False)
    policy_version_id = Column(String(64), ForeignKey("policy_versions.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    sla_deadline = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    is_escalated = Column(Boolean, nullable=False, default=False)
    escalated_at = Column(DateTime(timezone=True), nullable=True)
    embedding = Column(Vector(384), nullable=True)  # Embedding of summary for similar-case pgvector search
    metadata_payload = Column(JSONB, nullable=True, default=dict)  # Stores evidence, recommendation, patterns, cited_clauses


class TicketEvent(Base):
    __tablename__ = "ticket_events"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    company_id = Column(String(64), nullable=False, default=DEFAULT_COMPANY_ID, index=True)
    ticket_id = Column(String(64), nullable=True)
    event_type = Column(String(100), nullable=False)
    actor_type = Column(String(50), nullable=False)
    actor_id = Column(String(64), nullable=False)
    payload = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    company_id = Column(String(64), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, default=DEFAULT_COMPANY_ID, index=True)
    employee_id = Column(String(64), nullable=False)
    ticket_id = Column(String(64), nullable=True)
    title = Column(String(200), nullable=True)
    draft_ticket = Column(JSONB, nullable=True)
    transcript = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class HRDecision(Base):
    __tablename__ = "hr_decisions"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    ticket_id = Column(String(64), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False)
    reviewer_id = Column(String(64), ForeignKey("employees.id"), nullable=False)
    decision = Column(String(32), nullable=False)  # approve | modify | reject
    notes = Column(Text, nullable=False, default="")
    modified_recommendation = Column(JSONB, nullable=True)
    decided_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
