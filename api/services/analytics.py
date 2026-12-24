from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models import Employee, PolicyVersion, Ticket, TicketEvent
from api.services.privacy import redact
from api.services.ticket_gate import compute_sla_deadline

PENDING_STATUSES = ("intake_complete", "in_review")
CLOSED_STATUSES = ("resolved", "closed")
SEVERITY_SCORE_MAP = {"minor": 1, "moderate": 2, "severe": 3}


def _compute_tenure_band(joined_at: Optional[datetime], ref_dt: Optional[datetime]) -> str:
    if not joined_at:
        return "1-3 years"
    ref = ref_dt or datetime.now(timezone.utc)
    if joined_at.tzinfo is None:
        joined_at = joined_at.replace(tzinfo=timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    years = max(0.0, (ref - joined_at).total_seconds() / (365.25 * 86400))
    if years < 1.0:
        return "< 1 year"
    if years <= 3.0:
        return "1-3 years"
    return "3+ years"


async def load_redacted_ticket_store(
    db: AsyncSession,
    level: str = "strict",
    company_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Single redacted access path from the ticket store for ALL analytics and leadership reads.
    Fetches raw records internally and immediately runs every record through redact()
    before returning. No unredacted PII leaves this function.
    """
    emp_stmt = select(Employee)
    pv_stmt = select(PolicyVersion)
    ticket_stmt = select(Ticket).order_by(asc(Ticket.created_at))
    event_stmt = (
        select(TicketEvent)
        .where(TicketEvent.ticket_id.is_not(None))
        .order_by(asc(TicketEvent.created_at))
    )
    if company_id:
        emp_stmt = emp_stmt.where(Employee.company_id == company_id)
        pv_stmt = pv_stmt.where(PolicyVersion.company_id == company_id)
        ticket_stmt = ticket_stmt.where(Ticket.company_id == company_id)
        event_stmt = event_stmt.where(TicketEvent.company_id == company_id)

    emp_rows = (await db.execute(emp_stmt)).scalars().all()
    emp_by_id: Dict[str, Employee] = {e.id: e for e in emp_rows}
    known_names = [e.name for e in emp_rows if e.name]
    known_emails = [e.email for e in emp_rows if e.email]
    known_ids = [e.id for e in emp_rows if e.id]

    pv_rows = (await db.execute(pv_stmt)).scalars().all()
    pv_by_id = {pv.id: pv.label for pv in pv_rows}

    ticket_rows = (await db.execute(ticket_stmt)).scalars().all()

    event_rows = (await db.execute(event_stmt)).scalars().all()
    events_by_ticket: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ev in event_rows:
        events_by_ticket[ev.ticket_id].append(
            {
                "event_type": ev.event_type,
                "actor_type": ev.actor_type,
                "actor_id": ev.actor_id,
                "payload": ev.payload or {},
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
        )

    redacted_records: List[Dict[str, Any]] = []
    for t in ticket_rows:
        emp = emp_by_id.get(t.employee_id)
        meta = t.metadata_payload or {}
        created_dt = t.created_at or datetime.now(timezone.utc)
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=timezone.utc)
        resolved_dt = t.resolved_at
        if resolved_dt and resolved_dt.tzinfo is None:
            resolved_dt = resolved_dt.replace(tzinfo=timezone.utc)
        sla_dl = t.sla_deadline or compute_sla_deadline(t.severity, created_dt)
        if sla_dl.tzinfo is None:
            sla_dl = sla_dl.replace(tzinfo=timezone.utc)

        resolution_hours: Optional[float] = None
        if resolved_dt:
            resolution_hours = round(
                max(0.0, (resolved_dt - created_dt).total_seconds() / 3600.0), 2
            )

        raw_record = {
            "ticket_id": t.id,
            "employee_id": t.employee_id,
            "employee_name": emp.name if emp else t.employee_id,
            "department": emp.department if emp else meta.get("department", "Unknown"),
            "tenure_band": _compute_tenure_band(emp.joined_at if emp else None, created_dt),
            "status": t.status,
            "severity": t.severity,
            "severity_numeric": SEVERITY_SCORE_MAP.get((t.severity or "minor").lower(), 1),
            "category": t.category,
            "summary": t.summary,
            "policy_version_id": t.policy_version_id,
            "policy_version_label": pv_by_id.get(t.policy_version_id, t.policy_version_id),
            "created_at": created_dt.isoformat(),
            "created_date": created_dt.strftime("%Y-%m-%d"),
            "sla_deadline": sla_dl.isoformat(),
            "resolved_at": resolved_dt.isoformat() if resolved_dt else None,
            "resolution_hours": resolution_hours,
            "is_escalated": bool(t.is_escalated),
            "escalated_at": t.escalated_at.isoformat() if t.escalated_at else None,
            "audit_events": events_by_ticket.get(t.id, []),
        }

        redacted_record = redact(
            raw_record,
            level=level,
            known_names=known_names,
            known_emails=known_emails,
            known_ids=known_ids,
        )
        redacted_records.append(redacted_record)

    return redacted_records


def build_analytics_summary(redacted_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute aggregate summary metrics solely from redacted ticket records."""
    now = datetime.now(timezone.utc)
    by_status: Dict[str, int] = defaultdict(int)
    by_severity: Dict[str, int] = defaultdict(int)
    by_category: Dict[str, int] = defaultdict(int)
    by_department: Dict[str, int] = defaultdict(int)
    pending_count = 0
    overdue_count = 0
    escalated_count = 0

    for r in redacted_records:
        by_status[r["status"]] += 1
        by_severity[r["severity"]] += 1
        by_category[r["category"]] += 1
        by_department[r["department"]] += 1
        if r.get("is_escalated"):
            escalated_count += 1
        if r["status"] in PENDING_STATUSES:
            pending_count += 1
            dl = datetime.fromisoformat(r["sla_deadline"])
            if dl < now:
                overdue_count += 1

    return {
        "total_tickets": len(redacted_records),
        "pending_review_count": pending_count,
        "overdue_sla_count": overdue_count,
        "escalated_count": escalated_count,
        "by_status": dict(by_status),
        "by_severity": dict(by_severity),
        "by_category": dict(by_category),
        "by_department": dict(by_department),
    }


def build_leadership_dashboard_data(
    redacted_records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Build all 4 Recharts dashboard datasets plus redacted audit export samples
    exclusively from redacted records.
    """
    summary = build_analytics_summary(redacted_records)

    # 1. Conflict hotspots: ticket count by department (bar)
    conflict_hotspots = sorted(
        [{"department": dept, "count": cnt} for dept, cnt in summary["by_department"].items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    # 2. Average resolution time by severity (bar)
    res_buckets: Dict[str, List[float]] = {"minor": [], "moderate": [], "severe": []}
    for r in redacted_records:
        if r.get("resolution_hours") is not None:
            sev = (r.get("severity") or "minor").lower()
            if sev in res_buckets:
                res_buckets[sev].append(float(r["resolution_hours"]))

    avg_resolution_by_severity = []
    for sev in ("minor", "moderate", "severe"):
        vals = res_buckets[sev]
        avg_hrs = round(sum(vals) / len(vals), 2) if vals else 0.0
        avg_resolution_by_severity.append(
            {
                "severity": sev.capitalize(),
                "avg_hours": avg_hrs,
                "resolved_count": len(vals),
            }
        )

    # 3. Escalation rate over time (line) — grouped by week/day bucket
    time_buckets: Dict[str, Tuple[int, int]] = {}
    for r in redacted_records:
        dt = datetime.fromisoformat(r["created_at"])
        # Weekly bucket (Monday start YYYY-MM-DD) for smooth trend line
        bucket = dt.strftime("%Y-%m-%d")
        tot, esc = time_buckets.get(bucket, (0, 0))
        time_buckets[bucket] = (tot + 1, esc + (1 if r.get("is_escalated") else 0))

    escalation_rate_over_time = []
    for date_key in sorted(time_buckets.keys()):
        tot, esc = time_buckets[date_key]
        rate = round((esc / tot) * 100.0, 1) if tot > 0 else 0.0
        escalation_rate_over_time.append(
            {
                "date": date_key,
                "total_cases": tot,
                "escalated_cases": esc,
                "escalation_rate_pct": rate,
            }
        )

    # 4. Category distribution (pie)
    category_distribution = sorted(
        [{"category": cat, "count": cnt} for cat, cnt in summary["by_category"].items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    # 5. Redacted case histories for leadership redacted audit export
    redacted_cases = [
        {
            "case_ref": r["ticket_id"],
            "department": r["department"],
            "category": r["category"],
            "severity": r["severity"],
            "status": r["status"],
            "policy_version_id": r["policy_version_id"],
            "policy_version_label": r["policy_version_label"],
            "created_at": r["created_at"],
            "is_escalated": r["is_escalated"],
            "summary": r["summary"],
            "audit_events": r["audit_events"],
        }
        for r in redacted_records
    ]

    return {
        "redacted": True,
        "summary": summary,
        "conflict_hotspots": conflict_hotspots,
        "avg_resolution_time_by_severity": avg_resolution_by_severity,
        "escalation_rate_over_time": escalation_rate_over_time,
        "category_distribution": category_distribution,
        "redacted_cases": redacted_cases,
    }
