# ResolvAI: Agentic HR Conflict-Resolution System

An agentic HR intake, policy retrieval, human-gated arbitration, SLA escalation, and redacted leadership analytics system built on PostgreSQL + `pgvector`, FastAPI, LangGraph, and React.

---

## 🎨 Design System & Palette

| Token | Hex Code | Role |
| :--- | :--- | :--- |
| **Deep Aubergine** | `#3A0F34` | Primary / Dark Accent / Headers / Buttons / User Chat Bubbles |
| **Marigold** | `#EAAA00` | Highlight / Call-to-Action / Warning / Focus Rings / Status Accents |
| **Ice Silver** | `#DDE3E8` | Background / Light Surface / Borders / Cards |

---

## 🔒 Non-Negotiable Core Invariants

1. **Single Datastore:** PostgreSQL 16 + `pgvector` (`all-MiniLM-L6-v2`, 384-d embeddings) is the only datastore.
2. **Server-Side Citation Guardrail:** Every AI verdict must cite a `clause_ref` from retrieved policy chunks; ungrounded citations retry once then fail closed to `needs_info`.
3. **Human Gate (Service + PostgreSQL Trigger):** No ticket can transition to `resolved` or execute downstream actions without an `approve` or `modify` row in `hr_decisions` (returns `409 Conflict` on bypass attempt and raises a PostgreSQL trigger exception on raw SQL updates).
4. **Append-Only Audit Trail:** `ticket_events` enforces immutability via PostgreSQL trigger `trg_ticket_events_append_only` (`UPDATE` and `DELETE` raise exceptions).
5. **PII Redaction Path:** Analytics, leadership dashboard charts, and bias-monitoring passes read exclusively through `load_redacted_ticket_store(..., level="strict")`.
6. **LLM Hardening:** Every LLM call enforces `LLM_TIMEOUT_SECONDS` + 1 retry (`LLM_MAX_RETRIES=1`) and graceful deterministic fallback; raw stack traces are never exposed in chat or HTTP responses.

---

## 🔀 System Architecture Flowchart

Every request follows this exact runtime flow (verified end-to-end against PostgreSQL + `pgvector`, FastAPI, LangGraph, and React):

```mermaid
flowchart TD
    Q["Employee query"] --> E["Eligibility & intake agent<br/>Checks against policy DB"]
    E --> I["Ineligible<br/>Direct reply (0 tickets)"]
    E --> K["Knowledge store<br/>Policy & case data (pgvector)"]
    E -- "Eligible" --> C["Compliance<br/>Scores severity"]
    C --> R["Resolution<br/>HR mediator & evidence"]
    R --> T["Ticket mgmt<br/>Case & history"]
    K --> T
    T --> H["Human review (HR)<br/>Approves & tracks SLA"]
    H --> D["HR dashboard<br/>React + Recharts (redacted)"]
    H --> A["Audit trail<br/>Immutable log (ticket_events)"]
    H -- "SLA breach (4h / 24h / 72h)" --> S["SLA escalation<br/>Notifies team & dept"]
    S --> A
```

| Flowchart Node | Code / Endpoint / Trigger | Notes |
| :--- | :--- | :--- |
| **Employee query → Eligibility & intake agent** | `/ws/chat` ([`api/routers/chat.py`](api/routers/chat.py)) → `pipeline_app` ([`api/agents/pipeline.py`](api/agents/pipeline.py)) | `extract` → optional `clarify` (up to 3 turns) → `retrieve` → `decide` with server-side citation guardrail & threshold gate |
| **Knowledge store** | PostgreSQL 16 + `pgvector` ([`db/01_init.sql`](db/01_init.sql)), [`api/services/retrieval.py`](api/services/retrieval.py) | Hybrid dense cosine + 5-char stem lexical rerank across `policy_chunks` (384-d `all-MiniLM-L6-v2`) & historical `tickets` |
| **Ineligible (Direct reply)** | `route_after_decide` → `respond` | Logs `ineligibility_logged` in `ticket_events`; creates **0** tickets |
| **Compliance (Scores severity)** | `node_compliance` ([`api/agents/pipeline.py`](api/agents/pipeline.py)) | Scores `minor` / `moderate` / `severe` with rationale & aggravating factors |
| **Resolution (HR mediator)** | `node_resolution_evidence` ([`api/agents/pipeline.py`](api/agents/pipeline.py)) | 5-item evidence checklist (dates, witnesses, written records, prior reports, desired outcome) + file uploads |
| **Ticket mgmt (Case & history)** | `node_ticket_history` ([`api/agents/pipeline.py`](api/agents/pipeline.py)) | Pulls similar prior tickets, flags repeat/department patterns, marks suggestion `RECOMMENDATION ONLY`, saves `TCK-*` with `sla_deadline` |
| **Human review (HR)** | [`web/src/components/HRReviewQueue.jsx`](web/src/components/HRReviewQueue.jsx), [`api/services/ticket_gate.py`](api/services/ticket_gate.py) | Enforced by API (`409 Conflict`) **and** PostgreSQL trigger `trg_enforce_human_gate_on_resolve` |
| **HR dashboard (React + Recharts)** | [`web/src/components/LeadershipAnalyticsView.jsx`](web/src/components/LeadershipAnalyticsView.jsx), `/analytics/dashboard` | RBAC-restricted; reads strictly redacted cases (individual case detail blocked `403` for leadership) |
| **SLA escalation** | [`api/services/escalation.py`](api/services/escalation.py), APScheduler (`300s`) | Idempotent claim; severity SLAs (`4h` severe, `24h` moderate, `72h` minor); pins escalated tickets; PII-light alert preserving department name |
| **Audit trail (Immutable log)** | `ticket_events` + trigger `trg_ticket_events_append_only` | Blocks `UPDATE` and `DELETE` at the PostgreSQL level; records nodes, ineligibility, HR decisions, resolutions, and escalations |

> **Runtime Note:** When no live `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured, the LangGraph agents use deterministic hybrid fallback logic. When `NOTIFICATION_BACKEND=console` (default), SLA alerts log to container/terminal stdout instead of sending to Slack/SMTP.

---

## 🧩 Running Processes Overview (Frontend, Backend, Database & Docker)

| Component | Process / Image | Port | Health / Entrypoint |
| :--- | :--- | :--- | :--- |
| **Database** | `hr_conflict_db` (`pgvector/pgvector:pg16`) | `5432` | `pg_isready -U hr_admin -d hr_conflict_db` |
| **Backend API** | FastAPI + Uvicorn + APScheduler (`hr_conflict_api` / `uvicorn api.main:app`) | `8000` | `http://localhost:8000/health` & `/docs` |
| **Frontend Web** | React + Recharts (`hr_conflict_web` Nginx in Docker / Vite `npm run dev` in Local) | `3000` | `http://localhost:3000` (proxies API & `/ws/chat`) |

> **Important:** Run **either** Full Docker Mode **or** Local Mode (API/Web on host + Postgres only in Docker) — do **not** run both `hr_conflict_api`/`hr_conflict_web` and local `uvicorn`/`vite` at the same time, or ports `3000` and `8000` will collide.

---

## 🧰 Prerequisites

| Tool | Local Mode | Docker / Deployed Mode |
| :--- | :--- | :--- |
| **Python** | `3.11+` (recommended; matches Docker image) | Not required on host |
| **Node.js & npm** | `20+` (matches `web/Dockerfile`) | Not required on host |
| **PostgreSQL + `pgvector`** | PostgreSQL `16` with `pgvector` extension | Included via `pgvector/pgvector:pg16` |
| **Docker & Docker Compose** | Optional (only if running Postgres in Docker) | Required (Docker Desktop or WSL2 Docker Engine) |

### Live URLs & Seeded Credentials (Both Modes)

| Service / Role | URL / Email | Password / Notes |
| :--- | :--- | :--- |
| **Frontend Portal** | `http://localhost:3000` | React + Recharts UI (Vite in local, Nginx in Docker) |
| **Backend Health** | `http://localhost:8000/health` | Expected: `{"status":"ok","db":true}` |
| **Swagger API Docs** | `http://localhost:8000/docs` | Interactive OpenAPI UI |
| **Platform Admin** | `admin@resolvai.com` | `Admin@2026` (Separate **Admin Panel** to create companies, HRs & employees) |
| **HR (`ACME Corp`)** | `zoe.k@company.org` | `resolvai2026` (**Review Queue**, **Conflict Help Chat**, **Analytics**, **Team**, **Policy Search**) |
| **Employee (`ACME Corp`)** | `aiden.w@company.org` (`EMP001`) | `resolvai2026` (**Conflict Help Chat**, **My Tickets**, **Policy Search**) |

---

## 🔐 Multi-Tenant SaaS Login & Role Workflow

1. **Platform Admin (`admin@resolvai.com` / `Admin@2026`)**:
   - Signs in via the **Sign In** form and is routed to the separate **Admin Panel**.
   - Creates **Company Workspaces** (e.g., `TechNova Inc` with allowed email domain `technova.com`).
   - Provisions **HR** (`hr_reviewer`) and **Employee** (`employee`) accounts inside any company, and views/removes users with paginated DB user management (10 rows/page).
2. **HR (`hr_reviewer`)**:
   - Created only by the **Platform Admin** (or by an existing HR in the **Team** tab).
   - Signs in with company work email + password (domain-enforced).
   - Dashboard displays their company name in the header and provides **Review Queue** (with independent scrollable case detail + Human Gate approve/modify/reject & resolve), **Conflict Help Chat**, **Analytics** (strictly redacted), **Team**, and **Policy Search** (upload/add, activate, delete company-scoped policy documents).
3. **Employee (`employee`)**:
   - Can **self-sign up** via the **Employee Sign Up** tab using their company work email (automatically matched to their company's `allowed_domain`, e.g., `@company.org` or `@resolvai.com`).
   - Uses **Conflict Help Chat** (persisted across tab switches), **My Tickets**, and **Policy Search** (isolated strictly to their own company's active policy).
4. **Per-Tab Session Isolation**:
   - Authentication tokens are stored in `sessionStorage`, allowing Admin, HR, and Employee sessions to be tested side-by-side in separate browser tabs without overwriting each other.

---

## ⚙️ Environment Configuration (`.env`)

Copy [`.env.example`](.env.example) to `.env` in the repository root before starting either mode:

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

```bash
# Linux / macOS / WSL
cp .env.example .env
```

Key settings to adjust depending on mode:

| Variable | Local Mode | Docker / Deployed Mode |
| :--- | :--- | :--- |
| `POSTGRES_HOST` | `127.0.0.1` | `db` |
| `DATABASE_URL` | `postgresql+asyncpg://hr_admin:hr_secure_password_2026@127.0.0.1:5432/hr_conflict_db` | `postgresql+asyncpg://hr_admin:hr_secure_password_2026@db:5432/hr_conflict_db` |
| `ENVIRONMENT` | `development` | `production` (for live deployments) |
| `JWT_SECRET_KEY` | Any local dev secret | Strong random secret (32+ bytes) |
| `LLM_PROVIDER` / keys | Optional (`gemini` or `openai`; falls back to deterministic hybrid mode if unset) | Set `GEMINI_API_KEY` or `OPENAI_API_KEY` for live LLM reasoning |
| `NOTIFICATION_BACKEND` | `console` (logs alerts to stdout) | `live` + `SLACK_WEBHOOK_URL` and/or `SMTP_*` vars |
| `SLA_SECONDS_OVERRIDE` | Optional (e.g., `10` for quick escalation demos) | Leave blank (uses `4h` / `24h` / `72h`) |
| `CORS_ORIGINS` | `["http://localhost:3000","http://localhost:5173","http://127.0.0.1:3000"]` | Restrict to your deployed domain(s) |

---

## 💻 Mode 1: Run Completely in Local Mode (Without Full Docker Stack)

Use this mode when actively editing Python backend or React frontend code with hot-reload.

### 1. Start PostgreSQL 16 + `pgvector`

PostgreSQL 16 with `pgvector` must be running on port `5432`.

**Option A — Run only Postgres in Docker (simplest):**
```bash
docker run -d \
  --name hr_conflict_db \
  -e POSTGRES_USER=hr_admin \
  -e POSTGRES_PASSWORD=hr_secure_password_2026 \
  -e POSTGRES_DB=hr_conflict_db \
  -p 5432:5432 \
  -v hr_conflict_postgres_data:/var/lib/postgresql/data \
  -v "$(pwd)/db/01_init.sql:/docker-entrypoint-initdb.d/01_init.sql:ro" \
  pgvector/pgvector:pg16
```
*(In Windows PowerShell, replace `$(pwd)` with `${PWD}`.)*

**Option B — Use a locally installed PostgreSQL 16 + `pgvector`:**
1. Create the user `hr_admin` (password `hr_secure_password_2026`) and database `hr_conflict_db`.
2. Ensure the `pgvector` extension is installed for your PostgreSQL server.
3. Apply the schema, triggers, and baseline employees:
   ```bash
   psql -U hr_admin -d hr_conflict_db -h 127.0.0.1 -f db/01_init.sql
   ```

### 2. Configure `.env` for Local Mode

Ensure `.env` points to `127.0.0.1`:
```env
POSTGRES_HOST=127.0.0.1
DATABASE_URL=postgresql+asyncpg://hr_admin:hr_secure_password_2026@127.0.0.1:5432/hr_conflict_db
```

### 3. Create Python Virtual Environment & Install Backend Packages

**Windows PowerShell:**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Upgrade pip and install CPU-only PyTorch first (smaller download, pinned)
python -m pip install --upgrade pip
pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu

# Install all pinned backend dependencies
pip install -r api\requirements.txt

# Pre-download the sentence-transformers embedding model once
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
```

**Linux / macOS / WSL (Bash):**
```bash
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r api/requirements.txt
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
```

### 4. Seed the Demo Dataset

This initializes schema safety checks, triggers, the 20-clause HR policy handbook, 30 employees, and 15 embedded historical tickets:

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -m api.scripts.seed_demo
```

```bash
# Linux / macOS / WSL
python -m api.scripts.seed_demo
```

*(To wipe all data and re-seed cleanly anytime, run `python -m api.scripts.reset_demo --reseed`.)*

### 5. Start the FastAPI Backend (Terminal 1)

```powershell
# Windows PowerShell (from repo root)
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
# Linux / macOS / WSL (from repo root, with .venv activated)
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify backend startup at `http://localhost:8000/health` → `{"status":"ok","db":true}`.

### 6. Install Frontend Packages & Start React/Vite (Terminal 2)

```bash
cd web
npm install
npm run dev
```

*(For reproducible installs matching Docker, use `npm ci` instead of `npm install`.)*

- Vite starts on **`http://localhost:3000`** (configured in [`web/vite.config.js`](web/vite.config.js)) and proxies `/health`, `/auth`, `/policy`, `/chat`, `/tickets`, `/conversations`, `/analytics`, and `/ws` directly to `http://127.0.0.1:8000`.
- To test a local production build of the frontend:
  ```bash
  cd web
  npm run build
  npm run preview
  ```

---

## 🐳 Mode 2: Run in Docker / Deployed Mode (Full Stack)

Use this mode to run the entire application (`db` + `api` + `web`) in production-like containers via [`docker-compose.yml`](docker-compose.yml).

### 1. Ensure `.env` Is Configured for Docker

Make sure `.env` exists in the project root. Notice `docker-compose.yml` automatically sets `POSTGRES_HOST=db` and `DATABASE_URL=...@db:5432/...` inside the `api` container and passes through your LLM, JWT, SLA, and notification settings.

### 2. Build & Start All 3 Services

```bash
docker compose up -d --build
```

Services start in dependency healthcheck order:
1. `db` (`pgvector/pgvector:pg16`, port `5432`) — applies [`db/01_init.sql`](db/01_init.sql) on first boot and persists data in volume `hr_conflict_postgres_data`.
2. `api` (`python:3.11-slim`, port `8000`) — runs FastAPI + APScheduler with pre-cached `all-MiniLM-L6-v2` (`HF_HUB_OFFLINE=1`) and auto-seeds policy + demo users/tickets if empty.
3. `web` (`node:20-alpine` build → `nginx:alpine`, port `3000:80`) — serves the built React app and reverse-proxies API & `/ws/chat` requests.

*(Run without `-d` if you want attached foreground logs.)*

### 3. Verify & Monitor Containers

```bash
# Container status & healthchecks
docker compose ps

# Follow backend logs (API, SLA scheduler, console notifications)
docker compose logs -f api

# Health check & frontend check
curl http://localhost:8000/health
curl -I http://localhost:3000
```

### 4. Common Docker Operations

```bash
# Rebuild and restart only the backend after code changes
docker compose up -d --build api

# Rebuild and restart only the frontend after UI changes
docker compose up -d --build web

# Clean demo reset & re-seed inside the running API container
docker exec hr_conflict_api python -m api.scripts.reset_demo --reseed

# Stop all services (preserves database volume)
docker compose down

# Stop all services AND delete database volume (full wipe)
docker compose down -v
```

### 5. Switching Between Docker Mode and Local Mode (Avoiding Port Conflicts)

```powershell
# Switch from Docker Mode -> Local Mode (keep ONLY Postgres running in Docker)
wsl -d Ubuntu -- bash -c "docker stop hr_conflict_api hr_conflict_web && docker update --restart=no hr_conflict_api hr_conflict_web && docker start hr_conflict_db"

# Switch from Local Mode -> Full Docker Mode (stop local uvicorn/vite terminals first!)
wsl -d Ubuntu -- bash -c "docker update --restart=unless-stopped hr_conflict_api hr_conflict_web && cd /mnt/c/Users/anits-csm/Downloads/employee-conflict-resolution && docker compose up -d"
```

### 6. Running via WSL2 Docker Engine (Windows Without Docker Desktop)

If Docker is installed inside WSL2 (`Ubuntu`) rather than Windows Docker Desktop, run these steps inside your **WSL** terminal:

```bash
# 1. Navigate to the project directory (Windows C:\ maps to /mnt/c/)
cd /mnt/c/Users/anits-csm/Downloads/employee-conflict-resolution

# 2. Build and start all 3 services (db, api, web)
docker compose up -d --build

# 3. Verify container status and backend health
docker compose ps
curl http://localhost:8000/health
# Expected: {"status":"ok","db":true}

# 4. (Optional) Follow backend logs or stop the stack
docker compose logs -f api
docker compose down
```

Or run directly from **Windows PowerShell**:

```powershell
# Wake WSL2 and start the stack
wsl -d Ubuntu -- bash -c "cd /mnt/c/Users/anits-csm/Downloads/employee-conflict-resolution && docker compose up -d --build"

# Check status
wsl -d Ubuntu -- docker ps

# Stop the stack
wsl -d Ubuntu -- bash -c "cd /mnt/c/Users/anits-csm/Downloads/employee-conflict-resolution && docker compose down"
```

> **Note:** WSL2 may auto-pause after idle periods. If `http://localhost:3000` stops responding, run `wsl -d Ubuntu` in PowerShell to wake the containers back up.

### 7. Production Deployment Checklist

Before exposing ResolvAI on a server or cloud environment:
- [ ] Set `ENVIRONMENT=production` in `.env`.
- [ ] Generate a strong unique `JWT_SECRET_KEY` (e.g., `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
- [ ] Change `POSTGRES_PASSWORD` and `DEMO_DEFAULT_PASSWORD` (and disable/rotate seeded demo accounts).
- [ ] Set `CORS_ORIGINS` strictly to your HTTPS origin(s), e.g., `["https://resolvai.yourdomain.com"]`.
- [ ] Configure a live LLM key (`GEMINI_API_KEY` or `OPENAI_API_KEY`) so agents use LLM reasoning instead of deterministic fallback mode.
- [ ] Set `NOTIFICATION_BACKEND=live` and configure `SLACK_WEBHOOK_URL` and/or `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `HR_ESCALATION_EMAIL`.
- [ ] Put a TLS/HTTPS reverse proxy (Caddy, Nginx, Traefik, or cloud load balancer) in front of ports `3000` / `8000` and avoid exposing PostgreSQL port `5432` publicly.
- [ ] Schedule automated PostgreSQL backups for `hr_conflict_postgres_data` / your managed Postgres instance.

---

## 🛠️ Troubleshooting

| Symptom | Likely Cause & Fix |
| :--- | :--- |
| `ConnectionRefusedError` on port `5432` (Local Mode) | PostgreSQL isn't running or `.env` still has `POSTGRES_HOST=db`. Switch to `127.0.0.1` and start Postgres. |
| `http://localhost:3000` stops responding (Windows + WSL2) | WSL2 paused while idle. Run `wsl -d Ubuntu` in PowerShell to wake Docker containers. |
| Slow `pip install` for PyTorch | Install CPU-only PyTorch first: `pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu`. |
| HuggingFace / model download errors offline | Ensure `all-MiniLM-L6-v2` was downloaded once online before setting `HF_HUB_OFFLINE=1`. |
| `Port 3000`, `5432`, or `8000` already in use | Stop the conflicting local process/container (`docker ps` / `Get-NetTCPConnection -LocalPort 3000,5432,8000`). |
| `409 Conflict` when resolving a ticket | Expected Human Gate behavior — submit an `approve` or `modify` HR decision in **HR Review Queue** before resolving. |
| Alerts not appearing in Slack/Email | Check `.env` has `NOTIFICATION_BACKEND=live` plus valid `SLACK_WEBHOOK_URL` / `SMTP_HOST` (default `console` mode logs to stdout). |

---

## 📚 Documentation & Generated Reports

- **API Reference (Generated from FastAPI OpenAPI):** [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md) & [`docs/openapi.json`](docs/openapi.json)
  - Regenerate with: `.\.venv\Scripts\python.exe -m api.scripts.generate_api_docs`
- **20-Case Prompt & Eligibility Regression Report:** [`docs/PROMPT_REGRESSION_REPORT.md`](docs/PROMPT_REGRESSION_REPORT.md)
  - Re-run with: `.\.venv\Scripts\python.exe -m api.scripts.run_prompt_regression`
- **Bias-Monitoring Pass Report:** [`bias_monitoring_report.md`](bias_monitoring_report.md)
  - Re-run with: `.\.venv\Scripts\python.exe -m api.scripts.bias_monitoring --output bias_monitoring_report.md`

---

## 🧪 Running Automated Tests

All dependencies in `api/requirements.txt` and `web/package.json` are strictly pinned (`==` / exact semver).

```powershell
# Run full pytest suite (Phases 3-7, E2E critical paths with isolated clean DB per test, 20-case regression)
$env:HF_HUB_OFFLINE='1'
.\.venv\Scripts\python.exe -m pytest -v
```

Critical-path E2E tests in `api/tests/test_phase7_e2e_critical_paths.py` verify with an isolated fresh DB fixture (`hr_conflict_test`) per test:
1. **Ineligible path:** Out-of-policy complaint returns a reasoned reply, logs `ineligibility_logged`, and creates **0** tickets.
2. **Happy path:** Eligible complaint creates a full ticket -> HR approves -> resolves -> status becomes `resolved` -> complete ordered `/tickets/{id}/audit`.
3. **Escalation path:** Unreviewed eligible ticket breaches seconds-level SLA -> escalates **once**, notifies **once**, writes **1** `sla_breach_escalated` audit row.
4. **Human Gate bypass:** Direct `POST /tickets/{id}/resolve` and `/actions` without an `hr_decisions` row fail with `409 Conflict`, and raw SQL update fails in PostgreSQL.

---

## 🎬 8-Minute Demo Walkthrough (7 Steps)

1. **Policy Search:** Sign in (e.g. `EMP001`, password `resolvai2026`), open **Policy Knowledge Base**, and search a plain-language query to view ranked clauses with High/Medium/Low confidence badges.
2. **Ineligible Query:** In **Intake & Arbitration**, submit *"General Work Disagreement"* (`tabs vs spaces`). Show the grounded refusal and verify **My Submitted Tickets** gained zero new tickets while `ineligibility_logged` was audited.
3. **Eligible Complaint:** Submit a workplace retaliation or parental-leave complaint; watch clarification/severity scoring, evidence checklist summary, and ticket creation.
4. **HR Review & Human Gate:** Sign in as HR Reviewer (`zoe.k@company.org` / `EMP030`), inspect the ordered case file (employee words -> extracted facts -> full cited clause -> severity + rationale -> evidence -> linked prior cases), and **Approve** + **Resolve**.
5. **Bypass Rejection:** Attempt `POST /tickets/{id}/resolve` directly on a pending ticket with no HR decision and show the `409 Conflict` rejection.
6. **SLA Breach & Auto-Escalation:** Trigger or wait out a seconds-level SLA window (`SLA_SECONDS_OVERRIDE=10`); confirm the ticket pins to the top as **Escalated** and writes one PII-light escalation alert.
7. **Leadership Dashboard & Redacted Export:** Sign in as HR Leadership (`sarah.c@company.org` / `EMP005` — blocked from individual case detail), inspect the 4 Recharts views, export a redacted JSON audit trail, and download the Markdown bias-monitoring report.
