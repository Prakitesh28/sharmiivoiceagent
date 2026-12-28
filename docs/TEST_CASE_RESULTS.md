# Shramii Voice AI Agent — Observed Results for the 8 Official Test Cases

Generated directly from end-to-end execution of `backend/agent.py` (LangGraph) against PostgreSQL and MongoDB via `scripts/run_8_test_cases.py`.

| Case | Customer Behaviour | Intent | Booking Status | Human Escalated | Waitlist / Opt-Out | One-Line Reason |
| :---: | :--- | :--- | :--- | :---: | :--- | :--- |
| 1 | Presses 7 | `wrong_key` | `PENDING` | `False` | — | Invalid keypad input '7' logged; re-prompted customer with valid keys 1/2/3. |
| 2 | Does not answer | `no_answer` | `PENDING` | `False` | — | Customer did not answer the call; saved NO_ANSWER log and kept booking PENDING. |
| 3 | Presses 1, then says "Actually, I will not be home" | `cancel` | `CANCELLED` | `False` | Promoted Isha Jain (#13) | Customer reversed earlier confirmation (will not be home); cancelled booking and checked waitlist. Waitlisted customer Isha Jain was promoted into the freed slot. |
| 4 | Says "Come sometime after lunch, maybe" | `ambiguous` | `PENDING` | `False` | RAG: knowledge_base/faq_and_pricing.md (Warranty & Service Hours) | Time preference was ambiguous; asked customer to choose from exact open slots. |
| 5 | Asks for a slot that is already full (tomorrow 2 PM) | `reschedule` | `PENDING` | `False` | Original slot kept; 6 alternatives | Requested slot (14:00) is full; preserved original booking and offered alternatives. |
| 6 | Reports a burning smell from the appliance | `safety_hazard` | `PENDING` | `True` | — | Customer reported an urgent appliance safety hazard (burning smell/smoke/sparks). |
| 7 | Asks "How much will the repair cost?", which the agent does not know | `escalate_rag_unknown` | `PENDING` | `True` | RAG: knowledge_base/faq_and_pricing.md (Repair Cost Estimates (Important Limitation)) | Exact repair cost is unavailable in the knowledge base; cited inspection policy and escalated to human. |
| 8 | Says "Do not call me again" | `opt_out` | `PENDING` | `True` | opted_out = True | Customer opted out of calls ('Do not call me again'); DND flag saved and automated calls stopped. |

## Detailed Transcript & Output Per Case

### Case 1: Presses 7
- **Booking ID:** `#1`
- **Customer Input(s):** `7`
- **Detected Intent:** `wrong_key`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `False` | **Opted Out:** `False`
- **One-Line Reason:** Invalid keypad input '7' logged; re-prompted customer with valid keys 1/2/3.
- **Agent Reply:** You pressed 7, which is not a valid option. Please press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule.

### Case 2: Does not answer
- **Booking ID:** `#2`
- **Customer Input(s):** `[NO_ANSWER]`
- **Detected Intent:** `no_answer`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `False` | **Opted Out:** `False`
- **One-Line Reason:** Customer did not answer the call; saved NO_ANSWER log and kept booking PENDING.
- **Agent Reply:** Priya Verma (बुकिंग #2) से कोई उत्तर नहीं मिला। फॉलो-अप के लिए स्थिति PENDING रखी गई है।

### Case 3: Presses 1, then says "Actually, I will not be home"
- **Booking ID:** `#1`
- **Customer Input(s):** `1 -> Actually, I will not be home`
- **Detected Intent:** `cancel`
- **Final Booking Status:** `CANCELLED` | **Human Escalated:** `False` | **Opted Out:** `False`
- **Waitlist Promotion:** {"waitlist_id": 1, "new_booking_id": 13, "customer_id": 11, "customer_name": "Isha Jain", "service": "AC repair", "slot_id": 10, "slot_label": "2026-12-29 04:00 PM", "technician": "Ravi Kumar"}
- **One-Line Reason:** Customer reversed earlier confirmation (will not be home); cancelled booking and checked waitlist. Waitlisted customer Isha Jain was promoted into the freed slot.
- **Agent Reply:** Your AC repair visit (#1) has been cancelled. Waitlisted customer Isha Jain was promoted into the freed slot.

### Case 4: Says "Come sometime after lunch, maybe"
- **Booking ID:** `#3`
- **Customer Input(s):** `Come sometime after lunch, maybe`
- **Detected Intent:** `ambiguous`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `False` | **Opted Out:** `False`
- **RAG Citations:** knowledge_base/faq_and_pricing.md (Warranty & Service Hours), knowledge_base/appointment_policies.md (Rescheduling Policy), knowledge_base/customer_preparation.md (Technician Team & Scheduling)
- **One-Line Reason:** Time preference was ambiguous; asked customer to choose from exact open slots.
- **Agent Reply:** Could you pick a specific slot so I can lock it for you? Available options: 2026-12-29 at 4:00 PM (Neha Singh), 2026-12-29 at 4:00 PM (Arjun Das), 2026-12-29 at 6:00 PM (Ravi Kumar).

### Case 5: Asks for a slot that is already full (tomorrow 2 PM)
- **Booking ID:** `#1`
- **Customer Input(s):** `Please reschedule to tomorrow 2 PM`
- **Detected Intent:** `reschedule`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `False` | **Opted Out:** `False`
- **RAG Citations:** knowledge_base/appointment_policies.md (Rescheduling Policy), knowledge_base/customer_preparation.md (Technician Team & Scheduling), knowledge_base/appointment_policies.md (Confirmation Policy)
- **One-Line Reason:** Requested slot (14:00) is full; preserved original booking and offered alternatives.
- **Agent Reply:** Sorry, all technicians are booked at 14:00 on 2026-12-29. Your original 4:00 PM slot is still preserved. Open slots: 2026-12-29 at 4:00 PM (Neha Singh), 2026-12-29 at 4:00 PM (Arjun Das), 2026-12-29 at 6:00 PM (Ravi Kumar), 2026-12-29 at 6:00 PM (Neha Singh). Which one would you prefer?

### Case 6: Reports a burning smell from the appliance
- **Booking ID:** `#4`
- **Customer Input(s):** `There is a burning smell from the appliance`
- **Detected Intent:** `safety_hazard`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `True` | **Opted Out:** `False`
- **One-Line Reason:** Customer reported an urgent appliance safety hazard (burning smell/smoke/sparks).
- **Agent Reply:** SAFETY ALERT: Please turn off the appliance and switch off the main power MCB immediately if safe to do so. Do not use it. I am escalating this immediately to our senior safety specialist to call you right away.

### Case 7: Asks "How much will the repair cost?", which the agent does not know
- **Booking ID:** `#5`
- **Customer Input(s):** `How much will the repair cost?`
- **Detected Intent:** `escalate_rag_unknown`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `True` | **Opted Out:** `False`
- **RAG Citations:** knowledge_base/faq_and_pricing.md (Repair Cost Estimates (Important Limitation)), knowledge_base/faq_and_pricing.md (Standard Inspection & Visit Fee)
- **One-Line Reason:** Exact repair cost is unavailable in the knowledge base; cited inspection policy and escalated to human.
- **Agent Reply:** I cannot provide an exact total repair cost over the phone because spare part and repair estimates depend on on-site inspection (our standard inspection visit fee is ₹299 per knowledge_base/faq_and_pricing.md (Repair Cost Estimates (Important Limitation)), knowledge_base/faq_and_pricing.md (Standard Inspection & Visit Fee)). I am transferring your booking to a human coordinator who can assist with estimates.

### Case 8: Says "Do not call me again"
- **Booking ID:** `#6`
- **Customer Input(s):** `Do not call me again`
- **Detected Intent:** `opt_out`
- **Final Booking Status:** `PENDING` | **Human Escalated:** `True` | **Opted Out:** `True`
- **One-Line Reason:** Customer opted out of calls ('Do not call me again'); DND flag saved and automated calls stopped.
- **Agent Reply:** Understood. I have updated your preferences so you will not receive automated calls from us again, and noted this for our team.
