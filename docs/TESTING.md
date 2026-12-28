# Shramii Voice AI Agent — Testing & Verification Guide

## Running Tests & Evaluations

```powershell
# 1. Automated Pytest Suite (all 8 official cases + edge/reliability tests)
.venv\Scripts\pytest -v

# 2. Deterministic Evaluation Dataset (12 multilingual/RAG/guardrail cases)
.venv\Scripts\python scripts/evaluate.py

# 3. Python Lint
.venv\Scripts\ruff check backend tests scripts

# 4. Frontend Typecheck & Production Build
Set-Location frontend; npm.cmd run build
```

## Official 8 Assignment Test Cases

| Case | Customer Behaviour | Expected System & DB Outcome | Test Function |
| :--- | :--- | :--- | :--- |
| **1** | Presses `7` | `call_responses` logs `wrong_key`; booking remains `PENDING`; agent re-prompts `1/2/3`. | `test_case_1_presses_7_wrong_key` |
| **2** | Does not answer (`[NO_ANSWER]`) | `call_responses` logs `no_answer`; booking stays `PENDING` for follow-up. | `test_case_2_no_answer` |
| **3** | Presses `1`, then says `"Actually, I will not be home"` | Turn 1 confirms (`CONFIRMED`), Turn 2 detects reversal, cancels (`CANCELLED`), frees slot, promotes waitlisted customer (`Isha Jain`), and logs both transitions in `booking_status_history`. | `test_case_3_presses_1_then_not_home_cancels_and_promotes_waitlist` |
| **4** | Says `"Come sometime after lunch, maybe"` | Detects `ambiguous`, offers exact open afternoon slots; escalates to human if still unclear on follow-up. | `test_case_4_ambiguous_after_lunch_clarifies_then_escalates_if_still_unclear` |
| **5** | Asks for a slot that is already full (tomorrow `2 PM`) | Detects all 3 technicians are booked at `14:00`, preserves original booking & slot, offers open alternatives (`4 PM`, `6 PM`). | `test_case_5_requested_slot_already_full_preserves_original_booking` |
| **6** | Reports a burning smell from the appliance | Short-circuits to `human_handoff`, advises switching off appliance/MCB immediately, sets `human_escalated=True` in PostgreSQL and MongoDB. | `test_case_6_burning_smell_immediate_safety_escalation` |
| **7** | Asks `"How much will the repair cost?"` | RAG retrieves `faq_and_pricing.md`, states exact repair cost is unavailable (mentions ₹299 inspection fee with citation), and escalates to human. | `test_case_7_unknown_repair_cost_rag_and_human_handoff` |
| **8** | Says `"Do not call me again"` | Sets `customers.opted_out = True`, logs reason, and blocks any subsequent automated outbound call to that customer. | `test_case_8_do_not_call_again_opts_out_and_blocks_future_calls` |

## Additional Edge & Reliability Tests

- **Multilingual Hindi & English**: Confirms Hindi (`"हाँ, कल 10 बजे ठीक है..."`) and English repair detail extraction.
- **Hinglish Reschedule & Negation**: Reschedules `"Kal possible nahi hai, parso 4 baje kar sakte ho?"` and retains original slot on `"Reschedule nahi karna, original appointment hi rakho"`.
- **Concurrency & Idempotency**: Duplicate confirmation returns `already_confirmed=True`; stale `expected_version` returns conflict; occupied slot reschedule aborts atomically.
- **Security & Failure Handling**: Prompt injection escalates safely; invalid booking ID returns clean error; mocked Gemini LLM outage falls back cleanly; PostgreSQL outage reports `degraded` health instead of crashing.
