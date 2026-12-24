# Agentic HR Conflict Resolution System API

- **Version:** `1.0.0`
- **Description:** Backend API powering the Agentic HR Intake, Retrieval, and Arbitration System.
- **Authentication:** Bearer JWT (`Authorization: Bearer <token>`) issued via `POST /auth/login`.
- **Roles:** `employee`, `hr_reviewer`, `hr_leadership` (enforced server-side via FastAPI `require_role(...)` dependencies).

## HTTP Endpoints

### `GET /`
- **Tags:** General
- **Summary:** Root
- **Responses:** `200` (Successful Response)

### `GET /analytics/bias-report`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Analytics Bias Report
- **Description:** Run the Phase 6 bias-monitoring pass on anonymised closed tickets.
- **Responses:** `200` (Successful Response)

### `GET /analytics/dashboard`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Leadership Dashboard
- **Description:** Phase 6 Leadership Dashboard dataset (Recharts): - Conflict hotspots (count by department) - Average resolution time by severity - Escalation rate over time - Category distribution - Redacted case histories for audit trail export Every record passes through redact(..., level='strict'). Inaccessible to employee role (403).
- **Responses:** `200` (Successful Response)

### `GET /analytics/summary`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Analytics Summary
- **Description:** Aggregate-only analytics endpoint for hr_leadership and hr_reviewer. Reads strictly through load_redacted_ticket_store() so no unredacted PII ever enters analytics outputs.
- **Responses:** `200` (Successful Response)

### `GET /auth/demo-users`
- **Tags:** Auth & RBAC
- **Summary:** List Demo Users
- **Description:** Returns non-sensitive demo account personas for the login selector covering all three roles (employee, hr_reviewer, hr_leadership).
- **Responses:** `200` (Successful Response)

### `POST /auth/login`
- **Tags:** Auth & RBAC
- **Summary:** Login
- **Description:** Authenticate an employee / HR reviewer / HR leadership user and issue a signed JWT.
- **Request Body (`application/json`):** `LoginRequest`
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `GET /auth/me`
- **Tags:** Auth & RBAC
- **Summary:** Get Me
- **Description:** Return the currently authenticated user's identity and RBAC role.
- **Responses:** `200` (Successful Response)

### `POST /chat/audit-review`
- **Tags:** Chat & Intake
- **Summary:** Request Human Review
- **Description:** Audit log endpoint triggered when an employee requests human review of an ineligible verdict. Inserts an append-only row into ticket_events.
- **Request Body (`application/json`):** `HumanReviewRequest`
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `POST /chat/upload-evidence`
- **Tags:** Chat & Intake
- **Summary:** Upload Evidence File
- **Responses:** `200` (Successful Response)

### `GET /conversations/{conversation_id}`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Get Conversation
- **Description:** RBAC-enforced conversation retrieval: - employee -> only their own conversations - hr_reviewer -> all conversations - hr_leadership -> FORBIDDEN (403)
- **Parameters:**
  - `conversation_id` (`path`, `string`, required)
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `GET /health`
- **Tags:** Health
- **Summary:** Health Check
- **Description:** Health check endpoint: queries PostgreSQL database and reports connection status. Returns: {"status": "ok", "db": true}
- **Responses:** `200` (Successful Response)

### `GET /policy/search`
- **Tags:** Policy
- **Summary:** Search Policy Endpoint
- **Description:** Vector search across active policy handbook using 384-dimensional cosine similarity. Filters out low-relevance noise below min_score and attaches High/Medium/Low classification.
- **Parameters:**
  - `q` (`query`, `string`, required): Query situation to search in active policies
  - `k` (`query`, `integer`, optional): Number of policy chunks to retrieve
  - `min_score` (`query`, `object`, optional): Optional minimum similarity threshold (defaults to configured POLICY_MIN_SIMILARITY_THRESHOLD)
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `POST /policy/upload`
- **Tags:** Policy
- **Summary:** Upload Policy Document
- **Description:** Uploads and ingests a PDF, DOCX, or TXT policy document (stdlib multipart fallback).
- **Responses:** `200` (Successful Response)

### `GET /policy/versions`
- **Tags:** Policy
- **Summary:** List Policy Versions
- **Description:** Lists all ingested policy versions and their active statuses.
- **Responses:** `200` (Successful Response)

### `GET /tickets`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** List Tickets
- **Description:** RBAC-enforced ticket listing: - employee -> only their own tickets - hr_reviewer -> all tickets, sorted by severity (severe -> moderate -> minor) then oldest age - hr_leadership -> FORBIDDEN (403)
- **Parameters:**
  - `queue` (`query`, `string`, optional): Filter: 'pending' or 'all'
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `POST /tickets/escalation-sweep`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Trigger Escalation Sweep
- **Description:** Run the idempotent SLA breach escalation sweep immediately (same logic as 5-min APScheduler job).
- **Responses:** `200` (Successful Response)

### `GET /tickets/{ticket_id}`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Get Ticket Detail
- **Description:** Full ticket detail view ordered for thoughtful HR review (reasoning before conclusion): 1. employee_words (original statement / transcript) 2. extracted_facts 3. cited_clauses (full policy clause text) 4. severity + rationale + aggravating_factors 5. evidence checklist + files 6. linked_prior_cases + pattern alerts 7. recommendation (clearly marked RECOMMENDATION ONLY) + hr_decisions
- **Parameters:**
  - `ticket_id` (`path`, `string`, required)
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `POST /tickets/{ticket_id}/actions`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Execute Ticket Action
- **Description:** Downstream HR action endpoint (e.g., schedule mediation / assign investigator). Also gated by verify_hr_decision_exists -> 409 if no hr_decisions row exists.
- **Parameters:**
  - `ticket_id` (`path`, `string`, required)
- **Request Body (`application/json`):** `DownstreamActionRequest`
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `GET /tickets/{ticket_id}/audit`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Get Ticket Audit Trail
- **Description:** Return full ordered append-only audit trail for a ticket, including policy_version_id and handbook metadata so past decisions can be re-examined against the governing version.
- **Parameters:**
  - `ticket_id` (`path`, `string`, required)
  - `redacted` (`query`, `boolean`, optional): When true, strip PII using redact(record, 'strict')
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `POST /tickets/{ticket_id}/decision`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Submit Hr Decision
- **Description:** Record an HR reviewer's approve | modify | reject decision in hr_decisions.
- **Parameters:**
  - `ticket_id` (`path`, `string`, required)
- **Request Body (`application/json`):** `HRDecisionRequest`
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `GET /tickets/{ticket_id}/files/{file_id}`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Download Evidence File
- **Description:** Download an uploaded evidence attachment for a ticket (RBAC enforced).
- **Parameters:**
  - `ticket_id` (`path`, `string`, required)
  - `file_id` (`path`, `string`, required)
- **Responses:** `200` (Successful Response), `422` (Validation Error)

### `POST /tickets/{ticket_id}/resolve`
- **Tags:** Tickets, HR Queue & Analytics
- **Summary:** Resolve Ticket
- **Description:** Resolve a ticket. Enforces the Human Gate in the service/DB layer: returns 409 Conflict unless a matching hr_decisions row exists.
- **Parameters:**
  - `ticket_id` (`path`, `string`, required)
- **Request Body (`application/json`):** `object`
- **Responses:** `200` (Successful Response), `422` (Validation Error)

## WebSocket Endpoint

### `WS /ws/chat?token=<jwt>`
- **Allowed Roles:** `employee`, `hr_reviewer` (`4401` on missing/invalid JWT, `4403` for `hr_leadership`).
- **Client Payload:** `{"employee_id": "EMP001", "message": "...", "conversation_id": null, "new_query": true, "files": []}`
- **Server Frames:** `status`, `stream_start`, `token`, `stream_end`, `verdict`, `error` (graceful user-facing text only; never raw tracebacks).

## Component Schemas

### `DownstreamActionRequest`
- `action`: `string` *(required)*
- `details`: `string`

### `HRDecisionRequest`
- `decision`: `string` *(required)*
- `notes`: `string`
- `modified_recommendation`: `object`

### `HTTPValidationError`
- `detail`: `array[ValidationError]`

### `HumanReviewRequest`
- `employee_id`: `string` *(required)*
- `conversation_id`: `string` *(required)*
- `reason`: `object`

### `LoginRequest`
- `identifier`: `string` *(required)*
- `password`: `string` *(required)*

### `ResolveTicketRequest`
- `resolution_notes`: `string`

### `ValidationError`
- `loc`: `array[object]` *(required)*
- `msg`: `string` *(required)*
- `type`: `string` *(required)*
- `input`: `object`
- `ctx`: `object`
