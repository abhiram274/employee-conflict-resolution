# ResolvAI — Phase 7 Final Hardening & Verification Report

- **Date (UTC):** 2026-12-20
- **System Stack:** FastAPI + Pydantic + SQLAlchemy + LangGraph + PostgreSQL 16 (`pgvector`) + `sentence-transformers` (`all-MiniLM-L6-v2`) + APScheduler + React + Tailwind + Recharts + Docker Compose

---

## 1. End-to-End Critical Path Suite (`api/tests/test_phase7_e2e_critical_paths.py`)

Each test runs against a clean, freshly reset and seeded isolated PostgreSQL database (`hr_conflict_test`) while keeping `trg_ticket_events_append_only` and `trg_enforce_human_gate_on_resolve` active:

| Critical Path | Verification | Result |
| :--- | :--- | :---: |
| **1. Ineligible** | Out-of-policy query via `/ws/chat` receives direct reasoned reply (`ineligible`), creates **0** tickets, logs `ineligibility_logged` in `ticket_events`. | **PASSED** |
| **2. Happy Path** | Eligible complaint via `/ws/chat` creates full ticket -> HR Reviewer approves via `POST /tickets/{id}/decision` -> resolves via `POST /tickets/{id}/resolve` -> status becomes `resolved`, complete ordered audit trail in `GET /tickets/{id}/audit`. | **PASSED** |
| **3. Escalation** | Eligible complaint with seconds-level SLA breaches after HR takes no action -> escalation fires **once**, notifies **once** (PII-light), writes **1** `sla_breach_escalated` audit row. | **PASSED** |
| **4. Bypass** | Direct `POST /tickets/{id}/resolve` and `POST /tickets/{id}/actions` without an `hr_decisions` row fail with `409 Conflict`; raw SQL `UPDATE tickets SET status='resolved'` fails in PostgreSQL. | **PASSED** |
| **Error Handling** | `invoke_llm_with_retry` & `invoke_llm_json_with_retry` enforce timeout + exactly 1 retry; unexpected `/ws/chat` exceptions return `USER_FRIENDLY_CHAT_ERROR` with no raw stack trace. | **PASSED** |

Full `pytest -v` suite across Phases 1–7: **`27 passed, 0 failed`** (`40.93s`).

---

## 2. 20-Case Prompt & Eligibility Regression (`docs/PROMPT_REGRESSION_REPORT.md`)

Evaluated across the 20 benchmark handbook scenarios (`api/tests/test_retrieval.py`) plus 5 out-of-policy control complaints:

| Metric | Result |
| :--- | :--- |
| **Top-1 Policy Retrieval Accuracy** | **80.0%** (`16/20`) |
| **Top-3 Policy Retrieval Accuracy** | **100.0%** (`20/20`) |
| **Eligibility Verdict Accuracy (20 policy cases)** | **90.0%** (`18/20`) |
| **Server-Side Citation Grounding Rate** | **100.0%** (`20/20`) |
| **Expected Clause Cited Accuracy** | **80.0%** (`16/20`) |
| **Out-of-Policy Control Rejection** | **5/5** (`100.0%`) |

*(See [`docs/PROMPT_REGRESSION_REPORT.md`](PROMPT_REGRESSION_REPORT.md) for per-case breakdown.)*

---

## 3. Hardening, Packaging & Documentation Deliverables

- **LLM Timeout & Retry Wrapper:** [`api/services/llm_client.py`](../api/services/llm_client.py) centralizes `invoke_llm_with_retry` and `invoke_llm_json_with_retry` (`LLM_TIMEOUT_SECONDS=25.0`, `LLM_MAX_RETRIES=1`) across `pipeline.py`, `intake.py`, and `escalation.py`. Raw exceptions are caught and replaced with safe messages in `chat.py`, `policy.py`, and `main.py`.
- **Frontend Loading / Empty / Error States:** Updated `LoginView.jsx`, `ChatWindow.jsx`, `PolicySearch.jsx`, `MyTicketsView.jsx`, `HRReviewQueue.jsx`, and `LeadershipAnalyticsView.jsx` with inline error banners, retry actions, loading placeholders, and empty states (removing browser `alert()` dialogs).
- **Demo Seed & Reset Scripts:**
  - [`api/scripts/seed_demo.py`](../api/scripts/seed_demo.py): ensures schema/triggers, ingests 20-clause handbook, seeds 30 employees + 15 historical tickets + baseline audit/HR decision events.
  - [`api/scripts/reset_demo.py`](../api/scripts/reset_demo.py): cleanly resets all tables while preserving append-only triggers (`--reseed` supported).
- **Pinned Dependencies & Docker Compose:**
  - Pinned `torch==2.6.0` in [`api/requirements.txt`](../api/requirements.txt) and exact semver versions in [`web/package.json`](../web/package.json) (`npm ci` in `web/Dockerfile`).
  - Verified `docker compose build` and `docker compose up -d --wait` bringing `hr_conflict_db` (healthy), `hr_conflict_api` (healthy), and `hr_conflict_web` (port `3000`) online, and verified `reset_demo --reseed`, `/health`, `/auth/login`, `/policy/search`, `/analytics/dashboard`, and `ws://127.0.0.1:3000/ws/chat` end to end.
- **OpenAPI Reference:** Generated [`docs/API_REFERENCE.md`](API_REFERENCE.md) and [`docs/openapi.json`](openapi.json) via [`api/scripts/generate_api_docs.py`](../api/scripts/generate_api_docs.py).
