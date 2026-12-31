"""
Bias-Monitoring Pass (Phase 6):
Samples anonymised closed tickets via the PII-redacted analytics store and
reports mean severity (minor=1, moderate=2, severe=3) grouped by department and
by tenure band into a short Markdown report.
"""
import argparse
import asyncio
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession

from api.database import AsyncSessionLocal
from api.services.analytics import CLOSED_STATUSES, load_redacted_ticket_store

REPORT_CAVEAT = (
    "> **Monitoring Caveat:** This report demonstrates automated bias-monitoring instrumentation "
    "on anonymised closed tickets; it does **not** certify fairness. Observed variations in mean "
    "severity across groups may reflect underlying case mix, reporting patterns, or small sample sizes."
)


def _group_mean_severity(records: List[Dict[str, Any]], key: str) -> List[Dict[str, Any]]:
    buckets: Dict[str, List[int]] = defaultdict(list)
    for r in records:
        group_val = str(r.get(key) or "Unknown")
        buckets[group_val].append(int(r.get("severity_numeric", 1)))

    rows = []
    for group_val in sorted(buckets.keys()):
        vals = buckets[group_val]
        rows.append(
            {
                "group": group_val,
                "count": len(vals),
                "mean_severity": round(sum(vals) / len(vals), 2),
            }
        )
    return rows


async def generate_bias_monitoring_report(
    db: Optional[AsyncSession] = None,
    sample_limit: Optional[int] = None,
    company_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Sample anonymised closed tickets through load_redacted_ticket_store() and
    render a Markdown bias-monitoring report grouped by department and tenure band.
    """
    if db is not None:
        redacted_all = await load_redacted_ticket_store(db, level="strict", company_id=company_id)
    else:
        async with AsyncSessionLocal() as session:
            redacted_all = await load_redacted_ticket_store(session, level="strict", company_id=company_id)

    closed = [r for r in redacted_all if (r.get("status") or "").lower() in CLOSED_STATUSES]
    if sample_limit is not None and sample_limit > 0:
        closed = closed[:sample_limit]

    by_department = _group_mean_severity(closed, "department")
    by_tenure = _group_mean_severity(closed, "tenure_band")
    overall_mean = (
        round(sum(int(r.get("severity_numeric", 1)) for r in closed) / len(closed), 2)
        if closed
        else 0.0
    )

    lines = [
        "# ResolvAI Bias-Monitoring Pass Report",
        "",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **Anonymised Closed Tickets Sampled:** {len(closed)}",
        f"- **Overall Mean Severity (1=minor, 2=moderate, 3=severe):** {overall_mean}",
        "",
        REPORT_CAVEAT,
        "",
        "## Mean Severity by Department",
        "",
        "| Department | Closed Tickets | Mean Severity |",
        "| :--- | ---: | ---: |",
    ]
    if by_department:
        for row in by_department:
            lines.append(f"| {row['group']} | {row['count']} | {row['mean_severity']:.2f} |")
    else:
        lines.append("| _No closed tickets available_ | 0 | 0.00 |")

    lines.extend(
        [
            "",
            "## Mean Severity by Tenure Band",
            "",
            "| Tenure Band | Closed Tickets | Mean Severity |",
            "| :--- | ---: | ---: |",
        ]
    )
    if by_tenure:
        for row in by_tenure:
            lines.append(f"| {row['group']} | {row['count']} | {row['mean_severity']:.2f} |")
    else:
        lines.append("| _No closed tickets available_ | 0 | 0.00 |")

    lines.extend(
        [
            "",
            "## Methodology & Privacy Notes",
            "- Source records were retrieved exclusively via `load_redacted_ticket_store(..., level='strict')`.",
            "- All names, emails, employee IDs, and verbatim quotes were stripped prior to aggregation.",
        ]
    )

    markdown_text = "\n".join(lines) + "\n"
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sampled_closed_tickets": len(closed),
        "overall_mean_severity": overall_mean,
        "by_department": by_department,
        "by_tenure_band": by_tenure,
        "caveat": REPORT_CAVEAT,
        "markdown": markdown_text,
    }


def main():
    parser = argparse.ArgumentParser(description="Run Phase 6 bias-monitoring pass on anonymised closed tickets.")
    parser.add_argument("--output", "-o", default="bias_monitoring_report.md", help="Output markdown path")
    parser.add_argument("--limit", "-n", type=int, default=None, help="Optional sample size cap")
    args = parser.parse_args()

    result = asyncio.run(generate_bias_monitoring_report(sample_limit=args.limit))
    out_path = Path(args.output)
    out_path.write_text(result["markdown"], encoding="utf-8")
    print(result["markdown"])
    print(f"Saved bias-monitoring report to {out_path.resolve()}")


if __name__ == "__main__":
    main()
