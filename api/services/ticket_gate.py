import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.models import HRDecision, Ticket, TicketEvent
from api.services.auth import CurrentUser

VALID_DECISIONS = ("approve", "modify", "reject")


def compute_sla_deadline(
    severity: str,
    created_at: Optional[datetime] = None,
    override_seconds: Optional[int] = None,
) -> datetime:
    """
    Compute SLA deadline from config based on severity (severe 4h, moderate 24h, minor 72h).
    Supports seconds-level overrides via parameter or config (SLA_SECONDS_OVERRIDE /
    SLA_SECONDS_{SEVERITY}) for demo and testing purposes.
    """
    base = created_at or datetime.now(timezone.utc)
    sev = (severity or "minor").lower()

    if override_seconds is not None:
        return base + timedelta(seconds=override_seconds)

    if sev == "severe" and settings.SLA_SECONDS_SEVERE is not None:
        return base + timedelta(seconds=settings.SLA_SECONDS_SEVERE)
    if sev == "moderate" and settings.SLA_SECONDS_MODERATE is not None:
        return base + timedelta(seconds=settings.SLA_SECONDS_MODERATE)
    if sev == "minor" and settings.SLA_SECONDS_MINOR is not None:
        return base + timedelta(seconds=settings.SLA_SECONDS_MINOR)

    if settings.SLA_SECONDS_OVERRIDE is not None:
        return base + timedelta(seconds=settings.SLA_SECONDS_OVERRIDE)

    if sev == "severe":
        hours = settings.SLA_HOURS_SEVERE
    elif sev == "moderate":
        hours = settings.SLA_HOURS_MODERATE
    else:
        hours = settings.SLA_HOURS_MINOR
    return base + timedelta(hours=hours)


async def get_latest_hr_decision(
    ticket_id: str, db: AsyncSession
) -> Optional[HRDecision]:
    stmt = (
        select(HRDecision)
        .where(HRDecision.ticket_id == ticket_id)
        .order_by(desc(HRDecision.decided_at))
        .limit(1)
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def verify_hr_decision_exists(
    ticket_id: str, db: AsyncSession, require_approvable: bool = True
) -> HRDecision:
    """
    THE HUMAN GATE (Service-Layer Guard):
    No ticket may transition to 'resolved' and no downstream action may execute
    unless a matching hr_decisions row exists for that ticket.
    Raises HTTP 409 Conflict when violated.
    """
    decision_row = await get_latest_hr_decision(ticket_id, db)
    if decision_row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Human Gate violation: Ticket '{ticket_id}' cannot transition to 'resolved' "
                f"or execute downstream actions without a recorded HR decision in hr_decisions."
            ),
        )
    if require_approvable and decision_row.decision == "reject":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Human Gate violation: Ticket '{ticket_id}' has a latest HR decision of 'reject' "
                f"and cannot transition to 'resolved'."
            ),
        )
    return decision_row


async def record_hr_decision_service(
    ticket_id: str,
    reviewer: CurrentUser,
    decision: str,
    notes: str,
    modified_recommendation: Optional[Dict[str, Any]],
    db: AsyncSession,
) -> HRDecision:
    normalized = (decision or "").strip().lower()
    if normalized not in VALID_DECISIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid decision '{decision}'. Must be one of: {', '.join(VALID_DECISIONS)}.",
        )

    t_stmt = select(Ticket).where(
        Ticket.id == ticket_id,
        Ticket.company_id == reviewer.company_id,
    )
    t_res = await db.execute(t_stmt)
    ticket = t_res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")

    if normalized == "modify" and not modified_recommendation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Decision 'modify' requires 'modified_recommendation' payload.",
        )

    decision_row = HRDecision(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        reviewer_id=reviewer.id,
        decision=normalized,
        notes=notes or "",
        modified_recommendation=modified_recommendation if normalized == "modify" else None,
        decided_at=datetime.now(timezone.utc),
    )
    db.add(decision_row)

    payload_meta = dict(ticket.metadata_payload or {})
    if normalized == "modify" and modified_recommendation:
        payload_meta["modified_recommendation"] = modified_recommendation
        if modified_recommendation.get("suggested_path"):
            payload_meta["effective_path"] = modified_recommendation["suggested_path"]
    elif normalized == "approve":
        payload_meta["effective_path"] = payload_meta.get("suggested_path")
    ticket.metadata_payload = payload_meta

    if normalized == "reject":
        ticket.status = "rejected"
    else:
        ticket.status = "approved_pending_resolution"

    event = TicketEvent(
        id=str(uuid.uuid4()),
        company_id=ticket.company_id,
        ticket_id=ticket_id,
        event_type="hr_decision_recorded",
        actor_type="hr_reviewer",
        actor_id=reviewer.id,
        payload={
            "decision_id": decision_row.id,
            "decision": normalized,
            "notes": notes or "",
            "modified_recommendation": modified_recommendation if normalized == "modify" else None,
            "timestamp": decision_row.decided_at.isoformat(),
        },
    )
    db.add(event)
    await db.commit()
    await db.refresh(decision_row)
    return decision_row


async def resolve_ticket_service(
    ticket_id: str,
    actor: CurrentUser,
    resolution_notes: str,
    db: AsyncSession,
) -> Ticket:
    """
    Transitions a ticket to 'resolved' ONLY if a matching approved/modified
    row exists in hr_decisions (enforced here and by DB trigger).
    """
    t_stmt = select(Ticket).where(
        Ticket.id == ticket_id,
        Ticket.company_id == actor.company_id,
    )
    t_res = await db.execute(t_stmt)
    ticket = t_res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")

    # Enforce Human Gate in service layer before any status update
    decision_row = await verify_hr_decision_exists(ticket_id, db, require_approvable=True)

    now = datetime.now(timezone.utc)
    ticket.status = "resolved"
    ticket.resolved_at = now

    event = TicketEvent(
        id=str(uuid.uuid4()),
        company_id=ticket.company_id,
        ticket_id=ticket_id,
        event_type="ticket_resolved",
        actor_type=actor.auth_role,
        actor_id=actor.id,
        payload={
            "hr_decision_id": decision_row.id,
            "hr_decision": decision_row.decision,
            "resolution_notes": resolution_notes or "",
            "resolved_at": now.isoformat(),
        },
    )
    db.add(event)
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def execute_downstream_action_service(
    ticket_id: str,
    action: str,
    actor: CurrentUser,
    details: str,
    db: AsyncSession,
) -> Dict[str, Any]:
    """
    Executes any downstream HR action (e.g., dispatch_mediation, assign_investigator)
    ONLY after verifying a matching hr_decisions row exists.
    """
    t_stmt = select(Ticket).where(
        Ticket.id == ticket_id,
        Ticket.company_id == actor.company_id,
    )
    t_res = await db.execute(t_stmt)
    ticket = t_res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")

    decision_row = await verify_hr_decision_exists(ticket_id, db, require_approvable=True)

    event = TicketEvent(
        id=str(uuid.uuid4()),
        company_id=ticket.company_id,
        ticket_id=ticket_id,
        event_type="downstream_action_executed",
        actor_type=actor.auth_role,
        actor_id=actor.id,
        payload={
            "action": action,
            "details": details or "",
            "hr_decision_id": decision_row.id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    db.add(event)
    await db.commit()
    return {
        "status": "executed",
        "ticket_id": ticket_id,
        "action": action,
        "hr_decision_id": decision_row.id,
        "event_id": event.id,
    }
