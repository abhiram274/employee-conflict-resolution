"""
Phase 7 End-to-End Tests Covering All Four Critical Paths + Error Handling Hardening.

Uses an isolated PostgreSQL test database (`hr_conflict_test`) with a fresh reset +
demo seed fixture per test so every test starts from a clean deterministic database
while keeping the append-only `ticket_events` trigger active during test execution.
"""

import asyncio
import json
from typing import AsyncGenerator, Dict, List

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import api.agents.pipeline as pipeline_mod
import api.database as db_mod
import api.main as main_mod
import api.routers.chat as chat_mod
import api.scripts.ingest_policy as ingest_mod
import api.scripts.reset_demo as reset_mod
import api.scripts.seed_demo as seed_mod
import api.scripts.seed_synthetic_data as synth_mod
import api.services.escalation as esc_mod
import api.services.retrieval as ret_mod
from api.config import settings
from api.models import Ticket, TicketEvent
from api.services.llm_client import (
    USER_FRIENDLY_CHAT_ERROR,
    invoke_llm_json_with_retry,
    invoke_llm_with_retry,
)
from api.services.notifications import clear_console_dispatch_log, get_console_dispatch_log


def _build_test_db_urls() -> tuple[str, str, str]:
    base_url = make_url(settings.DATABASE_URL)
    test_db_name = "hr_conflict_test"
    admin_url = base_url.set(database="postgres").render_as_string(hide_password=False)
    test_url = base_url.set(database=test_db_name).render_as_string(hide_password=False)
    return admin_url, test_url, test_db_name


async def _ensure_test_database_exists(admin_url: str, test_db_name: str) -> None:
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT", echo=False)
    try:
        async with admin_engine.connect() as conn:
            exists = (
                await conn.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = :name"),
                    {"name": test_db_name},
                )
            ).scalar_one_or_none()
            if not exists:
                await conn.execute(text(f'CREATE DATABASE "{test_db_name}"'))
    finally:
        await admin_engine.dispose()


@pytest_asyncio.fixture
async def clean_e2e_db(monkeypatch):
    """
    Clean database fixture per test:
    Provisions an isolated `hr_conflict_test` database, binds all engines/sessionmakers
    and FastAPI `get_db` dependency to it, resets tables cleanly, and seeds fresh demo data.
    """
    admin_url, test_url, test_db_name = _build_test_db_urls()
    await _ensure_test_database_exists(admin_url, test_db_name)

    test_engine = create_async_engine(test_url, echo=False, pool_pre_ping=True)
    TestSessionLocal = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )

    # Point all runtime modules and scripts at the isolated test database
    for mod in (
        db_mod,
        main_mod,
        pipeline_mod,
        chat_mod,
        ingest_mod,
        reset_mod,
        seed_mod,
        synth_mod,
        esc_mod,
        ret_mod,
    ):
        if hasattr(mod, "engine"):
            monkeypatch.setattr(mod, "engine", test_engine)
        if hasattr(mod, "AsyncSessionLocal"):
            monkeypatch.setattr(mod, "AsyncSessionLocal", TestSessionLocal)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with TestSessionLocal() as session:
            yield session

    main_mod.app.dependency_overrides[db_mod.get_db] = override_get_db

    # Fresh schema, clean truncate, and demo seed for this test
    await seed_mod.ensure_schema_and_triggers()
    await reset_mod.reset_demo_database(reseed=True)

    try:
        yield TestSessionLocal, test_engine
    finally:
        main_mod.app.dependency_overrides.clear()
        await test_engine.dispose()


async def _login_async(client: AsyncClient, identifier: str) -> str:
    res = await client.post(
        "/auth/login",
        json={"identifier": identifier, "password": settings.DEMO_DEFAULT_PASSWORD},
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _ws_send_and_collect_verdict(token: str, message: str, employee_id: str = "EMP001") -> Dict:
    """Connect to /ws/chat over TestClient and return the final verdict payload."""
    with TestClient(main_mod.app) as client:
        with client.websocket_connect(f"/ws/chat?token={token}") as ws:
            ws.send_json(
                {
                    "employee_id": employee_id,
                    "message": message,
                    "new_query": True,
                }
            )
            while True:
                frame = ws.receive_json()
                assert frame["type"] != "error", f"Unexpected WebSocket error frame: {frame}"
                if frame["type"] == "verdict":
                    return frame


@pytest.mark.asyncio
async def test_e2e_1_ineligible_complaint_logged_no_ticket(clean_e2e_db):
    """
    Critical Path 1 (Ineligible):
    Complaint outside policy receives a direct reasoned reply, logs 'ineligibility_logged',
    and creates NO ticket.
    """
    TestSessionLocal, test_engine = clean_e2e_db
    async with TestSessionLocal() as s:
        before_tickets = (await s.execute(select(func.count(Ticket.id)))).scalar() or 0
        before_inelig = (
            await s.execute(
                select(func.count(TicketEvent.id)).where(
                    TicketEvent.event_type == "ineligibility_logged"
                )
            )
        ).scalar() or 0

    transport = ASGITransport(app=main_mod.app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        emp_token = await _login_async(client, "EMP001")

    # Dispose pooled async connections before TestClient runs its AnyIO portal
    await test_engine.dispose()
    verdict_payload = _ws_send_and_collect_verdict(
        emp_token,
        "My teammate prefers tabs while I prefer spaces in our code style guide, and I want to file a formal complaint.",
    )
    await test_engine.dispose()

    assert verdict_payload["verdict"] == "ineligible"
    assert verdict_payload["ticket_id"] is None
    assert len(verdict_payload.get("cited_clause_refs", [])) >= 1
    assert verdict_payload.get("full_text")

    async with TestSessionLocal() as s:
        after_tickets = (await s.execute(select(func.count(Ticket.id)))).scalar() or 0
        after_inelig = (
            await s.execute(
                select(func.count(TicketEvent.id)).where(
                    TicketEvent.event_type == "ineligibility_logged"
                )
            )
        ).scalar() or 0

    assert after_tickets == before_tickets
    assert after_inelig == before_inelig + 1


@pytest.mark.asyncio
async def test_e2e_2_happy_path_ticket_approved_resolved_full_audit(clean_e2e_db):
    """
    Critical Path 2 (Happy Path):
    Eligible complaint creates a full ticket -> HR Reviewer approves -> status becomes 'resolved'
    -> GET /tickets/{id}/audit contains complete ordered history with policy_version_id.
    """
    TestSessionLocal, test_engine = clean_e2e_db
    transport = ASGITransport(app=main_mod.app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        emp_token = await _login_async(client, "EMP001")
        hr_token = await _login_async(client, "EMP030")

    await test_engine.dispose()
    verdict_payload = _ws_send_and_collect_verdict(
        emp_token,
        "My manager retaliated against me and threatened demotion last week after I reported suspected fraud and whistleblower violations.",
    )
    await test_engine.dispose()

    assert verdict_payload["verdict"] == "eligible"
    assert verdict_payload["ticket_id"] is None
    assert verdict_payload["can_submit_ticket"] is True
    conv_id = verdict_payload["conversation_id"]
    assert verdict_payload["severity"] in ("minor", "moderate", "severe")
    assert len(verdict_payload.get("cited_clause_refs", [])) >= 1

    emp_headers = {"Authorization": f"Bearer {emp_token}"}
    hr_headers = {"Authorization": f"Bearer {hr_token}"}
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 0. Employee explicitly confirms raising the ticket to HR
        sub_res = await client.post(f"/conversations/{conv_id}/submit-ticket", headers=emp_headers)
        assert sub_res.status_code == 200, sub_res.text
        ticket_id = sub_res.json()["ticket_id"]
        assert ticket_id is not None

        # 1. Verify full detail view
        detail_res = await client.get(f"/tickets/{ticket_id}", headers=hr_headers)
        assert detail_res.status_code == 200, detail_res.text
        detail = detail_res.json()
        assert detail["status"] == "in_review"
        assert detail["policy_version_id"] is not None

        # 2. HR approves
        dec_res = await client.post(
            f"/tickets/{ticket_id}/decision",
            headers=hr_headers,
            json={"decision": "approve", "notes": "Approved for formal investigation."},
        )
        assert dec_res.status_code == 200, dec_res.text

        # 3. Resolve ticket -> status transitions to 'resolved'
        res_res = await client.post(
            f"/tickets/{ticket_id}/resolve",
            headers=hr_headers,
            json={"resolution_notes": "Case resolved after HR review and action plan."},
        )
        assert res_res.status_code == 200, res_res.text
        assert res_res.json()["status"] == "resolved"

        # 4. Complete ordered audit trail
        audit_res = await client.get(f"/tickets/{ticket_id}/audit", headers=hr_headers)
        assert audit_res.status_code == 200, audit_res.text
        audit = audit_res.json()
        assert audit["policy_version_id"] is not None
        event_types: List[str] = [e["event_type"] for e in audit["events"]]
        assert "ticket_assembled_phase3" in event_types
        assert "hr_decision_recorded" in event_types
        assert "ticket_resolved" in event_types
        assert event_types.index("hr_decision_recorded") < event_types.index("ticket_resolved")
        assert any(et.startswith("pipeline_node_") for et in event_types)


@pytest.mark.asyncio
async def test_e2e_3_escalation_sla_breach_fires_once(clean_e2e_db, monkeypatch):
    """
    Critical Path 3 (Escalation):
    Eligible complaint enters review with seconds-level SLA -> HR takes no action ->
    SLA breaches -> escalation fires exactly once, notifies once, writes one audit row.
    """
    TestSessionLocal, test_engine = clean_e2e_db
    clear_console_dispatch_log()
    monkeypatch.setattr(settings, "SLA_SECONDS_OVERRIDE", 2)

    transport = ASGITransport(app=main_mod.app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        emp_token = await _login_async(client, "EMP002")
        hr_token = await _login_async(client, "EMP030")

    await test_engine.dispose()
    verdict_payload = _ws_send_and_collect_verdict(
        emp_token,
        "As an hourly employee in Product, I was forced to work 54 hours last week with no 1.5x overtime pay.",
        employee_id="EMP002",
    )
    await test_engine.dispose()

    assert verdict_payload["verdict"] == "eligible"
    assert verdict_payload["ticket_id"] is None
    assert verdict_payload["can_submit_ticket"] is True
    conv_id = verdict_payload["conversation_id"]

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        sub_res = await client.post(
            f"/conversations/{conv_id}/submit-ticket",
            headers={"Authorization": f"Bearer {emp_token}"},
        )
        assert sub_res.status_code == 200, sub_res.text
        ticket_id = sub_res.json()["ticket_id"]
        assert ticket_id is not None

    # Wait past the 2-second SLA deadline
    await asyncio.sleep(2.5)

    # Run sweep twice -> must escalate & notify strictly once
    sweep1 = await esc_mod.run_sla_escalation_sweep(candidate_ids_override=[ticket_id])
    sweep2 = await esc_mod.run_sla_escalation_sweep(candidate_ids_override=[ticket_id])
    assert sweep1["escalated_ids"] == [ticket_id]
    assert sweep2["escalated_ids"] == []
    assert ticket_id in sweep2["skipped_ids"]

    logs = [entry for entry in get_console_dispatch_log() if ticket_id in entry["message"]]
    assert len(logs) == 1
    assert "Marcus" not in logs[0]["message"] and "Chen" not in logs[0]["message"]

    hr_headers = {"Authorization": f"Bearer {hr_token}"}
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        audit_res = await client.get(f"/tickets/{ticket_id}/audit", headers=hr_headers)
        assert audit_res.status_code == 200
        esc_events = [
            e for e in audit_res.json()["events"] if e["event_type"] == "sla_breach_escalated"
        ]
        assert len(esc_events) == 1

    clear_console_dispatch_log()


@pytest.mark.asyncio
async def test_e2e_4_bypass_direct_resolve_rejected(clean_e2e_db):
    """
    Critical Path 4 (Human Gate Bypass Attempt):
    Eligible complaint creates a ticket -> direct POST to /resolve and /actions
    with valid hr_reviewer token and NO hr_decisions row is rejected (409 Conflict),
    and raw SQL UPDATE tickets SET status='resolved' fails in PostgreSQL.
    """
    TestSessionLocal, test_engine = clean_e2e_db
    transport = ASGITransport(app=main_mod.app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        emp_token = await _login_async(client, "EMP003")
        hr_token = await _login_async(client, "EMP030")

    await test_engine.dispose()
    verdict_payload = _ws_send_and_collect_verdict(
        emp_token,
        "A senior coworker repeatedly sends offensive derogatory slurs in our marketing Slack channel.",
        employee_id="EMP003",
    )
    await test_engine.dispose()

    ticket_id = verdict_payload["ticket_id"]
    assert ticket_id is not None

    hr_headers = {"Authorization": f"Bearer {hr_token}"}
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res_bypass = await client.post(f"/tickets/{ticket_id}/resolve", headers=hr_headers, json={})
        assert res_bypass.status_code == 409, res_bypass.text
        assert "hr_decisions" in res_bypass.json()["detail"].lower()

        act_bypass = await client.post(
            f"/tickets/{ticket_id}/actions",
            headers=hr_headers,
            json={"action": "close_without_review", "details": "Bypass attempt"},
        )
        assert act_bypass.status_code == 409, act_bypass.text

        detail_res = await client.get(f"/tickets/{ticket_id}", headers=hr_headers)
        assert detail_res.status_code == 200
        assert detail_res.json()["status"] == "in_review"

    # DB-level trigger also blocks raw SQL bypass
    async with TestSessionLocal() as s:
        with pytest.raises(Exception) as db_exc:
            await s.execute(
                text("UPDATE tickets SET status = 'resolved' WHERE id = :tid"),
                {"tid": ticket_id},
            )
            await s.commit()
        assert "human gate violation" in str(db_exc.value).lower()
        await s.rollback()


@pytest.mark.asyncio
async def test_llm_timeout_single_retry_and_graceful_chat_error(clean_e2e_db, monkeypatch):
    """
    Error handling pass:
    1. LLM calls enforce timeout + exactly 1 retry (2 attempts total) and fail cleanly to None.
    2. Unexpected WebSocket pipeline error sends a graceful user-facing message (no raw stack trace).
    """
    TestSessionLocal, test_engine = clean_e2e_db

    class SlowTimeoutLLM:
        def __init__(self):
            self.calls = 0

        async def ainvoke(self, messages):
            self.calls += 1
            await asyncio.sleep(1.5)
            return type("Resp", (), {"content": "too late"})()

    slow = SlowTimeoutLLM()
    res = await invoke_llm_with_retry(
        slow, ["hello"], timeout_seconds=0.05, max_retries=1, context_label="test_timeout"
    )
    assert res is None
    assert slow.calls == 2  # initial try + exactly 1 retry

    class BadJsonThenOkLLM:
        def __init__(self):
            self.calls = 0

        async def ainvoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                return type("Resp", (), {"content": "NOT JSON"})()
            return type("Resp", (), {"content": '{"ok": true}'})()

    flaky = BadJsonThenOkLLM()
    parsed = await invoke_llm_json_with_retry(
        flaky, ["hello"], timeout_seconds=1.0, max_retries=1, context_label="test_json_retry"
    )
    assert parsed == {"ok": True}
    assert flaky.calls == 2

    # Verify /ws/chat sends graceful message without raw stack trace when pipeline raises
    transport = ASGITransport(app=main_mod.app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        emp_token = await _login_async(client, "EMP001")

    async def boom_ainvoke(*args, **kwargs):
        raise RuntimeError("Sensitive internal database pointer 0xDEADBEEF")

    monkeypatch.setattr(chat_mod.pipeline_app, "ainvoke", boom_ainvoke)
    await test_engine.dispose()

    with TestClient(main_mod.app) as client:
        with client.websocket_connect(f"/ws/chat?token={emp_token}") as ws:
            ws.send_json({"employee_id": "EMP001", "message": "Test internal failure", "new_query": True})
            frames = []
            for _ in range(5):
                f = ws.receive_json()
                frames.append(f)
                if f["type"] == "error":
                    break
            err_frames = [f for f in frames if f["type"] == "error"]
            assert len(err_frames) == 1
            msg = err_frames[0]["data"]
            assert msg == USER_FRIENDLY_CHAT_ERROR
            assert "Traceback" not in msg
            assert "0xDEADBEEF" not in msg

    await test_engine.dispose()
