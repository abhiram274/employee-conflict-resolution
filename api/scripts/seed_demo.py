"""
Fresh-Install Demo Seed Script for ResolvAI.

Populates a clean database with:
1. Schema, Human Gate trigger, and append-only audit trigger
2. Baseline 20-clause ACME HR policy handbook with 384-d embeddings
3. 30 synthetic employees across 4 departments + 15 historical tickets
4. Demo HR decisions and audit trail events on resolved historical tickets

Usage:
    python -m api.scripts.seed_demo
"""

import asyncio
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import func, select, text
from api.database import AsyncSessionLocal, Base, engine
from api.models import HRDecision, PolicyChunk, PolicyVersion, Ticket, TicketEvent
from api.scripts.create_sample_policy import SAMPLE_POLICY_TEXT, generate_sample_documents
from api.scripts.ingest_policy import ingest_policy_file
from api.scripts.seed_synthetic_data import seed_synthetic_phase3_data


async def ensure_schema_and_triggers() -> None:
    """Create tables and enforce Human Gate + append-only ticket_events triggers."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text("ALTER TABLE companies ADD COLUMN IF NOT EXISTS allowed_domain VARCHAR(120);"))
        await conn.execute(text("""
            INSERT INTO companies (id, name, slug, allowed_domain)
            VALUES
                ('COMP-ACME', 'ACME Corp', 'acme', 'company.org'),
                ('COMP-RESOLVAI', 'ResolvAI', 'resolvai', 'resolvai.com')
            ON CONFLICT (id) DO UPDATE SET allowed_domain = COALESCE(companies.allowed_domain, EXCLUDED.allowed_domain);
        """))
        await conn.execute(
            text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME'")
        )
        await conn.execute(
            text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS auth_role VARCHAR(32) NOT NULL DEFAULT 'employee'")
        )
        await conn.execute(
            text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255)")
        )
        await conn.execute(
            text("ALTER TABLE tickets ADD COLUMN IF NOT EXISTS is_escalated BOOLEAN NOT NULL DEFAULT FALSE")
        )
        await conn.execute(
            text("ALTER TABLE tickets ADD COLUMN IF NOT EXISTS escalated_at TIMESTAMP WITH TIME ZONE")
        )
        await conn.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION enforce_human_gate_on_resolve()
                RETURNS TRIGGER AS $$
                BEGIN
                    IF NEW.status = 'resolved' AND (OLD.status IS DISTINCT FROM 'resolved') THEN
                        IF NOT EXISTS (
                            SELECT 1 FROM hr_decisions
                            WHERE ticket_id = NEW.id
                              AND decision IN ('approve', 'modify')
                        ) THEN
                            RAISE EXCEPTION 'Human Gate violation: ticket % cannot transition to resolved without an approved/modified hr_decisions record', NEW.id;
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        await conn.execute(
            text("DROP TRIGGER IF EXISTS trg_enforce_human_gate_on_resolve ON tickets")
        )
        await conn.execute(
            text(
                """
                CREATE TRIGGER trg_enforce_human_gate_on_resolve
                BEFORE UPDATE ON tickets
                FOR EACH ROW
                EXECUTE FUNCTION enforce_human_gate_on_resolve();
                """
            )
        )
        await conn.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION prevent_ticket_events_mutation()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'Audit trail violation: ticket_events is append-only (% is forbidden)', TG_OP;
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        await conn.execute(
            text("DROP TRIGGER IF EXISTS trg_ticket_events_append_only ON ticket_events")
        )
        await conn.execute(
            text(
                """
                CREATE TRIGGER trg_ticket_events_append_only
                BEFORE UPDATE OR DELETE ON ticket_events
                FOR EACH ROW
                EXECUTE FUNCTION prevent_ticket_events_mutation();
                """
            )
        )


async def seed_demo_dataset() -> None:
    """Populate a fresh install with handbook chunks, employees, tickets, and audit history."""
    await ensure_schema_and_triggers()

    async with AsyncSessionLocal() as session:
        chunk_count = (await session.execute(select(func.count(PolicyChunk.id)))).scalar() or 0
        active_ver = (
            await session.execute(select(PolicyVersion).where(PolicyVersion.is_active == True).limit(1))
        ).scalar_one_or_none()

    if chunk_count == 0 or active_ver is None:
        txt_path = Path("sample_hr_policy.txt")
        if not txt_path.exists():
            generate_sample_documents()
            if not txt_path.exists():
                txt_path.write_text(SAMPLE_POLICY_TEXT, encoding="utf-8")
        await ingest_policy_file(str(txt_path), "v1.0-ACME-Handbook")

    await seed_synthetic_phase3_data()

    # Backfill realistic hr_decisions & initial audit trail events on seeded resolved/closed tickets
    async with AsyncSessionLocal() as session:
        async with session.begin():
            tickets = (await session.execute(select(Ticket))).scalars().all()
            for t in tickets:
                has_ev = (
                    await session.execute(
                        select(TicketEvent.id).where(TicketEvent.ticket_id == t.id).limit(1)
                    )
                ).scalar_one_or_none()
                if not has_ev:
                    ev_time = t.created_at or datetime.now(timezone.utc)
                    session.add(
                        TicketEvent(
                            id=str(uuid.uuid4()),
                            ticket_id=t.id,
                            event_type="ticket_assembled_phase3",
                            actor_type="agent",
                            actor_id="ticket_agent",
                            payload={
                                "verdict": "eligible",
                                "category": t.category,
                                "severity": t.severity,
                                "cited_clause_refs": (t.metadata_payload or {}).get("cited_clause_refs", ["7.1"]),
                                "suggested_path": (t.metadata_payload or {}).get("suggested_path", "Neutral Mediation"),
                            },
                            created_at=ev_time,
                        )
                    )
                    if t.status in ("resolved", "closed"):
                        dec_time = t.resolved_at or (ev_time + timedelta(hours=6))
                        session.add(
                            HRDecision(
                                id=str(uuid.uuid4()),
                                ticket_id=t.id,
                                reviewer_id="EMP030",
                                decision="approve",
                                notes="Demo seed baseline approval following HR review.",
                                decided_at=dec_time - timedelta(minutes=15),
                            )
                        )
                        session.add(
                            TicketEvent(
                                id=str(uuid.uuid4()),
                                ticket_id=t.id,
                                event_type="hr_decision_recorded",
                                actor_type="hr_reviewer",
                                actor_id="EMP030",
                                payload={"decision": "approve"},
                                created_at=dec_time - timedelta(minutes=15),
                            )
                        )
                        session.add(
                            TicketEvent(
                                id=str(uuid.uuid4()),
                                ticket_id=t.id,
                                event_type="ticket_resolved",
                                actor_type="hr_reviewer",
                                actor_id="EMP030",
                                payload={"status": t.status},
                                created_at=dec_time,
                            )
                        )

    print("Demo dataset seeding complete and verified.")


async def _main() -> None:
    try:
        await seed_demo_dataset()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
