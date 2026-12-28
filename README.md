# Shramii Voice AI Agent

> **Review the assignment** ? [Eight observed outcomes](docs/TEST_CASE_RESULTS.md) ? [Platform integration](docs/INTEGRATION_DESIGN.md) ? [Ten training examples](data/finetuning_samples.jsonl). The latest local run passed 16 integration tests, including two simultaneous requests for one technician slot. The demo recording and shared LangSmith traces are pending.

**Author:** Prakitesh Bakshi  
**Role Target:** Shramii AI/ML Engineer Intern Technical Assignment  
**Repository:** `sharmiivoiceagent`

An intelligent, multilingual multi-agent Voice AI & Dispatch Operations system that simulates outbound T-1 day confirmation calls for home appliance repair visits—verifying appointment details in **English, Hindi, and Hinglish**, handling rescheduling conflicts and waitlist promotions atomically in **PostgreSQL**, answering policy questions via **RAG** with citations, escalating urgent or unknown cases to human agents, and persisting full transcripts and decision logs in **MongoDB**.

---

## Screenshots

### 1. Live Call Console & LangGraph Agent Inspector
![Live Call Console and Agent Inspector](docs/screenshots/01-live-call-inspector.png)

### 2. Tomorrow's Technician Schedule (SQL) & Booking Management
![Tomorrow Technician Schedule and Bookings](docs/screenshots/02-schedule-bookings.png)

### 3. Observability, MongoDB Documents & Evaluation Suite
![Observability and Evaluations](docs/screenshots/03-observability-evals.png)

---

## Assignment Objective

A home appliance repair service has **10 visits booked for tomorrow**, **3 technicians** (`Ravi Kumar`, `Neha Singh`, `Arjun Das`), and a **waiting list of 4 customers** (`Isha Jain`, `Kunal Sen`, `Tara Nair`, `Dev Soni`). This system:
1. Initiates a simulated confirmation call (*"Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."*).
2. Saves every customer response (including `NO_ANSWER` and invalid keypad entries like `7`).
3. Collects repair details (**appliance problem**, **address landmark**, **preferred time slot**) in English, Hindi, or Hinglish into structured Pydantic JSON.
4. Executes deterministic booking updates, prevents double-booking a technician slot, and promotes waitlisted customers into freed slots inside the same PostgreSQL transaction.
5. Uses RAG over `knowledge_base/` with citations and escalates safety hazards (e.g., burning smell), unknown repair cost estimates, opt-outs (*"Do not call me again"*), and repeated ambiguity to a human coordinator.

---

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript Console (Vite)"] -->|REST API| API["FastAPI Backend (backend/main.py)"]
    API --> LG["LangGraph Workflow (backend/agent.py)"]
    LG --> Tools["12 LangChain @tool Functions (backend/tools.py)"]
    LG --> RAG["Hybrid Vector RAG (backend/rag.py)"]
    RAG --> KB["knowledge_base/*.md"]
    Tools --> PG["PostgreSQL 17 (Bookings, Slots, Waitlist)"]
    Tools --> Mongo["MongoDB 8 (Transcripts, Extracted JSON, Logs)"]
    LG -.->|"Configurable Env Tracing"| LS["LangSmith"]
```

## LangGraph Multi-Agent Workflow

```mermaid
stateDiagram-v2
    [*] --> calling_agent
    calling_agent --> persist: Greeting / Invalid Booking
    calling_agent --> human_handoff: safety_hazard / request_human / prompt_injection
    calling_agent --> decision_agent: wrong_key / no_answer / opt_out / irrelevant
    calling_agent --> detail_verification_agent: confirm / cancel / reschedule / provide_details / ask_question / ambiguous

    detail_verification_agent --> decision_agent: Persist Details, Run RAG & Slot Availability Check

    decision_agent --> human_handoff: Unknown Repair Cost / Repeated Ambiguity / Repeated Wrong Key
    decision_agent --> persist: Confirmed / Cancelled (+ Waitlist) / Rescheduled / Clarified

    human_handoff --> persist: Flagged human_escalated=True
    persist --> [*]
```

---

## Technology Stack

- **AI & Orchestration:** Python, LangGraph (`StateGraph`), LangChain (`ChatGoogleGenerativeAI`, `@tool`, `with_structured_output`), Pydantic v2, Hybrid TF-IDF + optional Gemini Embeddings RAG (`scikit-learn` + `langchain-text-splitters`), LangSmith tracing hooks.
- **Databases:** PostgreSQL 17 (via SQLAlchemy 2 + `psycopg` 3) & MongoDB 8 (via `pymongo` 4).
- **Backend:** FastAPI + Uvicorn + structured logging + secret redaction.
- **Frontend:** React 19, TypeScript, Vite 7, Lucide Icons, Manrope Variable font, optional Browser Web Speech API (`SpeechRecognition` / `speechSynthesis`) with graceful text fallback.
- **Quality & CI:** Pytest, Ruff, Playwright, GitHub Actions (`.github/workflows/ci.yml`), Docker Compose (`docker-compose.yml`).

---

## Database Design: Why PostgreSQL AND MongoDB?

| Database | Stored Entities | Why It Belongs Here |
| :--- | :--- | :--- |
| **PostgreSQL** | `customers`, `technicians`, `technician_availability`, `bookings`, `waitlist`, `call_responses`, `booking_status_history`, `calls` | Enforces ACID transactions, foreign keys, optimistic locking (`version`), and the partial unique index `one_active_visit` (`UNIQUE (slot) WHERE status != 'CANCELLED'`) so two customers can never book the same technician slot. |
| **MongoDB** | `sessions` collection (full multilingual transcript, extracted JSON, RAG citations, tool call records, decision logs, `human_escalated`) | Ideal for nested, variable-length multi-turn conversation logs and fast support queries like `db.sessions.find({"human_escalated": true})`. Synced via a PostgreSQL outbox (`calls.dirty`) so temporary MongoDB unavailability never drops a booking update. |

### Demo Queries (Also Viewable Live in the UI)

**PostgreSQL — Tomorrow's Schedule by Technician:**
```sql
SELECT
    t.name AS technician,
    ta.id AS slot_id,
    TO_CHAR(ta.start AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD HH24:MI') AS slot_time_ist,
    b.id AS booking_id,
    c.name AS customer_name,
    c.language AS preferred_language,
    b.service AS service_type,
    COALESCE(b.status, 'AVAILABLE') AS slot_status,
    COALESCE(b.human_escalated, FALSE) AS human_escalated
FROM technician_availability ta
JOIN technicians t ON t.id = ta.technician
LEFT JOIN bookings b ON b.slot = ta.id AND b.status != 'CANCELLED'
LEFT JOIN customers c ON c.id = b.customer
WHERE (ta.start AT TIME ZONE 'Asia/Kolkata')::date = :target_date
ORDER BY t.name, ta.start;
```

**MongoDB — Find Cases Sent to a Human:**
```javascript
db.sessions.find({ "human_escalated": true })
```

---

## Setup & Running Locally

### 1. Environment Variables
Copy `.env.example` to `.env` and fill in your credentials:
```bash
cp .env.example .env
```

| Variable | Required | Description |
| :--- | :--- | :--- |
| `POSTGRES_PASSWORD` | Yes | Password for local/Docker PostgreSQL |
| `DATABASE_URL` | Yes | SQLAlchemy connection string (default port `55432`) |
| `MONGO_URL` | Yes | MongoDB connection URI (default `mongodb://127.0.0.1:57017`) |
| `MONGO_DB` | No | MongoDB database name (default `shramii`) |
| `GEMINI_API_KEY` | Optional | Enables live Gemini (`gemini-2.5-flash`). Without it, the app transparently runs in **Deterministic Fallback Mode**. |
| `GEMINI_MODEL` | No | Default `gemini-2.5-flash` |
| `LANGSMITH_TRACING` | Optional | Set `true` to enable remote LangSmith tracing |
| `LANGSMITH_API_KEY` | Optional | Your LangSmith API key (when unset, remote tracing is honestly reported disabled) |
| `LANGSMITH_PROJECT` | No | Default `shramii` |

### 2. Start Databases (Docker Compose)
```bash
docker compose up -d
```
*(Or use local PostgreSQL 17 on `127.0.0.1:55432` and MongoDB 8 on `127.0.0.1:57017`.)*

### 3. Install Backend Dependencies & Seed Database
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m backend.database
```

### 4. Build / Run Frontend & Start Backend
```bash
cd frontend
npm install
npm run build
cd ..
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
For frontend hot-reload during development, also run `npm run dev` in `frontend/` (`http://127.0.0.1:5173`, proxied to `:8000`).

---

## How to Simulate a Call

1. Open `http://127.0.0.1:8000` (or `http://127.0.0.1:5173`).
2. Select any seeded booking (e.g., `#1 Aarav Sharma`, `#2 Priya Verma` Hindi, `#3 Kabir Mehta` Hinglish) and click **Start Simulated Call**.
3. Use the IVR keypad buttons (`1 Confirm`, `2 Cancel`, `3 Reschedule`, `7 Wrong Key`, `No Answer`), type English/Hindi/Hinglish text, use the quick scenario pills, or toggle **Enable Browser Voice** to test Web Speech mic/TTS.
4. Inspect live LangGraph node transitions, tool calls, and RAG citations in the **Agent Inspector** panel on the right.

---

## Running Tests & Evaluations

```bash
# Pytest suite (all 8 official cases + multilingual, concurrency, security, and failure tests)
pytest -v

# Deterministic 12-case NLU + RAG evaluation suite
python scripts/evaluate.py

# Lint check
ruff check backend tests scripts
```

---

## Example Multilingual Conversations

- **Hindi Confirmation:** `"हाँ, कल 10 बजे ठीक है। पानी लीक हो रहा है, शिव मंदिर के पास।"` -> Confirms visit in PostgreSQL and stores extracted Hindi problem + landmark.
- **Hinglish Reschedule:** `"Kal possible nahi hai, parso 4 baje kar sakte ho?"` -> Checks slot availability for day after tomorrow 16:00 and reschedules atomically.
- **Negation Retention:** `"Reschedule nahi karna, original appointment hi rakho"` -> Recognizes negation and preserves original slot.
- **Reversal (Case 3):** Presses `1` -> confirms, then says `"Actually, I will not be home"` -> cancels booking, frees slot, and promotes `Isha Jain` from waitlist.

---

## Project Documentation & Artifacts

- [docs/INTEGRATION_DESIGN.md](docs/INTEGRATION_DESIGN.md) — One-page booking platform integration design (APIs, webhooks, DB tables, failure handling)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Detailed multi-agent, database, and RAG architecture
- [docs/TEST_CASE_RESULTS.md](docs/TEST_CASE_RESULTS.md) — Observed end-to-end results for all 8 official assignment test cases
- [docs/LANGSMITH_TRACES.md](docs/LANGSMITH_TRACES.md) — Instructions & script to capture the 2 LangSmith traces
- [docs/TESTING.md](docs/TESTING.md) — Test matrix and verification commands
- [docs/ASSIGNMENT_CHECKLIST.md](docs/ASSIGNMENT_CHECKLIST.md) — Requirement-to-implementation traceability matrix
- [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md) — 20-minute review prep + 25 codebase-grounded Q&As
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — Exact 3-minute demo video script
- [data/finetuning_samples.jsonl](data/finetuning_samples.jsonl) — 10 JSONL samples mapping Hindi/Hinglish/English replies to `CustomerTurnAnalysis` JSON

### Submission package

The architecture flow and booking-platform integration diagram are available in the app under **Observability & Tests** and as [standalone diagrams](docs/screenshots/architecture-flow.svg).

Submit this GitHub repository URL, a three-minute screen recording, and two shareable LangSmith trace URLs. The recording script is in `docs/DEMO_SCRIPT.md`; trace setup is in `docs/LANGSMITH_TRACES.md`. Do not describe the current local evaluation as a live Gemini run. Upload the actual video to the destination requested by Shramii and include its view link alongside the repository and trace links.

---

## Known Limitations & Future Improvements

- **Simulated Telephony & Browser Voice:** Uses text simulation + browser Web Speech API rather than live PSTN calls; production deployment would attach a Twilio/Exotel media stream adapter.
- **Offline NLU Fallback:** When `GEMINI_API_KEY` is omitted, NLU uses a deterministic multilingual classifier; enabling `GEMINI_API_KEY` activates `gemini-2.5-flash` structured outputs and hybrid Gemini embeddings.
- **Future Enhancements:** Alembic migrations, streaming token/audio responses over WebSockets, and automated LangSmith dataset uploads in CI.
