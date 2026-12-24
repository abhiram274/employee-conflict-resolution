"""
Synthetic Data Generator for Phase 3:
Seeds 30 employees across 4 departments (Engineering, Product, Marketing, Operations)
and 15 historical tickets with 384-dimensional vector embeddings of their summaries
to power similar-case linking in PostgreSQL with pgvector.
"""
import sys
import uuid
import asyncio
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import List, Dict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import select, func
from api.config import settings
from api.database import AsyncSessionLocal
from api.models import Employee, Ticket, PolicyVersion
from api.services.auth import hash_password
from api.services.embedding import embed_text
from api.services.ticket_gate import compute_sla_deadline

SAMPLE_EMPLOYEES = [
    # Engineering (8)
    {"id": "EMP001", "name": "Elena Vance", "email": "elena.vance@company.org", "department": "Engineering", "role": "Senior Software Engineer"},
    {"id": "EMP007", "name": "Devon Carter", "email": "devon.c@company.org", "department": "Engineering", "role": "Frontend Architect"},
    {"id": "EMP008", "name": "Priya Sharma", "email": "priya.s@company.org", "department": "Engineering", "role": "DevOps Engineer"},
    {"id": "EMP009", "name": "Lucas Meyer", "email": "lucas.m@company.org", "department": "Engineering", "role": "Backend Engineer"},
    {"id": "EMP010", "name": "Tariq Mansour", "email": "tariq.m@company.org", "department": "Engineering", "role": "Security Engineer"},
    {"id": "EMP011", "name": "Sophia Rossi", "email": "sophia.r@company.org", "department": "Engineering", "role": "QA Engineer"},
    {"id": "EMP012", "name": "Nathan Drake", "email": "nathan.d@company.org", "department": "Engineering", "role": "Engineering Lead"},
    {"id": "EMP013", "name": "Clara Oswald", "email": "clara.o@company.org", "department": "Engineering", "role": "Staff Engineer"},

    # Product (7)
    {"id": "EMP002", "name": "Marcus Chen", "email": "marcus.chen@company.org", "department": "Product", "role": "Product Manager"},
    {"id": "EMP014", "name": "Hannah Abbott", "email": "hannah.a@company.org", "department": "Product", "role": "UI/UX Designer"},
    {"id": "EMP015", "name": "Julian Vega", "email": "julian.v@company.org", "department": "Product", "role": "Product Analyst"},
    {"id": "EMP016", "name": "Fatima Zahra", "email": "fatima.z@company.org", "department": "Product", "role": "Group Product Manager"},
    {"id": "EMP017", "name": "Sean O'Connor", "email": "sean.o@company.org", "department": "Product", "role": "Technical Writer"},
    {"id": "EMP018", "name": "Chloe Bennett", "email": "chloe.b@company.org", "department": "Product", "role": "Design Systems Lead"},
    {"id": "EMP019", "name": "Zane Malik", "email": "zane.m@company.org", "department": "Product", "role": "Associate PM"},

    # Marketing (7)
    {"id": "EMP003", "name": "Amina Diallo", "email": "amina.diallo@company.org", "department": "Marketing", "role": "Growth Lead"},
    {"id": "EMP020", "name": "Rachel Green", "email": "rachel.g@company.org", "department": "Marketing", "role": "Content Strategist"},
    {"id": "EMP021", "name": "Leo Martinez", "email": "leo.m@company.org", "department": "Marketing", "role": "SEO Specialist"},
    {"id": "EMP022", "name": "Maya Patel", "email": "maya.p@company.org", "department": "Marketing", "role": "Brand Marketing Director"},
    {"id": "EMP023", "name": "Evan Wright", "email": "evan.w@company.org", "department": "Marketing", "role": "Social Media Manager"},
    {"id": "EMP024", "name": "Grace Kim", "email": "grace.k@company.org", "department": "Marketing", "role": "Events Coordinator"},
    {"id": "EMP025", "name": "Samir Kassam", "email": "samir.k@company.org", "department": "Marketing", "role": "Digital Ads Specialist"},

    # Operations (8)
    {"id": "EMP004", "name": "Liam Gallagher", "email": "liam.g@company.org", "department": "Operations", "role": "Support Specialist"},
    {"id": "EMP026", "name": "Olivia Smith", "email": "olivia.s@company.org", "department": "Operations", "role": "Customer Success Manager"},
    {"id": "EMP027", "name": "Carlos Gomez", "email": "carlos.g@company.org", "department": "Operations", "role": "IT Support Lead"},
    {"id": "EMP028", "name": "Aisha Bello", "email": "aisha.b@company.org", "department": "Operations", "role": "Workplace Facilities Specialist"},
    {"id": "EMP029", "name": "Benjamin Taylor", "email": "ben.t@company.org", "department": "Operations", "role": "Finance Analyst"},
    {"id": "EMP030", "name": "Zoe Kravitz", "email": "zoe.k@company.org", "department": "Operations", "role": "HR Generalist", "auth_role": "hr_reviewer"},
    {"id": "EMP005", "name": "Sarah Connor", "email": "sarah.c@company.org", "department": "Engineering", "role": "VP of Technology", "auth_role": "hr_leadership"},
    {"id": "EMP006", "name": "David Miller", "email": "david.m@company.org", "department": "Operations", "role": "Chief Operating Officer", "auth_role": "hr_leadership"}
]

HISTORICAL_TICKETS = [
    {
        "id": "TICK-HIST-001",
        "employee_id": "EMP001",
        "category": "Wage & Working Hours",
        "severity": "moderate",
        "status": "resolved",
        "summary": "Mandatory off-the-clock overtime demands during sprint finish without 1.5x overtime compensation.",
        "dept": "Engineering",
        "days_ago": 60
    },
    {
        "id": "TICK-HIST-002",
        "employee_id": "EMP009",
        "category": "Wage & Working Hours",
        "severity": "moderate",
        "status": "closed",
        "summary": "Engineering team supervisor requiring unrecorded late night deployments on weekends violating 40 hour week standards.",
        "dept": "Engineering",
        "days_ago": 45
    },
    {
        "id": "TICK-HIST-003",
        "employee_id": "EMP002",
        "category": "Workplace Bullying",
        "severity": "moderate",
        "status": "resolved",
        "summary": "Persistent public ridicule and humiliation during product sprint reviews by group product lead.",
        "dept": "Product",
        "days_ago": 90
    },
    {
        "id": "TICK-HIST-004",
        "employee_id": "EMP015",
        "category": "Workplace Bullying",
        "severity": "moderate",
        "status": "resolved",
        "summary": "Supervisor assigning impossible deadlines solely to manufacture performance failure and socially isolating employee.",
        "dept": "Product",
        "days_ago": 30
    },
    {
        "id": "TICK-HIST-005",
        "employee_id": "EMP003",
        "category": "Retaliation & Whistleblower",
        "severity": "severe",
        "status": "resolved",
        "summary": "Employee demoted and removed from key marketing project after reporting vendor billing irregularities.",
        "dept": "Marketing",
        "days_ago": 120
    },
    {
        "id": "TICK-HIST-006",
        "employee_id": "EMP020",
        "category": "Harassment & Protected Safety",
        "severity": "severe",
        "status": "resolved",
        "summary": "Unwelcome sexual advances, explicit comments, and inappropriate touching at offsite marketing conference.",
        "dept": "Marketing",
        "days_ago": 80
    },
    {
        "id": "TICK-HIST-007",
        "employee_id": "EMP004",
        "category": "Paid Time Off & Leave",
        "severity": "minor",
        "status": "resolved",
        "summary": "Manager arbitrarily cancelled approved annual leave 3 days before scheduled departure without business justification.",
        "dept": "Operations",
        "days_ago": 15
    },
    {
        "id": "TICK-HIST-008",
        "employee_id": "EMP026",
        "category": "Paid Time Off & Leave",
        "severity": "minor",
        "status": "closed",
        "summary": "Team lead delaying PTO approval past the mandated 3-day window causing flight ticket price surge.",
        "dept": "Operations",
        "days_ago": 25
    },
    {
        "id": "TICK-HIST-009",
        "employee_id": "EMP008",
        "category": "Equal Opportunity & Anti-Discrimination",
        "severity": "severe",
        "status": "resolved",
        "summary": "Repeated derogatory remarks regarding religious attire during standup meetings and exclusion from tech promotion rounds.",
        "dept": "Engineering",
        "days_ago": 110
    },
    {
        "id": "TICK-HIST-010",
        "employee_id": "EMP014",
        "category": "Performance Improvement Plan (PIP)",
        "severity": "moderate",
        "status": "in_review",
        "summary": "Sudden termination threat without adhering to the required 30-day documented weekly review PIP process.",
        "dept": "Product",
        "days_ago": 10,
        "clause_refs": ["6.1", "6.2"],
        "severity_rationale": "Moderate severity: involves reporting-line power imbalance and procedural failure on mandatory 30-day PIP.",
        "aggravating_factors": ["Reporting-line power imbalance", "Bypassed mandatory 30-day PIP timeline"]
    },
    {
        "id": "TICK-HIST-011",
        "employee_id": "EMP027",
        "category": "Physical Safety & Threats",
        "severity": "severe",
        "status": "resolved",
        "summary": "Coworker made verbal threats of physical violence and aggressive posturing following an equipment dispute.",
        "dept": "Operations",
        "days_ago": 40
    },
    {
        "id": "TICK-HIST-012",
        "employee_id": "EMP021",
        "category": "Remote & Hybrid Work",
        "severity": "minor",
        "status": "resolved",
        "summary": "Manager arbitrarily revoked remote work privileges as punishment following disagreement in planning meeting.",
        "dept": "Marketing",
        "days_ago": 50
    },
    {
        "id": "TICK-HIST-013",
        "employee_id": "EMP011",
        "category": "Expense Reimbursement",
        "severity": "minor",
        "status": "resolved",
        "summary": "Legitimate hardware development testing expense reimbursement denied and unpaid for past 45 days.",
        "dept": "Engineering",
        "days_ago": 35
    },
    {
        "id": "TICK-HIST-014",
        "employee_id": "EMP010",
        "category": "Retaliation & Whistleblower",
        "severity": "severe",
        "status": "in_review",
        "summary": "Security analyst reassigned to low-level clerical duties after flagging unpatched security vulnerability to compliance.",
        "dept": "Engineering",
        "days_ago": 5,
        "clause_refs": ["1.4"],
        "severity_rationale": "Severe severity: clear allegation of whistleblower retaliation following good-faith compliance report.",
        "aggravating_factors": ["Whistleblower retaliation risk", "Adverse role reassignment"]
    },
    {
        "id": "TICK-HIST-015",
        "employee_id": "EMP029",
        "category": "Workplace Bullying",
        "severity": "moderate",
        "status": "in_review",
        "summary": "Operations manager continuously shouting in shared open office space and disparaging team member competence.",
        "dept": "Operations",
        "days_ago": 8,
        "clause_refs": ["2.1"],
        "severity_rationale": "Moderate severity: repeated public hostility by a direct reporting-line manager.",
        "aggravating_factors": ["Repeated conduct", "Reporting-line power imbalance"]
    }
]


async def seed_synthetic_phase3_data():
    """Seeds 30 employees (with RBAC roles & passwords) and 15 embedded historical tickets into PostgreSQL."""
    default_pw_hash = hash_password(settings.DEMO_DEFAULT_PASSWORD)
    async with AsyncSessionLocal() as session:
        # 1. Seed / Upsert Employees
        for emp_data in SAMPLE_EMPLOYEES:
            stmt = select(Employee).where(Employee.id == emp_data["id"])
            res = await session.execute(stmt)
            existing = res.scalar_one_or_none()
            target_role = emp_data.get("auth_role", "employee")
            if not existing:
                emp = Employee(
                    id=emp_data["id"],
                    name=emp_data["name"],
                    email=emp_data["email"],
                    department=emp_data["department"],
                    role=emp_data["role"],
                    auth_role=target_role,
                    password_hash=default_pw_hash,
                    joined_at=datetime.now(timezone.utc) - timedelta(days=365)
                )
                session.add(emp)
            else:
                if existing.auth_role != target_role:
                    existing.auth_role = target_role
                if not existing.password_hash:
                    existing.password_hash = default_pw_hash
        await session.commit()

        # 2. Get active policy version id
        p_stmt = select(PolicyVersion.id).where(PolicyVersion.is_active == True).limit(1)
        p_res = await session.execute(p_stmt)
        policy_ver_id = p_res.scalar()
        if not policy_ver_id:
            policy_ver_id = str(uuid.uuid4())
            new_p = PolicyVersion(
                id=policy_ver_id,
                label="ACME-Handbook-v1.0",
                source_filename="sample_hr_policy.txt",
                is_active=True
            )
            session.add(new_p)
            await session.commit()

        # 3. Seed 15 Historical Tickets
        for t in HISTORICAL_TICKETS:
            t_stmt = select(Ticket).where(Ticket.id == t["id"])
            t_res = await session.execute(t_stmt)
            existing_t = t_res.scalar_one_or_none()
            suggested_path = (
                "Neutral Mediation"
                if t["severity"] == "moderate"
                else ("Formal Investigation" if t["severity"] == "severe" else "Informal Conversation")
            )
            meta = {
                "historical": True,
                "department": t["dept"],
                "extracted_facts": {
                    "what": t["summary"],
                    "who": f"Supervisor / Peer in {t['dept']}",
                    "when": f"Approximately {t['days_ago']} days ago",
                    "where": f"{t['dept']} department"
                },
                "cited_clause_refs": t.get("clause_refs", ["7.1"]),
                "severity_rationale": t.get(
                    "severity_rationale",
                    f"Scored as {t['severity']} based on company conduct rubric."
                ),
                "aggravating_factors": t.get("aggravating_factors", []),
                "evidence": {
                    "dates": f"{t['days_ago']} days prior to intake",
                    "witnesses": "Department colleagues noted in statement",
                    "written_records": "Internal messages & workflow logs",
                    "prior_reports": "First formal escalation",
                    "desired_outcome": f"Policy compliance review via {suggested_path}",
                    "files": []
                },
                "suggested_path": suggested_path,
                "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
                "path_rationale": f"Aligned with {t['severity']} severity threshold under company grievance policy.",
                "action_items": [
                    "Verify cited policy clause alignment and witness statements",
                    "Conduct separate confidential interviews with involved parties",
                    "Record final HR reviewer decision before executing resolution"
                ],
                "resolution_path": suggested_path,
            }
            if not existing_t:
                emb = embed_text(t["summary"])
                created_dt = datetime.now(timezone.utc) - timedelta(days=t["days_ago"])
                # Give pending seeded tickets active/upcoming SLA deadlines relative to now for queue demo
                sla_base = datetime.now(timezone.utc) - timedelta(hours=1) if t["status"] == "in_review" else created_dt
                sla_dl = compute_sla_deadline(t["severity"], sla_base)
                new_t = Ticket(
                    id=t["id"],
                    employee_id=t["employee_id"],
                    status=t["status"],
                    severity=t["severity"],
                    category=t["category"],
                    summary=t["summary"],
                    policy_version_id=policy_ver_id,
                    created_at=created_dt,
                    sla_deadline=sla_dl,
                    resolved_at=(created_dt + timedelta(days=2)) if t["status"] in ("resolved", "closed") else None,
                    embedding=emb,
                    metadata_payload=meta,
                )
                session.add(new_t)
            elif existing_t.status == "in_review" and not (existing_t.metadata_payload or {}).get("cited_clause_refs"):
                existing_t.metadata_payload = meta
                if not existing_t.sla_deadline:
                    existing_t.sla_deadline = compute_sla_deadline(
                        existing_t.severity, datetime.now(timezone.utc) - timedelta(hours=1)
                    )
        await session.commit()
        print(f"Phase 3 synthetic seed complete: 30 employees, 15 historical tickets embedded.")


if __name__ == "__main__":
    asyncio.run(seed_synthetic_phase3_data())
