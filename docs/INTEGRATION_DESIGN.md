# Shramii Voice AI — Booking Platform Integration Design

This one-page design explains how the Voice AI Agent plugs into an existing home-appliance repair booking platform (CRM / Field Service Management + Telephony Gateway) without altering core platform reliability.

## End-to-End Integration Flow

```mermaid
flowchart LR
    Scheduler["Platform Daily Scheduler (T-1 Day Cron)"] -->|"POST /api/calls/start (booking_id)"| API["Voice AI Gateway (FastAPI)"]
    Telephony["Telephony Provider (Twilio / Exotel / Browser Sim)"] <-->|"DTMF / Speech / TTS Webhook"| API
    API --> Graph["LangGraph Orchestrator (Calling -> Detail -> Decision / Handoff)"]
    Graph -->|"Read/Write Atomic Tx"| PG["PostgreSQL (Bookings, Slots, Waitlist)"]
    Graph -->|"Async Outbox Sync"| Mongo["MongoDB (Transcripts, Extracted JSON, Logs)"]
    Graph -->|"Policy/FAQ Lookup"| RAG["Knowledge Base Vector Store"]
    Graph -->|"Traces & Latency"| LS["LangSmith (Optional Remote Tracing)"]
    API -->|"Signed Webhooks + Idempotency-Key"| Platform["Existing Booking Platform & CRM"]
    Platform -->|"Human Handoff Queue"| Support["Support Agent Desk"]
```

## 1. APIs & Webhooks

| Direction | Endpoint / Event | Payload & Purpose |
| :--- | :--- | :--- |
| **Platform → Agent** | `POST /api/calls/start` | Triggers T-1 confirmation call for a `booking_id` (checks `customers.opted_out` first). |
| **Telephony → Agent** | `POST /webhooks/telephony/dtmf` (future adapter) | Delivers keypad digit (`1/2/3/7`), speech transcript, or `NO_ANSWER` status with `session_id` + `turn`. |
| **Agent → Platform** | `booking.confirmed`, `booking.cancelled`, `booking.rescheduled` | Signed HMAC webhook notifying the CRM/Technician app of final status + extracted problem & landmark. |
| **Agent → Platform** | `waitlist.promoted` | Notifies dispatch & customer notification service when a freed slot promotes a waitlisted customer. |
| **Agent → CRM** | `handoff.escalated` | Pushes high-priority ticket (burning smell safety alert, unknown cost quote, DND opt-out, or repeated ambiguity) with transcript link. |

## 2. Authoritative Database Tables

- **PostgreSQL (Transactional Source of Truth)**:
  - `customers` (`id`, `name`, `language`, `opted_out`)
  - `technicians` (`id`, `name`) & `technician_availability` (`id`, `technician`, `start`)
  - `bookings` (`id`, `customer`, `slot`, `service`, `status`, `version`, `human_escalated`, `escalation_reason`, `appliance_problem`, `address_landmark`, `preferred_time_slot`) — guarded by partial unique index `one_active_visit` (`slot` where `status != 'CANCELLED'`)
  - `waitlist` (`id`, `customer`, `service`, `day`, `promoted`)
  - `calls`, `call_responses`, `booking_status_history`
- **MongoDB (Document Store)**:
  - `sessions` collection keyed by `session_id` storing full multilingual transcript, extracted JSON, RAG citations, tool execution records, agent decision logs, and `human_escalated` flag for fast support triage (`db.sessions.find({"human_escalated": true})`).

## 3. Failure Handling & Guardrails

1. **Double-Booking Prevention**: Rescheduling runs inside `SELECT ... FOR UPDATE` transactions backed by PostgreSQL partial unique index `one_active_visit`. If the target slot is occupied, the transaction aborts and preserves the original booking.
2. **Optimistic Concurrency & Idempotency**: `bookings.version` prevents stale concurrent updates; `call_responses(session, turn)` prevents duplicate turn processing on webhook retries.
3. **MongoDB Outbox Pattern**: `calls.dirty = true` is saved inside PostgreSQL first; if MongoDB is unreachable, the booking mutation still succeeds and `retry_pending_syncs()` replays pending documents later.
4. **LLM / API Degradations**: Strict timeouts (`15s`), Pydantic structured validation, and automatic deterministic multilingual fallback ensure calls never stall if Gemini or LangSmith is unavailable.
5. **Security**: Untrusted customer speech never generates SQL; prompt-injection patterns route safely to `human_handoff`.
