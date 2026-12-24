from typing import Any, Dict, Optional
from api.config import settings


def classify_similarity_score(score: Optional[float]) -> str:
    """
    Classify a cosine similarity score (0.0-1.0) into High, Medium, or Low
    using configurable score ranges from settings.
    """
    val = float(score or 0.0)
    if val >= settings.SIMILARITY_HIGH_MIN:
        return "High"
    if val >= settings.SIMILARITY_MEDIUM_MIN:
        return "Medium"
    return "Low"


def meets_problem_solver_threshold(
    score: Optional[float], threshold: Optional[float] = None
) -> bool:
    """
    Determine whether the similarity score meets the configured threshold
    required to trigger the downstream Problem Solver workflow.
    """
    effective = (
        float(threshold)
        if threshold is not None
        else float(settings.PROBLEM_SOLVER_SIMILARITY_THRESHOLD)
    )
    return float(score or 0.0) >= effective


def get_scoring_config() -> Dict[str, Any]:
    """Return active configurable similarity thresholds and classification ranges."""
    return {
        "problem_solver_threshold": float(settings.PROBLEM_SOLVER_SIMILARITY_THRESHOLD),
        "policy_min_threshold": float(settings.POLICY_MIN_SIMILARITY_THRESHOLD),
        "similar_case_threshold": float(settings.SIMILAR_CASE_THRESHOLD),
        "classification_ranges": {
            "high_min": float(settings.SIMILARITY_HIGH_MIN),
            "medium_min": float(settings.SIMILARITY_MEDIUM_MIN),
        },
    }
