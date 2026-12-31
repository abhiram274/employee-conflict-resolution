-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Table 0: companies (SaaS multi-tenant isolation)
CREATE TABLE IF NOT EXISTS companies (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    allowed_domain VARCHAR(120),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO companies (id, name, slug, allowed_domain)
VALUES
    ('COMP-ACME', 'ACME Corp', 'acme', 'company.org'),
    ('COMP-RESOLVAI', 'ResolvAI', 'resolvai', 'resolvai.com')
ON CONFLICT (id) DO NOTHING;

-- Table 1: employees
CREATE TABLE IF NOT EXISTS employees (
    id VARCHAR(64) PRIMARY KEY,
    company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME' REFERENCES companies(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    department VARCHAR(100) NOT NULL,
    manager_id VARCHAR(64),
    role VARCHAR(100) NOT NULL,
    auth_role VARCHAR(32) NOT NULL DEFAULT 'employee',
    password_hash VARCHAR(255),
    joined_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Table 2: policy_versions
CREATE TABLE IF NOT EXISTS policy_versions (
    id VARCHAR(64) PRIMARY KEY,
    company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME' REFERENCES companies(id) ON DELETE CASCADE,
    label VARCHAR(255) NOT NULL,
    source_filename VARCHAR(255) NOT NULL,
    ingested_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);

-- Table 3: policy_chunks
CREATE TABLE IF NOT EXISTS policy_chunks (
    id VARCHAR(64) PRIMARY KEY,
    company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME' REFERENCES companies(id) ON DELETE CASCADE,
    policy_version_id VARCHAR(64) NOT NULL REFERENCES policy_versions(id) ON DELETE CASCADE,
    clause_ref VARCHAR(50) NOT NULL,
    title VARCHAR(255) NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    embedding vector(384) NOT NULL
);

-- Table 4: tickets
CREATE TABLE IF NOT EXISTS tickets (
    id VARCHAR(64) PRIMARY KEY,
    company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME' REFERENCES companies(id) ON DELETE CASCADE,
    employee_id VARCHAR(64) NOT NULL REFERENCES employees(id),
    status VARCHAR(50) NOT NULL,
    severity VARCHAR(50) NOT NULL,
    category VARCHAR(100) NOT NULL,
    summary TEXT NOT NULL,
    policy_version_id VARCHAR(64) NOT NULL REFERENCES policy_versions(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    sla_deadline TIMESTAMP WITH TIME ZONE,
    resolved_at TIMESTAMP WITH TIME ZONE,
    is_escalated BOOLEAN NOT NULL DEFAULT FALSE,
    escalated_at TIMESTAMP WITH TIME ZONE,
    embedding vector(384),
    metadata_payload JSONB DEFAULT '{}'::jsonb
);

-- Table 5: ticket_events
CREATE TABLE IF NOT EXISTS ticket_events (
    id VARCHAR(64) PRIMARY KEY,
    company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME',
    ticket_id VARCHAR(64),
    event_type VARCHAR(100) NOT NULL,
    actor_type VARCHAR(50) NOT NULL,
    actor_id VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Table 6: conversations
CREATE TABLE IF NOT EXISTS conversations (
    id VARCHAR(64) PRIMARY KEY,
    company_id VARCHAR(64) NOT NULL DEFAULT 'COMP-ACME' REFERENCES companies(id) ON DELETE CASCADE,
    employee_id VARCHAR(64) NOT NULL,
    ticket_id VARCHAR(64),
    title VARCHAR(200),
    draft_ticket JSONB,
    transcript JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Table 7: hr_decisions (Phase 4 Human Gate)
CREATE TABLE IF NOT EXISTS hr_decisions (
    id VARCHAR(64) PRIMARY KEY,
    ticket_id VARCHAR(64) NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    reviewer_id VARCHAR(64) NOT NULL REFERENCES employees(id),
    decision VARCHAR(32) NOT NULL CHECK (decision IN ('approve', 'modify', 'reject')),
    notes TEXT NOT NULL DEFAULT '',
    modified_recommendation JSONB,
    decided_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- DB-level Human Gate trigger: prevent updating ticket status to 'resolved' without a matching hr_decisions row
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

DROP TRIGGER IF EXISTS trg_enforce_human_gate_on_resolve ON tickets;
CREATE TRIGGER trg_enforce_human_gate_on_resolve
BEFORE UPDATE ON tickets
FOR EACH ROW
EXECUTE FUNCTION enforce_human_gate_on_resolve();

-- Phase 6: Enforce append-only immutability on ticket_events (raise on UPDATE or DELETE)
CREATE OR REPLACE FUNCTION prevent_ticket_events_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Audit trail violation: ticket_events is append-only (% is forbidden)', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_ticket_events_append_only ON ticket_events;
CREATE TRIGGER trg_ticket_events_append_only
BEFORE UPDATE OR DELETE ON ticket_events
FOR EACH ROW
EXECUTE FUNCTION prevent_ticket_events_mutation();

-- Cosine distance IVFFlat index on policy_chunks.embedding
CREATE INDEX IF NOT EXISTS policy_chunks_embedding_ivfflat_idx
ON policy_chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 10);

-- Configure pgvector probes for optimal recall across IVFFlat clusters
ALTER DATABASE hr_conflict_db SET ivfflat.probes = 10;

-- Seed initial test employees
INSERT INTO employees (id, name, email, department, manager_id, role, auth_role, joined_at)
VALUES 
    ('EMP001', 'Elena Vance', 'elena.vance@company.org', 'Engineering', 'EMP005', 'Senior Software Engineer', 'employee', NOW() - INTERVAL '2 years'),
    ('EMP002', 'Marcus Chen', 'marcus.chen@company.org', 'Product', 'EMP005', 'Product Manager', 'employee', NOW() - INTERVAL '1 year'),
    ('EMP003', 'Amina Diallo', 'amina.diallo@company.org', 'Marketing', 'EMP006', 'Growth Lead', 'employee', NOW() - INTERVAL '3 years'),
    ('EMP004', 'Liam Gallagher', 'liam.g@company.org', 'Operations', 'EMP006', 'Support Specialist', 'employee', NOW() - INTERVAL '6 months'),
    ('EMP005', 'Sarah Connor', 'sarah.c@company.org', 'Leadership', NULL, 'VP of Product & Tech', 'hr_leadership', NOW() - INTERVAL '5 years'),
    ('EMP006', 'David Miller', 'david.m@company.org', 'Leadership', NULL, 'Chief Operating Officer', 'hr_leadership', NOW() - INTERVAL '4 years')
ON CONFLICT (id) DO NOTHING;
