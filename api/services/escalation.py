import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional

from langchain_core.messages import HumanMessage
from sqlalchemy import select, text

from api.agents.pipeline import get_llm
from api.database import AsyncSessionLocal
from api.models import Employee, Ticket, TicketEvent
from api.prompts import ESCALATION_SUMMARY_SYSTEM_PROMPT
from api.services.llm_client import invoke_llm_with_retry
from api.services.notifications import notify

logger = logging.getLogger("sla_escalation")


def format_ticket_age(created_at: Optional[datetime], now: Optional[datetime] = None) -> str:
    """Format elapsed ticket age cleanly (e.g., '2d 4h', '5h 12m', '14s')."""
    if not created_at:
        return "unknown age"
    ref_now = now or datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    total_sec = max(0, int((ref_now - created_at).total_seconds()))
    days, rem = divmod(total_sec, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


_GENERIC_ROLE_TOKENS = {
    "my", "the", "and", "for", "with", "from", "our", "her", "his", "their",
    "manager", "supervisor", "director", "lead", "team", "group", "project",
    "colleague", "coworker", "co-worker", "teammate", "employee", "boss",
    "peer", "vice", "president", "operator", "contractor", "unspecified",
    "workplace", "party", "department", "staff", "personnel", "senior",
    "junior", "head", "chief", "officer", "specialist", "engineer",
}


def _scrub_pii_tokens(
    text_value: str,
    forbidden_names: Optional[Iterable[str]] = None,
    preserved_terms: Optional[Iterable[str]] = None,
) -> str:
    cleaned = re.sub(r'["“”][^"“”]{3,}["“”]', "[redacted-quote]", text_value or "")
    preserved = set(_GENERIC_ROLE_TOKENS)
    for term in preserved_terms or []:
        for tok in re.findall(r"[a-zA-Z0-9_-]+", (term or "").lower()):
            if len(tok) >= 2:
                preserved.add(tok)

    for name in forbidden_names or []:
        n = (name or "").strip()
        if len(n) >= 2:
            # Always redact the full phrase when it isn't purely a preserved department label
            if n.lower() not in preserved:
                cleaned = re.sub(re.escape(n), "[redacted]", cleaned, flags=re.IGNORECASE)
            for part in re.findall(r"[a-zA-Z0-9_-]+", n):
                if len(part) >= 3 and part.lower() not in preserved:
                    cleaned = re.sub(rf"\b{re.escape(part)}\b", "[redacted]", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


async def generate_escalation_summary(
    ticket_id: str,
    category: str,
    severity: str,
    age_str: str,
    department: str,
    forbidden_names: Optional[Iterable[str]] = None,
) -> str:
    """
    Generate a short, PII-light escalation summary using the LLM (or grounded template fallback).
    Contains ONLY category, severity, age, department, and ticket reference ID.
    Never passes reporter name, accused name, or verbatim quotes.
    """
    llm = get_llm()
    summary: Optional[str] = None

    if llm:
        prompt = ESCALATION_SUMMARY_SYSTEM_PROMPT.format(
            ticket_id=ticket_id,
            category=category,
            severity=severity,
            age=age_str,
            department=department,
        )
        candidate = await invoke_llm_with_retry(
            llm,
            [HumanMessage(content=prompt)],
            context_label=f"escalation_summary:{ticket_id}",
        )
        if candidate:
            summary = candidate

    if not summary:
        summary = (
            f"SLA Breach Alert [{ticket_id}]: A {severity.upper()} '{category}' case in the "
            f"{department} department has exceeded its HR review SLA (age: {age_str}) and requires immediate attention."
        )

    return _scrub_pii_tokens(
        summary,
        forbidden_names=forbidden_names,
        preserved_terms=[department] if department else None,
    )


async def escalate_single_ticket(
    ticket_id: str,
    session_factory=None,
    notifier: Callable = notify,
    company_id: Optional[str] = None,
) -> bool:
    """
    Idempotently escalates a single SLA-breached ticket.
    Returns True if this call performed the escalation, False if already escalated/not eligible.
    """
    now = datetime.now(timezone.utc)
    sf = session_factory or AsyncSessionLocal

    async with sf() as session:
        async with session.begin():
            # 1. Check if an escalation audit event already exists (defense-in-depth idempotency)
            existing_ev = await session.execute(
                select(TicketEvent.id)
                .where(TicketEvent.ticket_id == ticket_id)
                .where(TicketEvent.event_type == "sla_breach_escalated")
                .limit(1)
            )
            if existing_ev.scalar_one_or_none() is not None:
                await session.execute(
                    text(
                        "UPDATE tickets SET is_escalated = TRUE, escalated_at = COALESCE(escalated_at, :now) "
                        "WHERE id = :tid"
                    ),
                    {"tid": ticket_id, "now": now},
                )
                return False

            # 2. Atomic conditional claim: only claim if status='in_review', not escalated, and past sla_deadline
            claim_sql = (
                "UPDATE tickets "
                "SET is_escalated = TRUE, escalated_at = :now "
                "WHERE id = :tid "
                "  AND status = 'in_review' "
                "  AND is_escalated = FALSE "
                "  AND sla_deadline IS NOT NULL "
                "  AND sla_deadline < :now "
            )
            params: Dict[str, Any] = {"tid": ticket_id, "now": now}
            if company_id:
                claim_sql += "  AND company_id = :cid "
                params["cid"] = company_id
            claim_sql += "RETURNING id"
            claim_res = await session.execute(text(claim_sql), params)
            claimed = claim_res.scalar_one_or_none()
            if not claimed:
                return False

            # 3. Load minimal metadata for PII-light summary
            row = (
                await session.execute(
                    select(Ticket, Employee.department, Employee.name)
                    .outerjoin(Employee, Ticket.employee_id == Employee.id)
                    .where(Ticket.id == ticket_id)
                )
            ).first()
            if not row:
                return False

            ticket, emp_dept, reporter_name = row
            meta = ticket.metadata_payload or {}
            department = emp_dept or meta.get("department", "Unknown")
            age_str = format_ticket_age(ticket.created_at, now=now)
            accused_hint = meta.get("extracted_facts", {}).get("who")

            summary = await generate_escalation_summary(
                ticket_id=ticket.id,
                category=ticket.category,
                severity=ticket.severity,
                age_str=age_str,
                department=department,
                forbidden_names=[reporter_name, accused_hint] if reporter_name or accused_hint else None,
            )

            # Lookup senior management / leadership recipients strictly within this ticket's company
            leadership_rows = (
                await session.execute(
                    select(Employee.email, Employee.role).where(
                        Employee.company_id == ticket.company_id,
                        Employee.auth_role == "hr_leadership",
                    )
                )
            ).all()
            leadership_emails = [r.email for r in leadership_rows if r.email]
            leadership_roles = sorted({r.role for r in leadership_rows if r.role})

            # 4. Append immutable audit row
            audit_event = TicketEvent(
                id=str(uuid.uuid4()),
                company_id=ticket.company_id,
                ticket_id=ticket.id,
                event_type="sla_breach_escalated",
                actor_type="system",
                actor_id="sla_scheduler",
                payload={
                    "category": ticket.category,
                    "severity": ticket.severity,
                    "department": department,
                    "age": age_str,
                    "sla_deadline": ticket.sla_deadline.isoformat() if ticket.sla_deadline else None,
                    "escalated_at": now.isoformat(),
                    "escalation_summary": summary,
                    "notified_leadership_roles": leadership_roles,
                    "notified_leadership_count": len(leadership_emails),
                },
            )
            session.add(audit_event)

    # 5. Fire unified notification after DB commit succeeds
    notify_kwargs: Dict[str, Any] = {
        "subject": f"[SLA Escalation] {ticket.severity.upper()} {ticket.category} ({department})",
    }
    if leadership_emails and notifier is notify:
        notify_kwargs["recipients"] = leadership_emails
    await notifier("all", summary, **notify_kwargs)
    logger.warning(f"SLA breach escalated ticket {ticket.id} ({ticket.severity}, {department})")
    return True


async def run_sla_escalation_sweep(
    session_factory=None,
    notifier: Callable = notify,
    candidate_ids_override: Optional[List[str]] = None,
    company_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    APScheduler job body:
    Finds tickets where status='in_review' AND sla_deadline < now() AND NOT already escalated.
    Processes each ticket inside its own try/except so one failure never kills the run.
    """
    now = datetime.now(timezone.utc)
    sf = session_factory or AsyncSessionLocal
    if candidate_ids_override is not None:
        candidate_ids = list(candidate_ids_override)
    else:
        async with sf() as session:
            stmt = (
                select(Ticket.id)
                .where(Ticket.status == "in_review")
                .where(Ticket.sla_deadline.is_not(None))
                .where(Ticket.sla_deadline < now)
                .where(Ticket.is_escalated == False)
            )
            if company_id:
                stmt = stmt.where(Ticket.company_id == company_id)
            rows = (await session.execute(stmt)).all()
            candidate_ids = [r[0] for r in rows]

    escalated_ids: List[str] = []
    skipped_ids: List[str] = []
    errors: List[Dict[str, str]] = []

    for tid in candidate_ids:
        try:
            did_escalate = await escalate_single_ticket(
                tid, session_factory=sf, notifier=notifier, company_id=company_id
            )
            if did_escalate:
                escalated_ids.append(tid)
            else:
                skipped_ids.append(tid)
        except Exception as exc:
            logger.error(f"SLA escalation failed for ticket {tid}: {exc}", exc_info=True)
            errors.append({"ticket_id": tid, "error": str(exc)})

    return {
        "checked": len(candidate_ids),
        "escalated_ids": escalated_ids,
        "skipped_ids": skipped_ids,
        "errors": errors,
    }
