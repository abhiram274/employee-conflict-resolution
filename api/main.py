import os
import logging
from contextlib import asynccontextmanager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, func, text

from api.config import settings
from api.database import engine, Base, AsyncSessionLocal
from api.models import Company, DEFAULT_COMPANY_ID, Employee, PolicyVersion, PolicyChunk
from api.routers.health import router as health_router
from api.routers.policy import router as policy_router
from api.routers.chat import router as chat_router
from api.routers.auth import router as auth_router
from api.routers.tickets import router as tickets_router
from api.scripts.create_sample_policy import generate_sample_documents, SAMPLE_POLICY_TEXT
from api.scripts.ingest_policy import ingest_policy_file

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("api_main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing Agentic HR Conflict Resolution System backend...")
    
    # 1. Initialize tables and idempotent Phase 4 schema upgrades
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(text("ALTER TABLE companies ADD COLUMN IF NOT EXISTS allowed_domain VARCHAR(120);"))
            await conn.execute(text("""
                INSERT INTO companies (id, name, slug, allowed_domain)
                VALUES
                    ('COMP-ACME', 'ACME Corp', 'acme', 'company.org'),
                    ('COMP-RESOLVAI', 'ResolvAI', 'resolvai', 'resolvai.com')
                ON CONFLICT (id) DO UPDATE SET allowed_domain = COALESCE(companies.allowed_domain, EXCLUDED.allowed_domain);
            """))
            await conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME';"))
            await conn.execute(text("ALTER TABLE policy_versions ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME';"))
            await conn.execute(text("ALTER TABLE policy_chunks ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME';"))
            await conn.execute(text("ALTER TABLE tickets ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME';"))
            await conn.execute(text("ALTER TABLE ticket_events ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME';"))
            await conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME';"))
            await conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS auth_role VARCHAR(32) NOT NULL DEFAULT 'employee';"))
            await conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255);"))
            await conn.execute(text("ALTER TABLE tickets ADD COLUMN IF NOT EXISTS is_escalated BOOLEAN NOT NULL DEFAULT FALSE;"))
            await conn.execute(text("ALTER TABLE tickets ADD COLUMN IF NOT EXISTS escalated_at TIMESTAMP WITH TIME ZONE;"))
            await conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS title VARCHAR(200);"))
            await conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP;"))
            await conn.execute(text("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS draft_ticket JSONB;"))
            await conn.execute(text("""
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
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_enforce_human_gate_on_resolve ON tickets;"))
            await conn.execute(text("""
                CREATE TRIGGER trg_enforce_human_gate_on_resolve
                BEFORE UPDATE ON tickets
                FOR EACH ROW
                EXECUTE FUNCTION enforce_human_gate_on_resolve();
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION prevent_ticket_events_mutation()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'Audit trail violation: ticket_events is append-only (% is forbidden)', TG_OP;
                END;
                $$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_ticket_events_append_only ON ticket_events;"))
            await conn.execute(text("""
                CREATE TRIGGER trg_ticket_events_append_only
                BEFORE UPDATE OR DELETE ON ticket_events
                FOR EACH ROW
                EXECUTE FUNCTION prevent_ticket_events_mutation();
            """))
        logger.info("Database schemas, Human Gate, and append-only audit triggers verified.")
    except Exception as e:
        logger.warning(f"Could not initialize tables immediately: {e}")

    # 1b. Seed default Platform Admin account (idempotent upsert)
    try:
        from api.services.auth import hash_password
        async with AsyncSessionLocal() as session:
            admin_res = await session.execute(
                select(Employee).where(
                    (Employee.id == "ADMIN001") | (Employee.email == "admin@resolvai.com")
                )
            )
            existing_admin = admin_res.scalar_one_or_none()
            if not existing_admin:
                admin_password = (settings.ADMIN_DEFAULT_PASSWORD or "").strip()
                if not admin_password:
                    if settings.ENVIRONMENT.strip().lower() == "production":
                        raise RuntimeError(
                            "ADMIN_DEFAULT_PASSWORD must be configured in production to bootstrap the admin account."
                        )
                    admin_password = "Admin@2026"
                session.add(
                    Employee(
                        id="ADMIN001",
                        company_id="COMP-RESOLVAI",
                        name="Platform Admin",
                        email="admin@resolvai.com",
                        department="Administration",
                        role="Platform Administrator",
                        auth_role="admin",
                        password_hash=hash_password(admin_password),
                    )
                )
                logger.info("Bootstrapped default Platform Admin account (admin@resolvai.com).")
            else:
                logger.info("Platform Admin account already exists; preserving existing password hash.")
            await session.commit()
    except Exception as e:
        logger.warning(f"Admin account seeding skipped or deferred: {e}")

    # 2. Check if active policy versions exist for seeded companies, seed if empty
    try:
        async with AsyncSessionLocal() as session:
            sample_path = "sample_hr_policy.txt"
            for cid, label in [("COMP-ACME", "ACME-Handbook-v1.0"), ("COMP-RESOLVAI", "ResolvAI-Handbook-v1.0")]:
                stmt = select(func.count(PolicyChunk.id)).where(PolicyChunk.company_id == cid)
                res = await session.execute(stmt)
                count = res.scalar() or 0
                if count == 0:
                    logger.info(f"No policy chunks for {cid}. Seeding baseline handbook...")
                    if not os.path.exists(sample_path):
                        generate_sample_documents(".")
                    await ingest_policy_file(sample_path, label, company_id=cid)
                    logger.info(f"Baseline HR policy seeded for {cid}!")
                else:
                    logger.info(f"Active policy chunks for {cid}: {count}")
    except Exception as e:
        logger.warning(f"Policy auto-seed check skipped or deferred: {e}")

    # 3. Seed Phase 3 synthetic data (30 employees, 15 historical tickets with embeddings)
    try:
        from api.scripts.seed_synthetic_data import seed_synthetic_phase3_data
        await seed_synthetic_phase3_data()
        logger.info("Phase 3 synthetic employees and historical tickets verified.")
    except Exception as e:
        logger.warning(f"Synthetic data seeding deferred or skipped: {e}")

    # 4. Start Phase 5 APScheduler SLA escalation monitor inside FastAPI process (every 5 minutes by default)
    scheduler = AsyncIOScheduler()
    try:
        from api.services.escalation import run_sla_escalation_sweep
        scheduler.add_job(
            run_sla_escalation_sweep,
            trigger=IntervalTrigger(seconds=settings.SLA_CHECK_INTERVAL_SECONDS),
            id="sla_breach_escalation_job",
            replace_existing=True,
            max_instances=1,
        )
        scheduler.start()
        app.state.scheduler = scheduler
        logger.info(
            f"APScheduler SLA escalation job started (interval={settings.SLA_CHECK_INTERVAL_SECONDS}s)."
        )
    except Exception as e:
        logger.warning(f"Could not start APScheduler SLA job: {e}")

    yield

    logger.info("Shutting down API service...")
    try:
        if scheduler.running:
            scheduler.shutdown(wait=False)
    except Exception:
        pass
    await engine.dispose()


app = FastAPI(
    title="Agentic HR Conflict Resolution System API",
    description="Backend API powering the Agentic HR Intake, Retrieval, and Arbitration System.",
    version="1.0.0",
    lifespan=lifespan
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again later."},
    )

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS if settings.CORS_ORIGINS else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Routers
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(policy_router)
app.include_router(chat_router)
app.include_router(tickets_router)


@app.get("/")
async def root():
    return {
        "service": "Agentic HR Conflict Resolution API",
        "status": "online",
        "docs_url": "/docs"
    }
