import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from api.main import app, lifespan
from api.database import AsyncSessionLocal
from api.models import Conversation, Ticket
from api.config import settings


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


async def _create_test_ticket(employee_id: str = "EMP001", severity: str = "severe") -> str:
    ticket_id = f"TCK-P4-{str(uuid.uuid4())[:8].upper()}"
    conv_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as session:
        pv_res = await session.execute(
            text("SELECT id FROM policy_versions WHERE is_active = TRUE LIMIT 1")
        )
        pv_id = pv_res.scalar()

        ticket = Ticket(
            id=ticket_id,
            employee_id=employee_id,
            status="in_review",
            severity=severity,
            category="Retaliation & Whistleblower",
            summary="Test Phase 4 Human Gate & RBAC ticket.",
            policy_version_id=pv_id,
            metadata_payload={
                "extracted_facts": {
                    "what": "Manager threatened demotion after audit report",
                    "who": "Engineering Manager",
                    "when": "Last week",
                    "where": "1:1 meeting",
                },
                "cited_clause_refs": ["1.4"],
                "severity_rationale": "Severe due to whistleblower retaliation.",
                "aggravating_factors": ["Retaliation risk"],
                "evidence": {
                    "dates": "Last week",
                    "witnesses": "None",
                    "written_records": "Email thread",
                    "prior_reports": "First report",
                    "desired_outcome": "Formal investigation",
                    "files": [],
                },
                "suggested_path": "Formal Investigation",
                "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
                "path_rationale": "Severe statutory risk.",
                "action_items": ["Assign investigator"],
            },
        )
        conv = Conversation(
            id=conv_id,
            employee_id=employee_id,
            ticket_id=ticket_id,
            transcript=[
                {
                    "role": "user",
                    "content": "My manager threatened to demote me after I reported billing issues.",
                }
            ],
        )
        session.add(ticket)
        session.add(conv)
        await session.commit()
    return ticket_id


async def _cleanup_test_ticket(ticket_id: str):
    async with AsyncSessionLocal() as session:
        await session.execute(text("DELETE FROM hr_decisions WHERE ticket_id = :tid"), {"tid": ticket_id})
        await session.execute(text("DELETE FROM conversations WHERE ticket_id = :tid"), {"tid": ticket_id})
        await session.execute(text("DELETE FROM tickets WHERE id = :tid"), {"tid": ticket_id})
        await session.commit()


@pytest.mark.asyncio
async def test_human_gate_direct_resolve_without_decision_fails_409(async_client: AsyncClient):
    """
    Required Phase 4 test:
    POST directly to /tickets/{id}/resolve with a valid hr_reviewer token
    and NO hr_decisions row -> must fail with 409 Conflict.
    """
    ticket_id = await _create_test_ticket(employee_id="EMP001", severity="severe")
    try:
        hr_token = await _login(async_client, "EMP030")
        headers = {"Authorization": f"Bearer {hr_token}"}

        resolve_res = await async_client.post(f"/tickets/{ticket_id}/resolve", headers=headers, json={})
        assert resolve_res.status_code == 409, resolve_res.text
        assert "hr_decisions" in resolve_res.json()["detail"].lower()

        action_res = await async_client.post(
            f"/tickets/{ticket_id}/actions",
            headers=headers,
            json={"action": "dispatch_investigator", "details": "Bypass attempt"},
        )
        assert action_res.status_code == 409, action_res.text

        detail_res = await async_client.get(f"/tickets/{ticket_id}", headers=headers)
        assert detail_res.status_code == 200
        assert detail_res.json()["status"] == "in_review"
        assert detail_res.json()["resolved_at"] is None
    finally:
        await _cleanup_test_ticket(ticket_id)


@pytest.mark.asyncio
async def test_human_gate_approve_modify_reject_and_db_trigger(async_client: AsyncClient):
    """
    Verify approve/modify allow resolution, reject blocks resolution (409),
    and the PostgreSQL trigger blocks raw SQL transition to 'resolved'.
    """
    t_approve = await _create_test_ticket(employee_id="EMP001", severity="moderate")
    t_reject = await _create_test_ticket(employee_id="EMP001", severity="minor")
    try:
        hr_token = await _login(async_client, "EMP030")
        headers = {"Authorization": f"Bearer {hr_token}"}

        # 1. Verify raw DB trigger blocks resolving without hr_decisions
        async with AsyncSessionLocal() as session:
            with pytest.raises(Exception):
                await session.execute(
                    text("UPDATE tickets SET status = 'resolved' WHERE id = :tid"),
                    {"tid": t_approve},
                )
                await session.commit()
            await session.rollback()

        # 2. Record 'modify' decision on t_approve, execute downstream action, then resolve
        mod_res = await async_client.post(
            f"/tickets/{t_approve}/decision",
            headers=headers,
            json={
                "decision": "modify",
                "notes": "Escalating from mediation to formal investigation due to supervisor hierarchy.",
                "modified_recommendation": {
                    "suggested_path": "Formal Investigation",
                    "rationale": "Reporting-line imbalance verified.",
                    "action_items": ["Assign senior investigator"],
                },
            },
        )
        assert mod_res.status_code == 200, mod_res.text

        act_res = await async_client.post(
            f"/tickets/{t_approve}/actions",
            headers=headers,
            json={"action": "assign_investigator", "details": "Assigned after HR modify"},
        )
        assert act_res.status_code == 200, act_res.text

        res_ok = await async_client.post(
            f"/tickets/{t_approve}/resolve",
            headers=headers,
            json={"resolution_notes": "Resolved after HR decision."},
        )
        assert res_ok.status_code == 200, res_ok.text
        assert res_ok.json()["status"] == "resolved"

        # 3. Record 'reject' decision on t_reject -> resolve must still return 409
        rej_res = await async_client.post(
            f"/tickets/{t_reject}/decision",
            headers=headers,
            json={"decision": "reject", "notes": "Insufficient grounds after review."},
        )
        assert rej_res.status_code == 200, rej_res.text

        res_blocked = await async_client.post(f"/tickets/{t_reject}/resolve", headers=headers, json={})
        assert res_blocked.status_code == 409, res_blocked.text
    finally:
        await _cleanup_test_ticket(t_approve)
        await _cleanup_test_ticket(t_reject)


@pytest.mark.asyncio
async def test_rbac_access_rules_and_evidence_upload_across_roles(async_client: AsyncClient):
    """
    Verify FastAPI RBAC dependencies enforce:
    - Unauthenticated -> 401
    - employee -> only their own tickets & conversations, forbidden from HR actions/analytics
    - hr_reviewer -> all tickets, full detail (ordered fields + full clause text), may decide
    - hr_leadership -> aggregate analytics only, forbidden from individual ticket/conversation detail
    """
    t_emp1 = await _create_test_ticket(employee_id="EMP001", severity="severe")
    t_emp2 = await _create_test_ticket(employee_id="EMP002", severity="minor")
    try:
        assert (await async_client.get("/tickets")).status_code == 401
        assert (await async_client.get("/analytics/summary")).status_code == 401

        emp1_token = await _login(async_client, "EMP001")
        hr_token = await _login(async_client, "EMP030")
        lead_token = await _login(async_client, "EMP005")

        emp1_headers = {"Authorization": f"Bearer {emp1_token}"}
        hr_headers = {"Authorization": f"Bearer {hr_token}"}
        lead_headers = {"Authorization": f"Bearer {lead_token}"}

        # Employee rules
        emp_list = await async_client.get("/tickets", headers=emp1_headers)
        assert emp_list.status_code == 200
        emp_ticket_owners = {t["employee_id"] for t in emp_list.json()["tickets"]}
        assert emp_ticket_owners <= {"EMP001"}

        assert (await async_client.get(f"/tickets/{t_emp1}", headers=emp1_headers)).status_code == 200
        assert (await async_client.get(f"/tickets/{t_emp2}", headers=emp1_headers)).status_code == 403
        assert (
            await async_client.post(
                f"/tickets/{t_emp1}/decision",
                headers=emp1_headers,
                json={"decision": "approve", "notes": "self-approve"},
            )
        ).status_code == 403
        assert (
            await async_client.post(f"/tickets/{t_emp1}/resolve", headers=emp1_headers, json={})
        ).status_code == 403
        assert (await async_client.get("/analytics/summary", headers=emp1_headers)).status_code == 403

        # Evidence upload endpoint works with real file bytes
        up_res = await async_client.post(
            "/chat/upload-evidence",
            headers=emp1_headers,
            files={"file": ("evidence_note.txt", b"Slack transcript screenshot note", "text/plain")},
        )
        assert up_res.status_code == 200, up_res.text
        assert up_res.json()["original_name"] == "evidence_note.txt"
        assert up_res.json()["size_bytes"] > 0

        # HR Leadership rules: aggregate analytics ONLY
        lead_analytics = await async_client.get("/analytics/summary", headers=lead_headers)
        assert lead_analytics.status_code == 200
        body = lead_analytics.json()
        assert "total_tickets" in body
        assert "by_department" in body
        assert "tickets" not in body

        assert (await async_client.get("/tickets", headers=lead_headers)).status_code == 403
        assert (await async_client.get(f"/tickets/{t_emp1}", headers=lead_headers)).status_code == 403
        assert (
            await async_client.post(
                f"/tickets/{t_emp1}/decision",
                headers=lead_headers,
                json={"decision": "approve"},
            )
        ).status_code == 403

        # HR Reviewer rules
        hr_list = await async_client.get("/tickets?queue=pending", headers=hr_headers)
        assert hr_list.status_code == 200
        returned_ids = [t["id"] for t in hr_list.json()["tickets"]]
        assert t_emp1 in returned_ids and t_emp2 in returned_ids
        assert returned_ids.index(t_emp1) < returned_ids.index(t_emp2)

        hr_detail = await async_client.get(f"/tickets/{t_emp1}", headers=hr_headers)
        assert hr_detail.status_code == 200
        d = hr_detail.json()
        assert d["employee_words"]["statements"]
        assert d["extracted_facts"]["what"]
        assert len(d["cited_clauses"]) == 1
        assert len(d["cited_clauses"][0]["content"]) > 50
        assert d["severity_assessment"]["rationale"]
        assert d["evidence"]
        assert "linked_prior_cases" in d
        assert d["recommendation"]["path_label"] == "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL"
    finally:
        await _cleanup_test_ticket(t_emp1)
        await _cleanup_test_ticket(t_emp2)
