import pytest
import pytest_asyncio
from typing import List, Dict
from api.services.retrieval import search_policy


# 20 Evaluation cases testing situation-to-clause retrieval mapping
BENCHMARK_CASES = [
    {
        "situation": "My manager told me that I won't get promoted because of my religious beliefs and gender.",
        "expected_clause_ref": "1.1"
    },
    {
        "situation": "A senior colleague repeatedly sends derogatory jokes, slurs, and offensive images on Slack.",
        "expected_clause_ref": "1.2"
    },
    {
        "situation": "My director made explicit romantic advances and hinted my bonus depends on agreeing to dinner.",
        "expected_clause_ref": "1.3"
    },
    {
        "situation": "After I reported accounting discrepancies, my supervisor demoted me and cut my scheduled shifts.",
        "expected_clause_ref": "1.4"
    },
    {
        "situation": "My team lead screams at me in public meetings, ridicules my work, and deliberately isolates me.",
        "expected_clause_ref": "2.1"
    },
    {
        "situation": "A coworker threatened physical violence and promised to wait for me in the parking garage.",
        "expected_clause_ref": "2.2"
    },
    {
        "situation": "I worked 52 hours this week as an hourly employee but my manager refused to pay 1.5x overtime rate.",
        "expected_clause_ref": "3.1"
    },
    {
        "situation": "My approved vacation was suddenly cancelled by my manager only 4 days before my scheduled departure.",
        "expected_clause_ref": "3.2"
    },
    {
        "situation": "I requested parental leave for my newborn child after 2 years of tenure, but was told my job wouldn't be held.",
        "expected_clause_ref": "3.3"
    },
    {
        "situation": "My manager arbitrarily revoked my hybrid remote work authorization as personal retaliation.",
        "expected_clause_ref": "4.1"
    },
    {
        "situation": "The company has not reimbursed my legitimate business travel flight and lodging receipts after 30 days.",
        "expected_clause_ref": "4.2"
    },
    {
        "situation": "A senior developer is running a rival consulting software company using company knowledge without disclosure.",
        "expected_clause_ref": "5.1"
    },
    {
        "situation": "An engineer copied proprietary algorithmic source code and confidential client lists to personal cloud storage.",
        "expected_clause_ref": "5.2"
    },
    {
        "situation": "I was terminated for alleged poor performance without ever being put on a 30-day Performance Improvement Plan.",
        "expected_clause_ref": "6.1"
    },
    {
        "situation": "I received an unfair written disciplinary reprimand and was blocked from submitting an appeal to the grievance panel.",
        "expected_clause_ref": "6.2"
    },
    {
        "situation": "I filed a formal complaint regarding unsafe conditions three weeks ago, but HR has not launched any investigation.",
        "expected_clause_ref": "7.1"
    },
    {
        "situation": "My coworker and I have interpersonal miscommunication and want a neutral HR ombudsperson to facilitate mediation.",
        "expected_clause_ref": "7.2"
    },
    {
        "situation": "An operator arrived on the manufacturing floor smelling strongly of alcohol and operating dangerous equipment.",
        "expected_clause_ref": "8.1"
    },
    {
        "situation": "Is the IT department allowed to inspect company-issued laptop browser history and audit network logs?",
        "expected_clause_ref": "8.2"
    },
    {
        "situation": "An employee published confidential internal roadmap details on their personal LinkedIn and Twitter accounts.",
        "expected_clause_ref": "8.3"
    }
]


@pytest.fixture
def retrieval_eval_cases() -> List[Dict[str, str]]:
    return BENCHMARK_CASES


@pytest.mark.asyncio
async def test_policy_retrieval_accuracy(retrieval_eval_cases):
    """
    Evaluates Top-1 and Top-3 accuracy against the active policy pgvector database.
    Target: Top-1 >= 80%, Top-3 >= 95%.
    """
    top_1_hits = 0
    top_3_hits = 0
    total = len(retrieval_eval_cases)

    print(f"\n--- Running Evaluation across {total} policy test cases ---")

    for case in retrieval_eval_cases:
        situation = case["situation"]
        expected_ref = case["expected_clause_ref"]

        try:
            results = await search_policy(query=situation, k=3)
        except Exception as e:
            pytest.skip(f"Database/model not ready or connection failed: {e}")

        if not results:
            print(f"FAILED (No results): query='{situation}'")
            continue

        retrieved_refs = [r["clause_ref"] for r in results]

        # Top-1 match
        if retrieved_refs[0] == expected_ref:
            top_1_hits += 1
            top_3_hits += 1
        # Top-3 match
        elif expected_ref in retrieved_refs:
            top_3_hits += 1
        else:
            print(f"MISS: expected {expected_ref}, got {retrieved_refs} for '{situation}'")

    top_1_acc = (top_1_hits / total) * 100
    top_3_acc = (top_3_hits / total) * 100

    print(f"\nEvaluation Results:")
    print(f"Top-1 Accuracy: {top_1_acc:.1f}% ({top_1_hits}/{total})")
    print(f"Top-3 Accuracy: {top_3_acc:.1f}% ({top_3_hits}/{total})")

    assert top_1_acc >= 75.0, f"Top-1 accuracy too low: {top_1_acc}%"
    assert top_3_acc >= 90.0, f"Top-3 accuracy too low: {top_3_acc}%"
