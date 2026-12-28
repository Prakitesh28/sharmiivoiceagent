# Shramii Voice AI Agent — 20-Minute Technical Interview Guide

**Candidate:** Prakitesh Bakshi  
**Repository:** `sharmiivoiceagent`

---

## Core Architecture Talking Points

1. **Why LangGraph?**  
   Confirming a repair call isn't a single prompt-response—it is stateful, cyclic, and branch-heavy. A customer might press `1`, then ask a pricing question (RAG), then change their mind (*"Actually, I won't be home"*), triggering cancellation and waitlist promotion. LangGraph's `StateGraph` gives explicit typed state (`CallState`), deterministic conditional routing (`route_after_calling`, `route_after_decision`), loop control (`MAX_RECURSION_LIMIT = 12`), and guaranteed termination at `persist -> END`.

2. **LangChain vs. LangGraph**  
   **LangChain** handles model abstractions (`ChatGoogleGenerativeAI`), structured Pydantic extraction (`with_structured_output(CustomerTurnAnalysis)`), text splitting (`RecursiveCharacterTextSplitter`), and `@tool` definitions in [backend/tools.py](file:///c:/Users/Prakitesh/New%20folder%20(9)/sharmiivoiceagent/backend/tools.py). **LangGraph** orchestrates the multi-agent state machine (`calling_agent`, `detail_verification_agent`, `decision_agent`, `human_handoff`, `persist`) and conditional edges in [backend/agent.py](file:///c:/Users/Prakitesh/New%20folder%20(9)/sharmiivoiceagent/backend/agent.py).

3. **How Agents Communicate**  
   Agents communicate by reading from and returning partial updates to the shared `CallState` dictionary (`session_id`, `booking`, `detected_intent`, `retrieved_documents`, `extracted_details`, `proposed_appointment_slot`, `human_escalated`, `graph_transitions`, `tool_calls`).

4. **Why Both PostgreSQL and MongoDB?**  
   - **PostgreSQL** owns relational, transactional booking state (`bookings`, `technician_availability`, `waitlist`, `booking_status_history`, `call_responses`). It enforces ACID transactions, optimistic locking (`version`), and the partial unique index `one_active_visit` so two customers can never book the same technician slot.  
   - **MongoDB** owns nested, variable-schema call records in `sessions` (turn-by-turn transcripts, extracted JSON, RAG chunks, tool results, and `human_escalated` flags for `db.sessions.find({"human_escalated": true})`).

5. **How Booking Conflicts Are Prevented**  
   `reschedule_appointment` uses `SELECT ... FOR UPDATE` on both the `Booking` and target `Slot`, checks if any active booking (`status != 'CANCELLED'`) occupies `new_slot_id`, and is backed by the database-level partial unique index `one_active_visit`. If occupied, the transaction aborts and preserves the original booking.

6. **How Hallucinations Are Reduced**  
   - The LLM never generates SQL or directly mutates bookings; it only outputs a validated `CustomerTurnAnalysis` schema.  
   - Deterministic Python tools execute all PostgreSQL mutations.  
   - `knowledge_base/faq_and_pricing.md` explicitly states exact repair costs are unavailable over the phone, so Case 7 cites the ₹299 diagnostic fee and escalates to a human instead of inventing a quote.

7. **How Multilingual Intent & Negation Work**  
   Prompts and fallback rules support English, Devanagari Hindi, and Romanized Hinglish. Negation patterns like *"Reschedule nahi karna, original appointment hi rakho"* and multi-turn reversals like pressing `1` then saying *"Actually, I will not be home"* are explicitly modeled via `is_negated_or_contradiction`.

---

## 25 Likely Technical Interview Questions & Grounded Answers

1. **Walk me through what happens when a user clicks "Start Simulated Call" in the UI.**  
   `App.tsx` calls `POST /api/calls/start` -> `backend/main.py` calls `start_call_session(booking_id)` -> `COMPILED_GRAPH.invoke` enters `calling_agent_node` -> `get_booking_details` reads PostgreSQL -> checks `opted_out` -> generates greeting with `"Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."` -> `persist_node` saves `Call` in PostgreSQL and syncs the document to MongoDB.

2. **How does `one_active_visit` work in PostgreSQL?**  
   In [backend/database.py](file:///c:/Users/Prakitesh/New%20folder%20(9)/sharmiivoiceagent/backend/database.py), `Index("one_active_visit", Booking.slot, unique=True, postgresql_where=Booking.status != "CANCELLED")` enforces uniqueness on `bookings.slot` only for active visits. Cancelled bookings don't block the slot, allowing waitlist promotion into that same slot.

3. **What happens if MongoDB goes down mid-call?**  
   `persist_node` calls `save_conversation`, which writes `Call(state=..., dirty=True)` inside PostgreSQL first, then calls `sync(session_id)`. If `mongo.replace_one` raises `PyMongoError`, `sync()` logs `mongo_pending`, leaves `dirty=True`, and the booking transaction still succeeds. On recovery, `retry_pending_syncs()` replays pending documents.

4. **Walk through Case 3 (`Presses 1, then says "Actually, I will not be home"`).**  
   Turn 1 (`"1"`) routes `calling_agent -> detail_verification_agent -> decision_agent`, runs `confirm_appointment` (`PENDING -> CONFIRMED`), and asks for repair details. Turn 2 (`"Actually, I will not be home"`) detects `intent="cancel"` and `is_contradiction=True`, runs `cancel_appointment` (`CONFIRMED -> CANCELLED`), promotes waitlisted `Isha Jain` into the freed slot via `_promote_waitlist_in_tx`, and logs both transitions in `booking_status_history`.

5. **Why did you drop the unique constraint on `booking_status_history.session`?**  
   Because a single call session can legitimately have two status transitions—like Case 3 where Turn 1 confirms (`CONFIRMED`) and Turn 2 cancels (`CANCELLED`). Allowing multiple history rows per session preserves the full audit trail.

6. **How is duplicate confirmation or stale concurrent update prevented?**  
   `confirm_appointment` checks `if b.status == "CONFIRMED": return {"already_confirmed": True}` and also supports optimistic locking via `expected_version` alongside `with_for_update=True` row locks.

7. **How does Case 5 (requesting an already-full slot) work?**  
   In `seed()`, tomorrow's `10:00`, `12:00`, and `14:00` slots are occupied across all 3 technicians (`Ravi Kumar`, `Neha Singh`, `Arjun Das`), while `16:00` (Neha/Arjun) and `18:00` (all 3) are open. Asking for `2 PM` causes `check_technician_availability` to return `is_available=False`, so `decision_agent_node` preserves the original booking and lists open slots from `get_available_slots`.

8. **How does your RAG system work without external paid vector DBs?**  
   `KnowledgeBaseRAG` in [backend/rag.py](file:///c:/Users/Prakitesh/New%20folder%20(9)/sharmiivoiceagent/backend/rag.py) chunks `knowledge_base/*.md` with `RecursiveCharacterTextSplitter`, builds word-bigram and character-ngram TF-IDF matrices via `scikit-learn` with multilingual Hindi/Hinglish alias expansion, and optionally blends Gemini embeddings when `GEMINI_API_KEY` is configured.

9. **Why didn't you put repair prices in `faq_and_pricing.md`?**  
   We intentionally included the ₹299 diagnostic inspection fee while explicitly documenting that exact repair costs require on-site inspection. That ensures Case 7 (*"How much will the repair cost?"*) grounds its answer in retrieved evidence, refuses to hallucinate a quote, and escalates to a human.

10. **How do you handle urgent safety issues like a burning smell?**  
    `calling_agent_node` prioritizes `safety_hazard` above normal booking intents and `route_after_calling` routes directly to `human_handoff`, skipping routine confirmation. The agent instructs the user to turn off the appliance/MCB and sets `human_escalated=True` in PostgreSQL and MongoDB.

11. **What happens when a customer says `"Do not call me again"` (Case 8)?**  
    `decision_agent_node` invokes `opt_out_customer`, setting `customers.opted_out = True` and logging the reason. If someone later tries `start_call_session` for that booking, `calling_agent_node` checks `booking["opted_out"]` and blocks automated calling.

12. **How do you handle `"Come sometime after lunch, maybe"` (Case 4)?**  
    `_extract_time_hour` detects vague qualifiers (`"after lunch"`, `"maybe"`, `"shayad"`) without a concrete hour, marks `intent="ambiguous"`, and `decision_agent_node` proposes exact open afternoon slots (`16:00`, `18:00`). If the customer remains ambiguous on Turn 2 (`ambiguous_count >= 2`), it escalates to `human_handoff`.

13. **How do you prevent prompt injection?**  
    Customer input is never concatenated into SQL (`SQLAlchemy` ORM + parameterized `text()` only). Known injection phrases (*"ignore previous instructions"*, *"free repair"*, *"system prompt"*) trigger `intent="prompt_injection"` and route straight to `human_handoff`.

14. **How does the system behave when `GEMINI_API_KEY` is missing or Gemini returns a 503?**  
    `get_llm_status()` transparently reports `deterministic-fallback`, and `_analyze_customer_turn` catches exceptions from `ChatGoogleGenerativeAI.with_structured_output` and falls back to `_heuristic_analyze` while recording `error_state`.

15. **How is LangSmith integrated?**  
    `COMPILED_GRAPH.invoke` receives `run_name` and `metadata` (`session_id`, `booking_id`). When `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are set, LangChain/LangGraph emits traces automatically; when missing, `get_langsmith_status()` reports remote tracing disabled without fabricating trace IDs.

16. **How do you evaluate the agent systematically?**  
    `scripts/evaluate.py` runs 12 deterministic test cases covering English/Hindi/Hinglish, negation, RAG grounding, safety hazards, opt-out, and prompt injection, while `tests/test_voice_agent.py` runs 15 end-to-end pytest tests against live PostgreSQL and MongoDB.

17. **What are the 10 JSONL samples in `data/finetuning_samples.jsonl`?**  
    They pair system prompts and Hindi/Hinglish/English customer utterances with target `CustomerTurnAnalysis` JSON strings so a smaller model could later be fine-tuned for low-latency edge NLU.

18. **How does browser voice mode work, and what happens if mic permission is denied?**  
    `App.tsx` uses Web Speech API (`SpeechRecognition` / `speechSynthesis`) as an optional layer over the primary text pipeline. If unsupported or `not-allowed`, `handleToggleMic` catches the denial and shows a clear notice while continuing in text simulation mode.

19. **Why did you use `with_for_update=True` in SQLAlchemy?**  
   To serialize concurrent updates on the same booking or target slot at the database row level so two parallel requests cannot double-book a slot or corrupt `version`.

20. **How do you handle invalid booking IDs or missing sessions?**  
    `get_booking_details` validates positive integers and returns `{"ok": False, "error": ...}`; FastAPI converts missing bookings/sessions into HTTP `404` responses without exposing stack traces.

21. **How are secrets protected in logs and API responses?**  
    `.env` is gitignored, `redact_secrets()` strips Gemini/LangSmith keys and Postgres passwords from error messages, and `/api/health` only exposes boolean configuration flags.

22. **What is the role of `calls` and `call_responses` in PostgreSQL vs `sessions` in MongoDB?**  
    `call_responses` enforces `UniqueConstraint("session", "turn")` for idempotent per-turn audit queries in SQL, `calls` acts as the transactional outbox, and MongoDB `sessions` stores rich nested transcripts and tool payloads.

23. **What tradeoffs did you make for a 2-day assignment?**  
   Used a local hybrid TF-IDF + optional Gemini embeddings RAG instead of managing a separate Pinecone/Qdrant service, used browser Web Speech + text simulation instead of paid Twilio numbers, and included a deterministic fallback so evaluators can run everything without API keys.

24. **What would you change before deploying to production?**  
   Add real telephony webhook adapters (Twilio/Exotel signature verification + streaming STT/TTS like Deepgram/ElevenLabs), Redis-backed rate limiting, Alembic schema migrations instead of `ALTER TABLE IF NOT EXISTS`, and an asynchronous background worker (Celery/Temporal) for outbound call scheduling and retry queues.

25. **How can an interviewer verify both DBs live during the demo?**  
   In the **Schedule & Bookings** tab, click **Show PostgreSQL Query** to inspect `TOMORROW_SCHEDULE_SQL` and live rows; in **Observability & Tests**, inspect the saved MongoDB JSON document and `db.sessions.find({"human_escalated": true})`.
