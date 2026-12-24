"""
20-Case Policy Retrieval & Eligibility Prompt Regression Harness.

Runs all 20 benchmark handbook scenarios from `test_retrieval.py` through both:
1. pgvector semantic policy retrieval (Top-1 and Top-3 clause accuracy)
2. Intake & Eligibility pipeline arbitration (`extract -> retrieve -> decide -> respond`)
   verifying grounded clause citation accuracy and zero ungrounded citations, plus
   5 out-of-policy control cases.

Outputs `docs/PROMPT_REGRESSION_REPORT.md` when invoked directly.

Usage:
    python -m api.scripts.run_prompt_regression
"""

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from api.agents.pipeline import node_decide, node_extract, node_retrieve
from api.database import engine
from api.services.retrieval import search_policy
from api.tests.test_retrieval import BENCHMARK_CASES

INELIGIBLE_CONTROL_CASES = [
    "My teammate prefers tabs while I prefer spaces in our code style guide, and I want to file a formal complaint.",
    "The office coffee machine is out of oat milk again this morning.",
    "Someone parked slightly crooked in the open visitor lot outside Building B.",
    "My colleague prefers dark mode in the IDE while I prefer light mode during pair programming.",
    "The conference room thermostat feels a couple degrees warmer than yesterday.",
]


async def evaluate_prompt_regression() -> Dict[str, Any]:
    """Run 20-case retrieval + eligibility regression and return structured metrics."""
    top1_hits = 0
    top3_hits = 0
    eligible_verdict_hits = 0
    grounded_citation_hits = 0
    expected_clause_cited_hits = 0
    case_rows: List[Dict[str, Any]] = []

    for idx, case in enumerate(BENCHMARK_CASES, start=1):
        situation = case["situation"]
        expected_ref = case["expected_clause_ref"]

        retrieved = await search_policy(query=situation, k=3)
        refs = [r["clause_ref"] for r in retrieved]
        t1 = bool(refs and refs[0] == expected_ref)
        t3 = expected_ref in refs
        if t1:
            top1_hits += 1
        if t3:
            top3_hits += 1

        # Run Intake & Eligibility extract -> retrieve -> decide
        state: Dict[str, Any] = {
            "conversation_id": f"reg-{idx}",
            "employee_id": "EMP001",
            "messages": [{"role": "user", "content": situation}],
            "user_latest_message": situation,
            "extracted_facts": {},
            "missing_info": [],
            "retrieved_chunks": [],
            "verdict": "needs_info",
            "cited_clause_refs": [],
            "explanation": "",
            "turns_count": 0,
            "is_clarifying": False,
            "retry_count": 0,
            "similarity_threshold": None,
            "top_similarity_score": 0.0,
            "confidence_classification": "Low",
            "problem_solver_triggered": False,
            "node_trace": [],
            "ticket_id": None,
        }
        ext_out = await node_extract(state)
        state.update(ext_out)
        ret_out = await node_retrieve(state)
        state.update(ret_out)
        dec_out = await node_decide(state)

        verdict = dec_out.get("verdict")
        cited = dec_out.get("cited_clause_refs", [])
        retrieved_refs = {c["clause_ref"] for c in state["retrieved_chunks"]}
        all_grounded = bool(cited) and all(c in retrieved_refs for c in cited)
        verdict_ok = verdict == "eligible"
        expected_cited = expected_ref in cited

        if verdict_ok:
            eligible_verdict_hits += 1
        if all_grounded:
            grounded_citation_hits += 1
        if expected_cited:
            expected_clause_cited_hits += 1

        case_rows.append(
            {
                "index": idx,
                "expected_ref": expected_ref,
                "top3_refs": refs,
                "top1_match": t1,
                "top3_match": t3,
                "verdict": verdict,
                "cited": cited,
                "grounded": all_grounded,
            }
        )

    ineligible_hits = 0
    for idx, msg in enumerate(INELIGIBLE_CONTROL_CASES, start=1):
        state = {
            "conversation_id": f"reg-ctl-{idx}",
            "employee_id": "EMP001",
            "messages": [{"role": "user", "content": msg}],
            "user_latest_message": msg,
            "extracted_facts": {},
            "missing_info": [],
            "retrieved_chunks": [],
            "verdict": "needs_info",
            "cited_clause_refs": [],
            "explanation": "",
            "turns_count": 0,
            "is_clarifying": False,
            "retry_count": 0,
            "similarity_threshold": None,
            "top_similarity_score": 0.0,
            "confidence_classification": "Low",
            "problem_solver_triggered": False,
            "node_trace": [],
            "ticket_id": None,
        }
        state.update(await node_extract(state))
        state.update(await node_retrieve(state))
        dec_out = await node_decide(state)
        if dec_out.get("verdict") == "ineligible":
            ineligible_hits += 1

    total = len(BENCHMARK_CASES)
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "total_cases": total,
        "top1_hits": top1_hits,
        "top3_hits": top3_hits,
        "top1_accuracy_pct": round((top1_hits / total) * 100.0, 1),
        "top3_accuracy_pct": round((top3_hits / total) * 100.0, 1),
        "eligible_verdict_hits": eligible_verdict_hits,
        "eligible_accuracy_pct": round((eligible_verdict_hits / total) * 100.0, 1),
        "grounded_citation_hits": grounded_citation_hits,
        "grounded_accuracy_pct": round((grounded_citation_hits / total) * 100.0, 1),
        "expected_clause_cited_hits": expected_clause_cited_hits,
        "expected_clause_cited_pct": round((expected_clause_cited_hits / total) * 100.0, 1),
        "ineligible_control_total": len(INELIGIBLE_CONTROL_CASES),
        "ineligible_control_hits": ineligible_hits,
        "cases": case_rows,
    }


def render_regression_markdown(metrics: Dict[str, Any]) -> str:
    lines = [
        "# ResolvAI 20-Case Prompt & Eligibility Regression Report",
        "",
        f"- **Generated (UTC):** {metrics['generated_at']}",
        f"- **Benchmark Policy Cases:** {metrics['total_cases']}",
        f"- **Top-1 Retrieval Accuracy:** {metrics['top1_accuracy_pct']:.1f}% ({metrics['top1_hits']}/{metrics['total_cases']})",
        f"- **Top-3 Retrieval Accuracy:** {metrics['top3_accuracy_pct']:.1f}% ({metrics['top3_hits']}/{metrics['total_cases']})",
        f"- **Eligibility Verdict Accuracy (20 policy cases):** {metrics['eligible_accuracy_pct']:.1f}% ({metrics['eligible_verdict_hits']}/{metrics['total_cases']})",
        f"- **Server-Side Citation Grounding Rate:** {metrics['grounded_accuracy_pct']:.1f}% ({metrics['grounded_citation_hits']}/{metrics['total_cases']})",
        f"- **Expected Clause Cited Accuracy:** {metrics['expected_clause_cited_pct']:.1f}% ({metrics['expected_clause_cited_hits']}/{metrics['total_cases']})",
        f"- **Out-of-Policy Control Rejection Accuracy:** {metrics['ineligible_control_hits']}/{metrics['ineligible_control_total']}",
        "",
        "## Per-Case Results",
        "",
        "| # | Expected Clause | Top-3 Retrieved | Top-1 | Top-3 | Verdict | Cited Clauses | Grounded |",
        "| ---: | :---: | :--- | :---: | :---: | :---: | :--- | :---: |",
    ]
    for row in metrics["cases"]:
        lines.append(
            f"| {row['index']} | `{row['expected_ref']}` | `{', '.join(row['top3_refs'])}` | "
            f"{'PASS' if row['top1_match'] else 'MISS'} | {'PASS' if row['top3_match'] else 'MISS'} | "
            f"`{row['verdict']}` | `{', '.join(row['cited'])}` | {'YES' if row['grounded'] else 'NO'} |"
        )
    lines.append("")
    return "\n".join(lines)


async def _main() -> None:
    try:
        metrics = await evaluate_prompt_regression()
        md = render_regression_markdown(metrics)
        out_path = Path("docs/PROMPT_REGRESSION_REPORT.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(
            f"Prompt regression complete: Top-1={metrics['top1_accuracy_pct']}% "
            f"Top-3={metrics['top3_accuracy_pct']}% "
            f"Eligibility={metrics['eligible_accuracy_pct']}% "
            f"Grounded={metrics['grounded_accuracy_pct']}% -> {out_path}"
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
