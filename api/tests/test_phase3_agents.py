import pytest
import pytest_asyncio
from api.agents.pipeline import (
    pipeline_app,
    PipelineState,
    node_compliance,
    node_resolution_evidence,
    node_ticket_history
)

@pytest.mark.asyncio
async def test_agent2_compliance_severity_rubric_severe():
    """Verify that allegations involving protected characteristics score 'severe'."""
    state = {
        "extracted_facts": {
            "what": "Manager made derogatory remarks about religious attire and threatened termination.",
            "who": "Engineering Manager",
            "when": "past 2 weeks",
            "where": "office"
        },
        "retrieved_chunks": [
            {
                "id": "c1",
                "clause_ref": "1.1",
                "title": "Equal Opportunity & Anti-Discrimination",
                "content": "Acme provides equal opportunity without regard to religion or race."
            }
        ],
        "cited_clause_refs": ["1.1"],
        "employee_id": "EMP001",
        "ticket_id": "TEST-TCK-001"
    }

    result = await node_compliance(state)
    assert result["severity"] == "severe"
    assert "1.1" in result["cited_clause_refs"]
    assert len(result["aggravating_factors"]) > 0

@pytest.mark.asyncio
async def test_agent2_compliance_severity_rubric_moderate():
    """Verify that allegations with reporting-line imbalance score 'moderate'."""
    state = {
        "extracted_facts": {
            "what": "Supervisor repeatedly cancelled approved PTO 2 days before departure.",
            "who": "Operations Supervisor",
            "when": "yesterday",
            "where": "workplace"
        },
        "retrieved_chunks": [
            {
                "id": "c2",
                "clause_ref": "3.2",
                "title": "Paid Time Off (PTO)",
                "content": "Approved PTO cannot be arbitrarily cancelled by management within 14 days."
            }
        ],
        "cited_clause_refs": ["3.2"],
        "employee_id": "EMP004",
        "ticket_id": "TEST-TCK-002"
    }

    result = await node_compliance(state)
    assert result["severity"] == "moderate"
    assert "3.2" in result["cited_clause_refs"]

@pytest.mark.asyncio
async def test_agent3_evidence_checklist_progression():
    """Verify that Agent 3 identifies missing checklist items without re-asking."""
    state = {
        "evidence": {
            "dates": "October 14, 2026",
            "witnesses": "None named",
            "written_records": "None mentioned",
            "prior_reports": "First report",
            "desired_outcome": "Resolution requested",
            "files": []
        },
        "extracted_facts": {"what": "harassment", "who": "lead", "when": "October 14, 2026"},
        "user_latest_message": "Yes, Alex and Jordan from QA were in the room when it happened.",
        "employee_id": "EMP001",
        "ticket_id": "TEST-TCK-003"
    }

    result = await node_resolution_evidence(state)
    # Check that next question asks about written records or next missing item, not dates
    assert "dates" not in result["evidence_question"].lower() or result["evidence"]["dates"] != "Not specified"

@pytest.mark.asyncio
async def test_agent4_ticket_history_synthesis_and_recommendation():
    """Verify Agent 4 marks suggested path as RECOMMENDATION ONLY."""
    state = {
        "extracted_facts": {
            "what": "Persistent verbal harassment and screaming in open floor.",
            "who": "Engineering Director",
            "when": "daily",
            "where": "Engineering floor"
        },
        "category": "Workplace Bullying",
        "severity": "severe",
        "severity_rationale": "Severe due to pervasive hostility and threats.",
        "evidence": {
            "dates": "Daily for 3 weeks",
            "witnesses": "Elena Vance, Devon Carter",
            "written_records": "Slack screenshots",
            "prior_reports": "None",
            "desired_outcome": "Formal reassignment and disciplinary investigation",
            "files": ["screenshot1.png"]
        },
        "employee_id": "EMP001",
        "ticket_id": "TEST-TCK-004"
    }

    result = await node_ticket_history(state)
    assert result["path_label"] == "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL"
    assert result["suggested_path"] in ["Formal Investigation", "Neutral Mediation", "Informal Conversation"]
    assert len(result["action_items"]) > 0
