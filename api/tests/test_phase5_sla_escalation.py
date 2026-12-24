import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from api.config import settings
from api.database import AsyncSessionLocal
from api.main import app, lifespan
from api.models import Ticket, TicketEvent
from api.services.escalation import run_sla_escalation_sweep
from api.services.notifications import (
    clear_console_dispatch_log,
    get_console_dispatch_log,
    notify,
)
from api.services.ticket_gate import compute_sla_deadline


@pytest_asyncio.fixture
async def async_client():
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


async def _cleanup_ticket(ticket_id: str):
    async with AsyncSessionLocal() as session:
        await session.execute(text("DELETE FROM hr_decisions WHERE ticket_id = :tid"), {"tid": ticket_id})
        await session.execute(text("DELETE FROM conversations WHERE ticket_id = :tid"), {"tid": ticket_id})
        await session.execute(text("DELETE FROM tickets WHERE id = :tid"), {"tid": ticket_id})
        await session.commit()


def test_sla_deadline_reads_config_and_seconds_override(monkeypatch):
    base = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)

    assert compute_sla_deadline("severe", base) == base + timedelta(hours=settings.SLA_HOURS_SEVERE)
    assert compute_sla_deadline("moderate", base) == base + timedelta(hours=settings.SLA_HOURS_MODERATE)
    assert compute_sla_deadline("minor", base) == base + timedelta(hours=settings.SLA_HOURS_MINOR)

    # Seconds-level parameter override
    assert compute_sla_deadline("severe", base, override_seconds=10) == base + timedelta(seconds=10)

    # Seconds-level config override
    monkeypatch.setattr(settings, "SLA_SECONDS_OVERRIDE", 10)
    assert compute_sla_deadline("moderate", base) == base + timedelta(seconds=10)


@pytest.mark.asyncio
async def test_10_second_sla_escalates_once_notifies_once_writes_one_audit_row(async_client: AsyncClient):
    """
    Required Phase 5 test:
    Create a ticket with a 10-second SLA, wait, assert it escalated exactly once,
    notified once, wrote exactly one 'sla_breach_escalated' audit row, and emitted a PII-light summary.
    """
    clear_console_dispatch_log()
    ticket_id = f"TCK-SLA-{str(uuid.uuid4())[:8].upper()}"
    now = datetime.now(timezone.utc)
    sla_10s = compute_sla_deadline("severe", created_at=now, override_seconds=10)

    async with AsyncSessionLocal() as session:
        pv_id = (
            await session.execute(text("SELECT id FROM policy_versions WHERE is_active = TRUE LIMIT 1"))
        ).scalar()
        ticket = Ticket(
            id=ticket_id,
            employee_id="EMP001",  # Elena Vance (Engineering)
            status="in_review",
            severity="severe",
            category="Retaliation & Whistleblower",
            summary='Verbatim quote: "John Smith threatened me in Engineering standup."',
            policy_version_id=pv_id,
            created_at=now,
            sla_deadline=sla_10s,
            is_escalated=False,
            metadata_payload={
                "extracted_facts": {
                    "what": "Threatened demotion",
                    "who": "John Smith",
                    "when": "Yesterday",
                    "where": "Standup",
                }
            },
        )
        session.add(ticket)
        await session.commit()

    try:
        # Before 10s expires, sweep must NOT escalate this ticket
        pre_res = await run_sla_escalation_sweep(candidate_ids_override=[ticket_id])
        assert ticket_id not in pre_res["escalated_ids"]
        assert len(get_console_dispatch_log()) == 0

        # Wait past the 10-second SLA window
        await asyncio.sleep(10.5)

        # First sweep after SLA breach -> escalates once, notifies once, writes 1 audit row
        res1 = await run_sla_escalation_sweep(candidate_ids_override=[ticket_id])
        assert res1["escalated_ids"] == [ticket_id]

        # Re-run sweeps -> idempotent (never escalates or notifies twice)
        res2 = await run_sla_escalation_sweep()
        res3 = await run_sla_escalation_sweep(candidate_ids_override=[ticket_id])
        assert ticket_id not in res2["escalated_ids"]
        assert ticket_id not in res3["escalated_ids"]

        # Verify exactly one notification sent
        logs = get_console_dispatch_log()
        matching_logs = [entry for entry in logs if ticket_id in entry["message"]]
        assert len(matching_logs) == 1
        msg = matching_logs[0]["message"]
        # PII-light check: must include category, severity, department; must NOT leak names or quotes
        assert "Retaliation & Whistleblower" in msg
        assert "SEVERE" in msg.upper()
        assert "Engineering" in msg
        assert "Elena" not in msg and "Vance" not in msg
        assert "John" not in msg and "Smith" not in msg
        assert "threatened me" not in msg.lower()

        # Verify ticket marked escalated and exactly one audit row written
        async with AsyncSessionLocal() as session:
            t_row = (await session.execute(select(Ticket).where(Ticket.id == ticket_id))).scalar_one()
            assert t_row.is_escalated is True
            assert t_row.escalated_at is not None

            ev_rows = (
                await session.execute(
                    select(TicketEvent)
                    .where(TicketEvent.ticket_id == ticket_id)
                    .where(TicketEvent.event_type == "sla_breach_escalated")
                )
            ).scalars().all()
            assert len(ev_rows) == 1
    finally:
        clear_console_dispatch_log()
        await _cleanup_ticket(ticket_id)


@pytest.mark.asyncio
async def test_sla_sweep_isolates_per_ticket_failures_and_pins_escalated(async_client: AsyncClient):
    """
    Verify one failing ticket in a sweep does not abort escalation for other breached tickets,
    and escalated tickets are pinned to the top of GET /tickets.
    """
    clear_console_dispatch_log()
    t_fail = f"TCK-FAIL-{str(uuid.uuid4())[:6].upper()}"
    t_ok = f"TCK-OK-{str(uuid.uuid4())[:6].upper()}"
    t_non_esc_severe = f"TCK-SEV-{str(uuid.uuid4())[:6].upper()}"
    past_dl = datetime.now(timezone.utc) - timedelta(minutes=10)
    future_dl = datetime.now(timezone.utc) + timedelta(hours=3)

    async with AsyncSessionLocal() as session:
        pv_id = (
            await session.execute(text("SELECT id FROM policy_versions WHERE is_active = TRUE LIMIT 1"))
        ).scalar()
        for tid, sev, dl in [
            (t_fail, "minor", past_dl),
            (t_ok, "minor", past_dl),
            (t_non_esc_severe, "severe", future_dl),
        ]:
            session.add(
                Ticket(
                    id=tid,
                    employee_id="EMP004",
                    status="in_review",
                    severity=sev,
                    category="Paid Time Off & Leave",
                    summary=f"Test isolation {tid}",
                    policy_version_id=pv_id,
                    created_at=past_dl,
                    sla_deadline=dl,
                    is_escalated=False,
                )
            )
        await session.commit()

    async def flaky_notifier(channel: str, message: str, subject=None):
        if t_fail in message:
            raise RuntimeError("Simulated webhook failure")
        return await notify(channel, message, subject=subject)

    try:
        sweep = await run_sla_escalation_sweep(
            notifier=flaky_notifier,
            candidate_ids_override=[t_fail, t_ok],
        )
        assert t_ok in sweep["escalated_ids"]
        assert any(e["ticket_id"] == t_fail for e in sweep["errors"])

        # Verify escalated minor ticket t_ok is pinned ABOVE non-escalated severe ticket t_non_esc_severe
        login_res = await async_client.post(
            "/auth/login",
            json={"identifier": "EMP030", "password": settings.DEMO_DEFAULT_PASSWORD},
        )
        hr_tok = login_res.json()["access_token"]
        queue_res = await async_client.get(
            "/tickets?queue=pending",
            headers={"Authorization": f"Bearer {hr_tok}"},
        )
        assert queue_res.status_code == 200
        ids = [t["id"] for t in queue_res.json()["tickets"]]
        assert ids.index(t_ok) < ids.index(t_non_esc_severe)
    finally:
        clear_console_dispatch_log()
        for tid in (t_fail, t_ok, t_non_esc_severe):
            await _cleanup_ticket(tid)
