import json
import uuid
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from api.agents.pipeline import pipeline_app, route_after_decide
from api.config import settings
from api.database import AsyncSessionLocal
from api.main import app, lifespan
from api.services.scoring import classify_similarity_score, meets_problem_solver_threshold


@pytest_asyncio.fixture
async def async_client():
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


def test_configurable_classification_ranges(monkeypatch):
    """Requirement 5: High / Medium / Low classification respects configurable ranges."""
    monkeypatch.setattr(settings, "SIMILARITY_HIGH_MIN", 0.65)
    monkeypatch.setattr(settings, "SIMILARITY_MEDIUM_MIN", 0.40)

    assert classify_similarity_score(0.70) == "High"
    assert classify_similarity_score(0.65) == "High"
    assert classify_similarity_score(0.50) == "Medium"
    assert classify_similarity_score(0.40) == "Medium"
    assert classify_similarity_score(0.39) == "Low"


def test_configurable_threshold_gating_route(monkeypatch):
    """Requirement 3: Problem Solver is gated strictly by configurable similarity threshold."""
    assert meets_problem_solver_threshold(0.65, threshold=0.65) is True
    assert meets_problem_solver_threshold(0.64, threshold=0.65) is False

    # Below 65% threshold -> route_after_decide skips Problem Solver ('compliance')
    state_below = {
        "verdict": "eligible",
        "top_similarity_score": 0.56,
        "similarity_threshold": 0.65,
    }
    assert route_after_decide(state_below) == "respond"

    # Meets 65% threshold -> route_after_decide triggers Problem Solver ('compliance')
    state_above = {
        "verdict": "eligible",
        "top_similarity_score": 0.68,
        "similarity_threshold": 0.65,
    }
    assert route_after_decide(state_above) == "compliance"


@pytest.mark.asyncio
async def test_pipeline_does_not_trigger_problem_solver_below_65_percent():
    """Requirement 3: End-to-end pipeline check with 65% threshold blocks Problem Solver when score < 65%."""
    state_input = {
        "conversation_id": str(uuid.uuid4()),
        "employee_id": "EMP001",
        "messages": [
            {
                "role": "user",
                "content": "My manager told me that I won't be considered for promotion because I am taking parental leave next month.",
            }
        ],
        "user_latest_message": "My manager told me that I won't be considered for promotion because I am taking parental leave next month.",
        "extracted_facts": {},
        "missing_info": [],
        "retrieved_chunks": [],
        "verdict": "needs_info",
        "cited_clause_refs": [],
        "explanation": "",
        "turns_count": 0,
        "is_clarifying": False,
        "retry_count": 0,
        "similarity_threshold": 0.65,
        "top_similarity_score": 0.0,
        "confidence_classification": "Low",
        "problem_solver_triggered": False,
        "category": "Formal Policy Grievance",
        "severity": "minor",
        "severity_rationale": "",
        "aggravating_factors": [],
        "evidence": {
            "dates": "Not specified",
            "witnesses": "None named",
            "written_records": "None mentioned",
            "prior_reports": "Not specified",
            "desired_outcome": "Resolution requested",
            "files": [],
        },
        "evidence_complete": False,
        "evidence_question": "",
        "similar_cases": [],
        "patterns_detected": [],
        "suggested_path": "Informal Conversation",
        "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
        "path_rationale": "",
        "action_items": [],
        "final_ticket_summary": "",
        "ticket_id": None,
    }
    res = await pipeline_app.ainvoke(state_input)
    # Parental leave match (~0.37) is below 0.65 -> Problem Solver must NOT trigger
    assert res["problem_solver_triggered"] is False
    assert res["verdict"] == "ineligible"
    assert res["final_ticket_summary"] == ""


@pytest.mark.asyncio
async def test_policy_search_threshold_and_phase4_classifications(async_client: AsyncClient):
    """Requirements 1, 5, 6: Policy search filters noise & returns High/Medium/Low; Phase 4 tickets include classifications."""
    hr_res = await async_client.post(
        "/auth/login",
        json={"identifier": "EMP030", "password": settings.DEMO_DEFAULT_PASSWORD},
    )
    assert hr_res.status_code == 200
    headers = {"Authorization": f"Bearer {hr_res.json()['access_token']}"}

    # Policy search filters below min_score and attaches classification + scoring config
    p_res = await async_client.get(
        "/policy/search?q=unpaid+overtime+beyond+40+hours&k=5&min_score=0.35",
        headers=headers,
    )
    assert p_res.status_code == 200
    p_data = p_res.json()
    assert p_data["scoring"]["classification_ranges"]["high_min"] == settings.SIMILARITY_HIGH_MIN
    assert len(p_data["results"]) >= 1
    for item in p_data["results"]:
        assert item["similarity_score"] >= 0.35
        assert item["classification"] in ("High", "Medium", "Low")

    # Phase 4 ticket detail & queue include classification fields
    q_res = await async_client.get("/tickets?queue=pending", headers=headers)
    assert q_res.status_code == 200
    tickets = q_res.json()["tickets"]
    assert len(tickets) >= 1
    d_res = await async_client.get(f"/tickets/{tickets[0]['id']}", headers=headers)
    assert d_res.status_code == 200
    detail = d_res.json()
    assert "scoring" in detail
    for sc in detail.get("linked_prior_cases", []):
        assert sc["classification"] in ("High", "Medium", "Low")


@pytest.mark.asyncio
async def test_websocket_context_continuity_prioritizes_latest_query():
    """Requirement 4: New user query in same session is NOT overridden by prior ineligible or completed queries."""
    import httpx
    import websockets

    # Note: Test against live or TestClient; use TestClient in-process for deterministic isolation
    with TestClient(app) as client:
        emp_res = client.post(
            "/auth/login",
            json={"identifier": "EMP001", "password": settings.DEMO_DEFAULT_PASSWORD},
        )
        token = emp_res.json()["access_token"]
        created_tickets = []

        try:
            with client.websocket_connect(f"/ws/chat?token={token}") as ws:
                # 1. Send an ineligible query
                ws.send_json({
                    "employee_id": "EMP001",
                    "message": "My teammate prefers tabs while I prefer spaces in our code style guide, and I want to file a formal complaint.",
                })
                while True:
                    d = ws.receive_json()
                    if d["type"] == "verdict":
                        assert d["verdict"] == "ineligible"
                        assert d["ticket_id"] is None
                        break

                # 2. Send a NEW eligible query in the SAME WebSocket session (must NOT inherit 'tabs'/'spaces'!)
                ws.send_json({
                    "employee_id": "EMP001",
                    "message": "My manager told me that I won't be considered for the tech lead promotion because I am planning to take parental leave next month.",
                })
                while True:
                    d = ws.receive_json()
                    if d["type"] == "verdict":
                        assert d["verdict"] == "eligible"
                        assert d["ticket_id"] is not None
                        assert d["confidence_classification"] in ("High", "Medium", "Low")
                        t1 = d["ticket_id"]
                        conv1 = d["conversation_id"]
                        created_tickets.append(t1)
                        break

                # 3. Continue the active ticket with witness answer
                ws.send_json({
                    "employee_id": "EMP001",
                    "conversation_id": conv1,
                    "message": "Devon Carter witnessed it in the meeting.",
                })
                while True:
                    d = ws.receive_json()
                    if d["type"] == "verdict":
                        assert d["ticket_id"] == t1
                        assert "Devon Carter" in d["evidence"]["witnesses"]
                        break

                # 4. Explicitly start a brand-new query (must create new context for overtime, not stay on parental leave)
                ws.send_json({
                    "employee_id": "EMP001",
                    "conversation_id": None,
                    "new_query": True,
                    "message": "As an hourly customer support specialist, I was forced to work 55 hours this week, but my supervisor refused to pay 1.5x overtime.",
                })
                while True:
                    d = ws.receive_json()
                    if d["type"] == "verdict":
                        assert d["verdict"] == "eligible"
                        assert d["ticket_id"] is not None
                        assert d["ticket_id"] != t1
                        assert "3.1" in d["cited_clause_refs"]
                        created_tickets.append(d["ticket_id"])
                        break
        finally:
            from api.database import engine
            await engine.dispose()
            for tid in created_tickets:
                async with AsyncSessionLocal() as s:
                    await s.execute(text("DELETE FROM hr_decisions WHERE ticket_id = :t"), {"t": tid})
                    await s.execute(text("DELETE FROM conversations WHERE ticket_id = :t"), {"t": tid})
                    await s.execute(text("DELETE FROM tickets WHERE id = :t"), {"t": tid})
                    await s.commit()
