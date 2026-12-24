"""
Pytest verification for the 20-case Prompt & Eligibility Regression Suite.
"""

import pytest
from api.scripts.run_prompt_regression import evaluate_prompt_regression


@pytest.mark.asyncio
async def test_20_case_eligibility_prompt_regression():
    """
    Re-run the 20-case handbook retrieval & eligibility regression suite and assert
    high grounding, Top-3 retrieval (>= 90%), and eligibility verdict accuracy (>= 85%).
    """
    metrics = await evaluate_prompt_regression()
    assert metrics["total_cases"] == 20
    assert metrics["top3_accuracy_pct"] >= 90.0, f"Top-3 accuracy dropped: {metrics}"
    assert metrics["grounded_accuracy_pct"] == 100.0, f"Ungrounded citations detected: {metrics}"
    assert metrics["eligible_accuracy_pct"] >= 85.0, f"Eligibility accuracy dropped: {metrics}"
    assert metrics["ineligible_control_hits"] >= 4, f"Ineligible control regression: {metrics}"
