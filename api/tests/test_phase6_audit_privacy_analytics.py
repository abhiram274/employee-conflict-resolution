import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from api.config import settings
from api.database import AsyncSessionLocal
from api.main import app, lifespan
from api.models import Employee, Ticket, TicketEvent
from api.scripts.bias_monitoring import generate_bias_monitoring_report
from api.scripts.seed_synthetic_data import SAMPLE_EMPLOYEES
from api.services.privacy import redact


@pytest_asyncio.fixture
async def async_client():
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


async def _login(client: AsyncClient, identifier: str) -> str:
    res = await client.post(
        "/auth/login",
        json={"identifier": identifier, "password": settings.DEMO_DEFAULT_PASSWORD},
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_redact_strips_pii_with_coherent_pseudonyms():
    """Verify redact() strips names, emails, employee IDs, and verbatim quotes with stable pseudonyms."""
    record = {
        "ticket_id": "TCK-TEST-1234",
        "employee_id": "EMP001",
        "employee_name": "Elena Vance",
        "reviewer_name": "Zoe Kravitz",
        "summary": 'Elena Vance (elena.vance@company.org, EMP001) reported Sarah Connor said "You will be demoted tomorrow".',
    }
    redacted = redact(
        record,
        level="strict",
        known_names=["Elena Vance", "Zoe Kravitz", "Sarah Connor"],
        known_emails=["elena.vance@company.org"],
        known_ids=["EMP001"],
    )
    serialized = json.dumps(redacted)
    assert "Elena" not in serialized and "Vance" not in serialized
    assert "Zoe" not in serialized and "Kravitz" not in serialized
    assert "Sarah" not in serialized and "Connor" not in serialized
    assert "elena.vance@company.org" not in serialized
    assert "EMP001" not in serialized
    assert "You will be demoted tomorrow" not in serialized
    assert "Employee A" in serialized
    assert "[redacted quote]" in serialized
    assert redacted["ticket_id"].startswith("CASE-")


@pytest.mark.asyncio
async def test_ticket_events_append_only_trigger_blocks_update_and_delete(async_client: AsyncClient):
    """
    Required Phase 6 test:
    Enforce append-only on ticket_events with a Postgres trigger that raises on UPDATE or DELETE.
    Prove it with a test that tries both and fails.
    """
    ev_id = f"EV-IMMUT-{str(uuid.uuid4())[:8]}"
    async with AsyncSessionLocal() as session:
        session.add(
            TicketEvent(
                id=ev_id,
                ticket_id=None,
                event_type="audit_immutability_probe",
                actor_type="system",
                actor_id="test_suite",
                payload={"probe": True},
            )
        )
        await session.commit()

        # Attempt UPDATE -> must raise PostgreSQL trigger exception
        with pytest.raises(Exception) as upd_exc:
            await session.execute(
                text("UPDATE ticket_events SET event_type = 'tampered' WHERE id = :id"),
                {"id": ev_id},
            )
            await session.commit()
        assert "append-only" in str(upd_exc.value).lower()
        await session.rollback()

        # Attempt DELETE -> must raise PostgreSQL trigger exception
        with pytest.raises(Exception) as del_exc:
            await session.execute(
                text("DELETE FROM ticket_events WHERE id = :id"),
                {"id": ev_id},
            )
            await session.commit()
        assert "append-only" in str(del_exc.value).lower()
        await session.rollback()


@pytest.mark.asyncio
async def test_full_ordered_audit_trail_and_policy_version(async_client: AsyncClient):
    """Verify GET /tickets/{id}/audit returns ordered agent, HR, and escalation events + policy_version_id."""
    hr_tok = await _login(async_client, "EMP030")
    hr_h = {"Authorization": f"Bearer {hr_tok}"}
    ticket_id = f"TCK-AUD-{str(uuid.uuid4())[:8].upper()}"
    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as session:
        pv_id = (
            await session.execute(text("SELECT id FROM policy_versions WHERE is_active = TRUE LIMIT 1"))
        ).scalar()
        session.add(
            Ticket(
                id=ticket_id,
                employee_id="EMP001",
                status="in_review",
                severity="severe",
                category="Retaliation & Whistleblower",
                summary='Elena Vance reported "retaliation by Sarah Connor".',
                policy_version_id=pv_id,
                created_at=now - timedelta(minutes=5),
                sla_deadline=now - timedelta(minutes=1),
            )
        )
        session.add_all(
            [
                TicketEvent(
                    id=str(uuid.uuid4()),
                    ticket_id=ticket_id,
                    event_type="pipeline_node_decide",
                    actor_type="agent",
                    actor_id="intake_agent",
                    payload={"verdict": "eligible"},
                    created_at=now - timedelta(minutes=4),
                ),
                TicketEvent(
                    id=str(uuid.uuid4()),
                    ticket_id=ticket_id,
                    event_type="sla_breach_escalated",
                    actor_type="system",
                    actor_id="sla_scheduler",
                    payload={"severity": "severe"},
                    created_at=now - timedelta(minutes=2),
                ),
            ]
        )
        await session.commit()

    # Record an HR decision
    dec = await async_client.post(
        f"/tickets/{ticket_id}/decision",
        headers=hr_h,
        json={"decision": "approve", "notes": "Approved after reviewing Elena Vance case."},
    )
    assert dec.status_code == 200

    # Full unredacted audit trail for HR reviewer
    aud_res = await async_client.get(f"/tickets/{ticket_id}/audit", headers=hr_h)
    assert aud_res.status_code == 200
    aud = aud_res.json()
    assert aud["policy_version_id"] == pv_id
    assert aud["policy_version"]["id"] == pv_id
    event_types = [e["event_type"] for e in aud["events"]]
    assert event_types == ["pipeline_node_decide", "sla_breach_escalated", "hr_decision_recorded"]

    # Redacted audit trail strips PII
    red_res = await async_client.get(f"/tickets/{ticket_id}/audit?redacted=true", headers=hr_h)
    assert red_res.status_code == 200
    red_text = json.dumps(red_res.json())
    assert "Elena" not in red_text and "Vance" not in red_text and "EMP001" not in red_text

    # Remove test ticket from pending queue (ticket_events stays append-only)
    async with AsyncSessionLocal() as session:
        await session.execute(text("DELETE FROM hr_decisions WHERE ticket_id = :t"), {"t": ticket_id})
        await session.execute(text("DELETE FROM tickets WHERE id = :t"), {"t": ticket_id})
        await session.commit()


@pytest.mark.asyncio
async def test_analytics_endpoints_never_leak_seeded_real_names_and_block_employees(async_client: AsyncClient):
    """
    Required Phase 6 test:
    Assert NO analytics endpoint response matches any seeded real name, email, or ID,
    and assert employee role is blocked (403) while hr_leadership has full access to all 4 chart datasets.
    """
    emp_tok = await _login(async_client, "EMP001")
    lead_tok = await _login(async_client, "EMP005")
    emp_h = {"Authorization": f"Bearer {emp_tok}"}
    lead_h = {"Authorization": f"Bearer {lead_tok}"}

    # Employee role must be blocked from all analytics endpoints
    assert (await async_client.get("/analytics/summary", headers=emp_h)).status_code == 403
    assert (await async_client.get("/analytics/dashboard", headers=emp_h)).status_code == 403
    assert (await async_client.get("/analytics/bias-report", headers=emp_h)).status_code == 403

    # Leadership gets all analytics & Recharts dashboard datasets
    sum_res = await async_client.get("/analytics/summary", headers=lead_h)
    dash_res = await async_client.get("/analytics/dashboard", headers=lead_h)
    bias_res = await async_client.get("/analytics/bias-report", headers=lead_h)
    assert sum_res.status_code == 200
    assert dash_res.status_code == 200
    assert bias_res.status_code == 200

    dash = dash_res.json()
    assert dash["redacted"] is True
    assert "conflict_hotspots" in dash
    assert "avg_resolution_time_by_severity" in dash
    assert "escalation_rate_over_time" in dash
    assert "category_distribution" in dash
    assert "redacted_cases" in dash

    # Verify zero seeded real names, emails, or employee IDs appear in ANY analytics response
    async with AsyncSessionLocal() as session:
        db_emps = (await session.execute(select(Employee))).scalars().all()

    forbidden_tokens = set()
    for e in db_emps:
        if e.name:
            forbidden_tokens.add(e.name.lower())
        if e.email:
            forbidden_tokens.add(e.email.lower())
        if e.id:
            forbidden_tokens.add(e.id.lower())
    for se in SAMPLE_EMPLOYEES:
        forbidden_tokens.add(se["name"].lower())
        forbidden_tokens.add(se["email"].lower())
        forbidden_tokens.add(se["id"].lower())

    combined_payload = json.dumps(
        {
            "summary": sum_res.json(),
            "dashboard": dash,
            "bias_report": bias_res.json(),
        }
    ).lower()

    for token in forbidden_tokens:
        assert token not in combined_payload, f"PII leak detected in analytics payload: '{token}'"


@pytest.mark.asyncio
async def test_bias_monitoring_pass_report_contains_caveat(async_client: AsyncClient):
    """Verify bias-monitoring pass samples anonymised closed tickets and includes the fairness caveat."""
    async with AsyncSessionLocal() as session:
        report = await generate_bias_monitoring_report(db=session)

    assert report["sampled_closed_tickets"] > 0
    assert len(report["by_department"]) > 0
    assert len(report["by_tenure_band"]) > 0
    md = report["markdown"]
    assert "Mean Severity by Department" in md
    assert "Mean Severity by Tenure Band" in md
    assert "does **not** certify fairness" in md
