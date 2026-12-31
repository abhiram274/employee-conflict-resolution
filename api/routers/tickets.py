from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.database import get_db
from api.models import (
    Conversation,
    Employee,
    HRDecision,
    PolicyChunk,
    PolicyVersion,
    Ticket,
    TicketEvent,
)
from api.services.analytics import (
    build_analytics_summary,
    build_leadership_dashboard_data,
    load_redacted_ticket_store,
)
from api.services.auth import CurrentUser, require_role
from api.services.privacy import redact
from api.services.retrieval import search_similar_tickets
from api.services.scoring import classify_similarity_score, get_scoring_config
from api.services.ticket_gate import (
    compute_sla_deadline,
    execute_downstream_action_service,
    record_hr_decision_service,
    resolve_ticket_service,
)

router = APIRouter(tags=["Tickets, HR Queue & Analytics"])

SEVERITY_RANK = {"severe": 0, "moderate": 1, "minor": 2}
PENDING_STATUSES = ("intake_complete", "in_review")


class HRDecisionRequest(BaseModel):
    decision: str  # approve | modify | reject
    notes: str = ""
    modified_recommendation: Optional[Dict[str, Any]] = None


class ResolveTicketRequest(BaseModel):
    resolution_notes: str = ""


class DownstreamActionRequest(BaseModel):
    action: str
    details: str = ""


def _serialize_ticket_summary(ticket: Ticket, emp: Optional[Employee]) -> Dict[str, Any]:
    created_at = ticket.created_at or datetime.now(timezone.utc)
    sla_deadline = ticket.sla_deadline or compute_sla_deadline(ticket.severity, created_at)
    now = datetime.now(timezone.utc)
    remaining_seconds = int((sla_deadline - now).total_seconds())
    meta = ticket.metadata_payload or {}

    return {
        "id": ticket.id,
        "employee_id": ticket.employee_id,
        "employee_name": emp.name if emp else ticket.employee_id,
        "department": emp.department if emp else meta.get("department", "Unknown"),
        "status": ticket.status,
        "severity": ticket.severity,
        "category": ticket.category,
        "summary": ticket.summary,
        "policy_version_id": ticket.policy_version_id,
        "created_at": created_at.isoformat(),
        "sla_deadline": sla_deadline.isoformat(),
        "sla_remaining_seconds": remaining_seconds,
        "sla_breached": remaining_seconds < 0 and ticket.status in PENDING_STATUSES,
        "is_escalated": bool(ticket.is_escalated),
        "escalated_at": ticket.escalated_at.isoformat() if ticket.escalated_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "cited_clause_refs": meta.get("cited_clause_refs", []),
        "suggested_path": meta.get("suggested_path"),
        "confidence_classification": meta.get("confidence_classification")
        or (
            classify_similarity_score(meta.get("top_similarity_score"))
            if meta.get("top_similarity_score") is not None
            else None
        ),
        "top_similarity_score": meta.get("top_similarity_score"),
    }


@router.get("/tickets")
async def list_tickets(
    queue: str = Query("all", description="Filter: 'pending' or 'all'"),
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    RBAC-enforced ticket listing:
    - employee -> only their own tickets
    - hr_reviewer -> all tickets, sorted by severity (severe -> moderate -> minor) then oldest age
    - hr_leadership -> FORBIDDEN (403)
    """
    stmt = (
        select(Ticket, Employee)
        .outerjoin(Employee, Ticket.employee_id == Employee.id)
        .where(Ticket.company_id == current_user.company_id)
    )

    if current_user.auth_role == "employee":
        stmt = stmt.where(Ticket.employee_id == current_user.id)

    if queue == "pending":
        stmt = stmt.where(Ticket.status.in_(PENDING_STATUSES))

    res = await db.execute(stmt)
    rows = res.all()

    items = [_serialize_ticket_summary(ticket, emp) for ticket, emp in rows]
    items.sort(
        key=lambda x: (
            not x["is_escalated"],
            SEVERITY_RANK.get((x["severity"] or "minor").lower(), 3),
            x["created_at"],
        )
    )
    return {"count": len(items), "tickets": items}


@router.post("/tickets/escalation-sweep")
async def trigger_escalation_sweep(
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
):
    """Run the idempotent SLA breach escalation sweep scoped to the HR user's company."""
    from api.services.escalation import run_sla_escalation_sweep
    return await run_sla_escalation_sweep(company_id=current_user.company_id)


class AcknowledgeAppealRequest(BaseModel):
    notes: str = ""


@router.get("/tickets/human-review-requests")
async def list_human_review_requests(
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    List employee appeals ('human_review_requested' events from ineligible verdicts)
    strictly scoped to the authenticated HR reviewer's company.
    Resolution status is derived from append-only 'human_review_acknowledged' events.
    """
    req_rows = (
        await db.execute(
            select(TicketEvent)
            .where(
                TicketEvent.company_id == current_user.company_id,
                TicketEvent.event_type == "human_review_requested",
            )
            .order_by(desc(TicketEvent.created_at))
        )
    ).scalars().all()

    ack_rows = (
        await db.execute(
            select(TicketEvent)
            .where(
                TicketEvent.company_id == current_user.company_id,
                TicketEvent.event_type == "human_review_acknowledged",
            )
            .order_by(desc(TicketEvent.created_at))
        )
    ).scalars().all()
    ack_by_req: Dict[str, TicketEvent] = {}
    for ack in ack_rows:
        rid = (ack.payload or {}).get("request_event_id")
        if rid and rid not in ack_by_req:
            ack_by_req[rid] = ack

    emp_rows = (
        await db.execute(
            select(Employee).where(Employee.company_id == current_user.company_id)
        )
    ).scalars().all()
    emp_map = {e.id: e for e in emp_rows}

    items = []
    for ev in req_rows:
        emp = emp_map.get(ev.actor_id)
        ack = ack_by_req.get(ev.id)
        ack_payload = (ack.payload or {}) if ack else {}
        ack_reviewer = emp_map.get(ack.actor_id) if ack else None
        items.append(
            {
                "id": ev.id,
                "employee_id": ev.actor_id,
                "employee_name": emp.name if emp else ev.actor_id,
                "department": emp.department if emp else "Unknown",
                "conversation_id": (ev.payload or {}).get("conversation_id"),
                "reason": (ev.payload or {}).get("reason", ""),
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
                "status": "acknowledged" if ack else "pending",
                "acknowledged_at": ack.created_at.isoformat() if ack and ack.created_at else None,
                "acknowledged_by": ack_reviewer.name if ack_reviewer else (ack.actor_id if ack else None),
                "acknowledgement_notes": ack_payload.get("notes", ""),
            }
        )
    return {"count": len(items), "requests": items}


@router.post("/tickets/human-review-requests/{request_event_id}/acknowledge")
async def acknowledge_human_review_request(
    request_event_id: str,
    req: AcknowledgeAppealRequest,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Append an immutable acknowledgement event for an employee human-review appeal."""
    import uuid as _uuid

    existing = (
        await db.execute(
            select(TicketEvent).where(
                TicketEvent.id == request_event_id,
                TicketEvent.company_id == current_user.company_id,
                TicketEvent.event_type == "human_review_requested",
            )
        )
    ).scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Human review request not found in your company.")

    ack_id = str(_uuid.uuid4())
    ack_event = TicketEvent(
        id=ack_id,
        company_id=current_user.company_id,
        ticket_id=None,
        event_type="human_review_acknowledged",
        actor_type="hr_reviewer",
        actor_id=current_user.id,
        payload={
            "request_event_id": request_event_id,
            "conversation_id": (existing.payload or {}).get("conversation_id"),
            "notes": (req.notes or "").strip(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    db.add(ack_event)
    await db.commit()
    return {
        "status": "acknowledged",
        "request_event_id": request_event_id,
        "ack_event_id": ack_id,
    }


@router.get("/tickets/{ticket_id}")
async def get_ticket_detail(
    ticket_id: str,
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    Full ticket detail view ordered for thoughtful HR review (reasoning before conclusion):
    1. employee_words (original statement / transcript)
    2. extracted_facts
    3. cited_clauses (full policy clause text)
    4. severity + rationale + aggravating_factors
    5. evidence checklist + files
    6. linked_prior_cases + pattern alerts
    7. recommendation (clearly marked RECOMMENDATION ONLY) + hr_decisions
    """
    stmt = (
        select(Ticket, Employee)
        .outerjoin(Employee, Ticket.employee_id == Employee.id)
        .where(
            Ticket.id == ticket_id,
            Ticket.company_id == current_user.company_id,
        )
    )
    res = await db.execute(stmt)
    row = res.first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")

    ticket, emp = row
    if current_user.auth_role == "employee" and ticket.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employees may only view their own tickets.",
        )

    meta = ticket.metadata_payload or {}

    # 1. Employee's own words (conversation transcript or fallback summary)
    conv_stmt = (
        select(Conversation)
        .where(
            Conversation.ticket_id == ticket.id,
            Conversation.company_id == current_user.company_id,
        )
        .order_by(desc(Conversation.created_at))
        .limit(1)
    )
    conv_res = await db.execute(conv_stmt)
    conv = conv_res.scalar_one_or_none()
    user_messages: List[str] = []
    transcript = []
    if conv and isinstance(conv.transcript, list):
        transcript = conv.transcript
        user_messages = [
            m.get("content", "")
            for m in conv.transcript
            if isinstance(m, dict) and m.get("role") == "user" and m.get("content")
        ]

    # 2. Extracted facts (from metadata or latest extract ticket_event)
    extracted_facts = meta.get("extracted_facts")
    if not extracted_facts:
        ev_stmt = (
            select(TicketEvent)
            .where(TicketEvent.ticket_id == ticket.id)
            .where(TicketEvent.event_type == "pipeline_node_extract")
            .order_by(desc(TicketEvent.created_at))
            .limit(1)
        )
        ev_res = await db.execute(ev_stmt)
        ev = ev_res.scalar_one_or_none()
        if ev and isinstance(ev.payload, dict):
            extracted_facts = ev.payload.get("output", {}).get("extracted_facts")

    if not extracted_facts:
        extracted_facts = {
            "what": user_messages[0] if user_messages else ticket.summary,
            "who": emp.name if emp else ticket.employee_id,
            "when": meta.get("evidence", {}).get("dates", "Recorded at intake"),
            "where": emp.department if emp else "Workplace",
        }

    # 3. Cited policy clauses (FULL TEXT from policy_chunks)
    cited_refs = meta.get("cited_clause_refs", []) or []
    cited_clauses = []
    if cited_refs:
        chunk_stmt = (
            select(PolicyChunk, PolicyVersion.label)
            .join(PolicyVersion, PolicyChunk.policy_version_id == PolicyVersion.id)
            .where(PolicyChunk.policy_version_id == ticket.policy_version_id)
            .where(PolicyChunk.clause_ref.in_(cited_refs))
        )
        chunk_res = await db.execute(chunk_stmt)
        chunk_rows = chunk_res.all()
        if not chunk_rows:
            chunk_stmt = (
                select(PolicyChunk, PolicyVersion.label)
                .join(PolicyVersion, PolicyChunk.policy_version_id == PolicyVersion.id)
                .where(
                    PolicyVersion.is_active == True,
                    PolicyVersion.company_id == current_user.company_id,
                )
                .where(PolicyChunk.clause_ref.in_(cited_refs))
            )
            chunk_res = await db.execute(chunk_stmt)
            chunk_rows = chunk_res.all()

        cited_score_map = meta.get("cited_clause_scores", {}) or {}
        for chunk, pv_label in chunk_rows:
            stored_score = cited_score_map.get(chunk.clause_ref, {})
            clause_score = stored_score.get("similarity_score", meta.get("top_similarity_score"))
            clause_cls = stored_score.get("classification") or (
                classify_similarity_score(clause_score) if clause_score is not None else None
            )
            cited_clauses.append(
                {
                    "id": chunk.id,
                    "clause_ref": chunk.clause_ref,
                    "title": chunk.title,
                    "content": chunk.content,
                    "policy_version_label": pv_label,
                    "similarity_score": clause_score,
                    "classification": clause_cls,
                }
            )

    # 6. Linked prior cases (exclude current ticket itself, strictly same company)
    similar_cases = await search_similar_tickets(
        summary=ticket.summary,
        k=4,
        threshold=settings.SIMILAR_CASE_THRESHOLD,
        db=db,
        company_id=current_user.company_id,
    )
    linked_prior_cases = [
        {
            **c,
            "classification": c.get("classification")
            or classify_similarity_score(c.get("similarity_score", 0.0)),
        }
        for c in similar_cases
        if c.get("ticket_id") != ticket.id
    ][:3]

    # 7. HR decisions history
    dec_stmt = (
        select(HRDecision, Employee.name)
        .outerjoin(Employee, HRDecision.reviewer_id == Employee.id)
        .where(HRDecision.ticket_id == ticket.id)
        .order_by(desc(HRDecision.decided_at))
    )
    dec_res = await db.execute(dec_stmt)
    decisions = [
        {
            "id": d.id,
            "ticket_id": d.ticket_id,
            "reviewer_id": d.reviewer_id,
            "reviewer_name": r_name or d.reviewer_id,
            "decision": d.decision,
            "notes": d.notes,
            "modified_recommendation": d.modified_recommendation,
            "decided_at": d.decided_at.isoformat() if d.decided_at else None,
        }
        for d, r_name in dec_res.all()
    ]

    # 8. Ordered audit events for this ticket
    audit_stmt = (
        select(TicketEvent)
        .where(TicketEvent.ticket_id == ticket.id)
        .order_by(asc(TicketEvent.created_at))
    )
    audit_rows = (await db.execute(audit_stmt)).scalars().all()
    audit_events = [
        {
            "id": ev.id,
            "event_type": ev.event_type,
            "actor_type": ev.actor_type,
            "actor_id": ev.actor_id,
            "payload": ev.payload,
            "created_at": ev.created_at.isoformat() if ev.created_at else None,
        }
        for ev in audit_rows
    ]

    summary_obj = _serialize_ticket_summary(ticket, emp)
    return {
        **summary_obj,
        "employee_words": {
            "statements": user_messages if user_messages else [ticket.summary],
            "transcript": transcript,
        },
        "extracted_facts": extracted_facts,
        "cited_clauses": cited_clauses,
        "severity_assessment": {
            "severity": ticket.severity,
            "category": ticket.category,
            "rationale": meta.get(
                "severity_rationale",
                "Assessed under standard company compliance rubric.",
            ),
            "aggravating_factors": meta.get("aggravating_factors", []),
        },
        "evidence": meta.get(
            "evidence",
            {
                "dates": "Recorded at intake",
                "witnesses": "None named",
                "written_records": "None mentioned",
                "prior_reports": "First report",
                "desired_outcome": "Formal review requested",
                "files": [],
            },
        ),
        "linked_prior_cases": linked_prior_cases,
        "patterns_detected": meta.get("patterns_detected", []),
        "recommendation": {
            "suggested_path": meta.get("suggested_path", "Neutral Mediation"),
            "path_label": meta.get(
                "path_label", "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL"
            ),
            "path_rationale": meta.get("path_rationale", ""),
            "action_items": meta.get("action_items", []),
            "modified_recommendation": meta.get("modified_recommendation"),
        },
        "hr_decisions": decisions,
        "audit_events": audit_events,
        "scoring": get_scoring_config(),
    }


@router.get("/tickets/{ticket_id}/files/{file_id}")
async def download_evidence_file(
    ticket_id: str,
    file_id: str,
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Download an uploaded evidence attachment for a ticket (RBAC enforced)."""
    t_res = await db.execute(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.company_id == current_user.company_id,
        )
    )
    ticket = t_res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if current_user.auth_role == "employee" and ticket.employee_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    files = (ticket.metadata_payload or {}).get("evidence", {}).get("files", []) or []
    matched = next(
        (f for f in files if isinstance(f, dict) and f.get("id") == file_id),
        None,
    )
    if not matched:
        raise HTTPException(status_code=404, detail="Evidence file not found on ticket.")

    upload_dir = (Path(__file__).resolve().parent.parent / "uploads" / "evidence").resolve()
    raw_name = Path(matched["filename"]).name
    safe_company = "".join(c for c in current_user.company_id if c.isalnum() or c in ("-", "_")) or "default"
    company_path = (upload_dir / safe_company / raw_name).resolve()
    legacy_path = (upload_dir / raw_name).resolve()

    if company_path.is_relative_to(upload_dir / safe_company) and company_path.exists():
        target_path = company_path
    elif legacy_path.is_relative_to(upload_dir) and legacy_path.exists():
        target_path = legacy_path
    else:
        raise HTTPException(status_code=404, detail="Stored file missing from disk.")

    return FileResponse(
        path=target_path,
        filename=matched.get("original_name") or matched["filename"],
        media_type=matched.get("content_type") or "application/octet-stream",
    )


@router.get("/tickets/{ticket_id}/audit")
async def get_ticket_audit_trail(
    ticket_id: str,
    redacted: bool = Query(False, description="When true, strip PII using redact(record, 'strict')"),
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    Return full ordered append-only audit trail for a ticket, including policy_version_id
    and handbook metadata so past decisions can be re-examined against the governing version.
    """
    t_res = await db.execute(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.company_id == current_user.company_id,
        )
    )
    ticket = t_res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if current_user.auth_role == "employee" and ticket.employee_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    pv_res = await db.execute(
        select(PolicyVersion).where(PolicyVersion.id == ticket.policy_version_id)
    )
    pv = pv_res.scalar_one_or_none()

    rows = (
        await db.execute(
            select(TicketEvent)
            .where(TicketEvent.ticket_id == ticket_id)
            .order_by(asc(TicketEvent.created_at))
        )
    ).scalars().all()

    payload = {
        "ticket_id": ticket_id,
        "policy_version_id": ticket.policy_version_id,
        "policy_version": (
            {
                "id": pv.id,
                "label": pv.label,
                "source_filename": pv.source_filename,
                "ingested_at": pv.ingested_at.isoformat() if pv.ingested_at else None,
                "is_active": pv.is_active,
            }
            if pv
            else None
        ),
        "events": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "actor_type": ev.actor_type,
                "actor_id": ev.actor_id,
                "payload": ev.payload,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in rows
        ],
    }

    if redacted:
        emp_rows = (
            await db.execute(
                select(Employee).where(Employee.company_id == current_user.company_id)
            )
        ).scalars().all()
        return redact(
            payload,
            level="strict",
            known_names=[e.name for e in emp_rows if e.name],
            known_emails=[e.email for e in emp_rows if e.email],
            known_ids=[e.id for e in emp_rows if e.id],
        )
    return payload


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    RBAC-enforced conversation retrieval:
    - employee -> only their own conversations
    - hr_reviewer -> all conversations
    - hr_leadership -> FORBIDDEN (403)
    """
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.company_id == current_user.company_id,
    )
    res = await db.execute(stmt)
    conv = res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if current_user.auth_role == "employee" and conv.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employees may only access their own conversations.",
        )
    has_pending_draft = bool(getattr(conv, "draft_ticket", None) and not conv.ticket_id)
    draft = conv.draft_ticket if has_pending_draft and isinstance(conv.draft_ticket, dict) else {}
    return {
        "id": conv.id,
        "employee_id": conv.employee_id,
        "ticket_id": conv.ticket_id,
        "can_submit_ticket": has_pending_draft,
        "awaiting_ticket_confirmation": has_pending_draft,
        "category": draft.get("category"),
        "severity": draft.get("severity"),
        "final_summary": draft.get("summary"),
        "title": conv.title or "Conflict Conversation",
        "transcript": conv.transcript,
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
        "updated_at": conv.updated_at.isoformat() if getattr(conv, "updated_at", None) else (conv.created_at.isoformat() if conv.created_at else None),
    }


@router.post("/tickets/{ticket_id}/decision")
async def submit_hr_decision(
    ticket_id: str,
    req: HRDecisionRequest,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Record an HR reviewer's approve | modify | reject decision in hr_decisions."""
    row = await record_hr_decision_service(
        ticket_id=ticket_id,
        reviewer=current_user,
        decision=req.decision,
        notes=req.notes,
        modified_recommendation=req.modified_recommendation,
        db=db,
    )
    return {
        "status": "recorded",
        "decision": {
            "id": row.id,
            "ticket_id": row.ticket_id,
            "reviewer_id": row.reviewer_id,
            "decision": row.decision,
            "notes": row.notes,
            "modified_recommendation": row.modified_recommendation,
            "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        },
    }


@router.post("/tickets/{ticket_id}/resolve")
async def resolve_ticket(
    ticket_id: str,
    req: Optional[ResolveTicketRequest] = None,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    Resolve a ticket. Enforces the Human Gate in the service/DB layer:
    returns 409 Conflict unless a matching hr_decisions row exists.
    """
    notes = req.resolution_notes if req else ""
    ticket = await resolve_ticket_service(
        ticket_id=ticket_id, actor=current_user, resolution_notes=notes, db=db
    )
    return {
        "status": "resolved",
        "ticket_id": ticket.id,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
    }


@router.post("/tickets/{ticket_id}/actions")
async def execute_ticket_action(
    ticket_id: str,
    req: DownstreamActionRequest,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    Downstream HR action endpoint (e.g., schedule mediation / assign investigator).
    Also gated by verify_hr_decision_exists -> 409 if no hr_decisions row exists.
    """
    return await execute_downstream_action_service(
        ticket_id=ticket_id,
        action=req.action,
        actor=current_user,
        details=req.details,
        db=db,
    )


@router.get("/analytics/summary")
async def analytics_summary(
    current_user: CurrentUser = Depends(require_role("hr_reviewer", "hr_leadership")),
    db: AsyncSession = Depends(get_db),
):
    """
    Aggregate-only analytics endpoint for hr_leadership and hr_reviewer.
    Reads strictly through load_redacted_ticket_store() so no unredacted PII
    ever enters analytics outputs.
    """
    redacted_records = await load_redacted_ticket_store(
        db,
        level="strict",
        company_id=current_user.company_id,
    )
    return build_analytics_summary(redacted_records)


@router.get("/analytics/dashboard")
async def leadership_dashboard(
    current_user: CurrentUser = Depends(require_role("hr_reviewer", "hr_leadership")),
    db: AsyncSession = Depends(get_db),
):
    """
    Phase 6 Leadership Dashboard dataset (Recharts):
    - Conflict hotspots (count by department)
    - Average resolution time by severity
    - Escalation rate over time
    - Category distribution
    - Redacted case histories for audit trail export
    Every record passes through redact(..., level='strict'). Inaccessible to employee role (403).
    """
    redacted_records = await load_redacted_ticket_store(
        db,
        level="strict",
        company_id=current_user.company_id,
    )
    return build_leadership_dashboard_data(redacted_records)


@router.get("/analytics/bias-report")
async def analytics_bias_report(
    current_user: CurrentUser = Depends(require_role("hr_reviewer", "hr_leadership")),
    db: AsyncSession = Depends(get_db),
):
    """Run the Phase 6 bias-monitoring pass on anonymised closed tickets for the user's company."""
    from api.scripts.bias_monitoring import generate_bias_monitoring_report
    return await generate_bias_monitoring_report(db=db, company_id=current_user.company_id)
