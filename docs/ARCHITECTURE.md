# Shramii Voice AI Agent — Architecture Reference

## System Overview

Shramii Voice AI Agent automates T-1 day confirmation calls for home appliance repair visits while guaranteeing transactional booking integrity, multilingual understanding (English, Hindi, Hinglish), grounded RAG answers, and safe human escalation.

```mermaid
flowchart TB
    UI["React + TypeScript Operations Console (Vite)"] -->|REST API| API["FastAPI Backend (backend/main.py)"]
    API --> LG["LangGraph StateGraph (backend/agent.py)"]
    LG --> Tools["LangChain Tools (backend/tools.py)"]
    LG --> RAG["Hybrid Vector RAG (backend/rag.py)"]
    RAG --> KB["knowledge_base/*.md"]
    Tools --> PG["PostgreSQL 17 (backend/database.py)"]
    Tools --> Mongo["MongoDB 8 (sessions collection)"]
    LG -.->|"Optional Remote Tracing"| LS["LangSmith"]
```

## LangGraph Multi-Agent Workflow

```mermaid
stateDiagram-v2
    [*] --> calling_agent
    calling_agent --> persist: Initial greeting / Invalid booking
    calling_agent --> human_handoff: safety_hazard / request_human / prompt_injection
    calling_agent --> decision_agent: wrong_key / no_answer / opt_out / irrelevant
    calling_agent --> detail_verification_agent: confirm / cancel / reschedule / provide_details / ask_question / ambiguous

    detail_verification_agent --> decision_agent: Details persisted, RAG & slot availability checked

    decision_agent --> human_handoff: Unknown cost / Repeated ambiguity / Repeated wrong key
    decision_agent --> persist: Confirmed / Cancelled / Rescheduled / Clarified

    human_handoff --> persist: Flagged human_escalated=True
    persist --> [*]
```

### Node Responsibilities
1. **`calling_agent`** ([backend/agent.py](file:///c:/Users/Prakitesh/New%20folder%20(9)/sharmiivoiceagent/backend/agent.py)):
   - Fetches booking context via `get_booking_details` and enforces `customers.opted_out` before initiating outreach.
   - Prompts customer: *"Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."*
   - Classifies subsequent turns using `ChatGoogleGenerativeAI.with_structured_output(CustomerTurnAnalysis)` when `GEMINI_API_KEY` is configured, or deterministic multilingual fallback otherwise.
2. **`detail_verification_agent`**:
   - Calls `search_knowledge_base` for policy/pricing/safety questions.
   - Persists extracted `appliance_problem`, `address_landmark`, and `preferred_time_slot` via `verify_customer_details`.
   - Checks slot conflicts and open alternatives via `check_technician_availability` and `get_available_slots`.
3. **`decision_agent`**:
   - Executes deterministic state changes (`confirm_appointment`, `cancel_appointment`, `reschedule_appointment`, `opt_out_customer`) with a concise `one_line_reason`.
   - Handles negations and reversals (e.g., pressing `1` then saying *"Actually, I will not be home"*, or *"Reschedule nahi karna, original appointment hi rakho"*).
   - Preserves original bookings whenever a requested slot is full and offers open slots.
4. **`human_handoff`**:
   - Invokes `escalate_to_human` for burning smell safety hazards, unknown exact repair costs, explicit human requests, prompt injections, or repeated ambiguity.
5. **`persist`**:
   - Writes `Call` + `Response` to PostgreSQL and syncs the full conversation transcript, tool calls, RAG citations, and decision logs to MongoDB via `sync()`.

## Why Both PostgreSQL and MongoDB?

| Store | Data Stored | Why It Belongs Here |
| :--- | :--- | :--- |
| **PostgreSQL** | `customers`, `technicians`, `technician_availability`, `bookings`, `waitlist`, `call_responses`, `booking_status_history`, `calls` | Requires ACID transactions, foreign keys, optimistic locking (`version`), and the partial unique index `one_active_visit` to prevent double-booking a technician slot. |
| **MongoDB** | `sessions` documents (transcripts, extracted JSON, RAG chunks, tool results, decision logs, `human_escalated`) | Semi-structured, variable-length nested conversation logs that evolve across turns and support fast support-desk queries like `db.sessions.find({"human_escalated": true})`. |

## RAG Grounding & Anti-Hallucination Design

- Documents in `knowledge_base/*.md` are split into section-aware chunks via `RecursiveCharacterTextSplitter`.
- `backend/rag.py` combines word-level & character n-gram TF-IDF cosine similarity with multilingual Hindi/Hinglish alias expansion (and optional `GoogleGenerativeAIEmbeddings` reranking when `GEMINI_API_KEY` is present).
- `knowledge_base/faq_and_pricing.md` lists the ₹299 diagnostic inspection fee while explicitly noting that exact repair costs depend on on-site inspection—preventing fabricated quotes and triggering honest human escalation for Case 7.
