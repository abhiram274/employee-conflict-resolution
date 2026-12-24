"""
Clean Demo Reset Script for ResolvAI.

Safely clears all demo tables (temporarily disabling the append-only
ticket_events trigger only inside the reset transaction, then immediately
re-enabling it) so the system can be restored to a fresh-install state or
re-seeded cleanly before a live demo.

Usage:
    python -m api.scripts.reset_demo
    python -m api.scripts.reset_demo --reseed
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import text
from api.database import engine, AsyncSessionLocal


async def reset_demo_database(reseed: bool = False) -> None:
    """Truncate all application tables and re-enable append-only protection."""
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(
                text(
                    "DO $$ BEGIN "
                    "IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_ticket_events_append_only') THEN "
                    "ALTER TABLE ticket_events DISABLE TRIGGER trg_ticket_events_append_only; "
                    "END IF; "
                    "END $$;"
                )
            )
            await session.execute(
                text(
                    "TRUNCATE TABLE hr_decisions, ticket_events, conversations, "
                    "tickets, policy_chunks, policy_versions, employees "
                    "RESTART IDENTITY CASCADE;"
                )
            )
            await session.execute(
                text(
                    "DO $$ BEGIN "
                    "IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_ticket_events_append_only') THEN "
                    "ALTER TABLE ticket_events ENABLE TRIGGER trg_ticket_events_append_only; "
                    "END IF; "
                    "END $$;"
                )
            )
    print("Demo database reset complete (all tables truncated, triggers active).")

    if reseed:
        from api.scripts.seed_demo import seed_demo_dataset
        await seed_demo_dataset()


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Reset ResolvAI demo database.")
    parser.add_argument(
        "--reseed",
        action="store_true",
        help="Immediately run seed_demo after resetting tables.",
    )
    args = parser.parse_args()
    try:
        await reset_demo_database(reseed=args.reseed)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
