# Shramii Voice AI Agent — 3-Minute Demo Recording Script

**Target Duration:** 3:00 minutes  
**Pre-flight:** Ensure PostgreSQL, MongoDB, FastAPI (`http://127.0.0.1:8000`), and Vite (`http://127.0.0.1:5173`) are running, and click **Reset Demo** in the top bar so all 10 tomorrow visits and 4 waitlisted customers are in their clean initial state.

---

### 0:00 – 0:20 | Introduction & Problem
- **On Screen:** Top bar + KPI Strip + Live Call & Inspector tab.
- **Speak:**
  > "Hi, I'm Prakitesh Bakshi. For the Shramii AI/ML Intern assignment, I built a multi-agent Voice AI Operations system that automates T-1 day confirmation calls for home appliance repair visits—so technicians don't arrive at locked or unready homes. It handles English, Hindi, and Hinglish, verifies repair details into structured JSON, prevents technician double-booking in PostgreSQL, and logs full transcripts and decisions in MongoDB."

### 0:20 – 0:40 | Architecture & Tech Stack
- **On Screen:** Briefly point to the **LangGraph Agent Inspector** nodes on the right (`Calling Agent -> Detail & RAG -> Decision Agent -> Human Handoff -> PG + Mongo Sync`) and status pills in the header.
- **Speak:**
  > "The backend uses FastAPI, LangChain tools, and a LangGraph StateGraph with conditional routing and a human handoff node. Transactional state—customers, slots, bookings, and the waiting list—lives in PostgreSQL with a partial unique index preventing slot conflicts, while transcripts, RAG citations, and decision logs sync to MongoDB. LangSmith tracing is wired via environment variables."

### 0:40 – 1:25 | Confirmation, Contradiction & Waitlist Promotion (Case 3)
- **On Screen:** Select **Booking #1 (Aarav Sharma, AC repair, 4:00 PM)** -> click **Start Simulated Call**.
- **Action 1:** Click **Press 1 · Confirm** -> show status turns `CONFIRMED` and Detail Agent asks for appliance problem, landmark, and preferred slot.
- **Action 2:** Click **Cancel (Not Home)** (`"Actually, I will not be home"`).
- **Speak:**
  > "On Turn 1, Aarav presses 1 and the booking confirms. When he changes his mind and says 'Actually, I will not be home,' the Decision Agent detects the contradiction, cancels the booking, records both transitions in `booking_status_history`, and automatically promotes waitlisted customer Isha Jain into the freed 4 PM slot in the same PostgreSQL transaction."

### 1:25 – 2:00 | Multilingual Rescheduling & Full Slot Conflict (Case 5 + Hinglish)
- **On Screen:** Select **Booking #3 (Kabir Mehta, Hinglish)** -> click **Start Simulated Call**.
- **Action 1:** Click **Full Slot (2 PM)** (`"Please reschedule to tomorrow 2 PM"`). Show original 10:00 AM slot is preserved and open slots (4 PM, 6 PM) are offered.
- **Action 2:** Type or send `"Kal possible nahi hai, parso 4 baje kar sakte ho?"` -> show status becomes `RESCHEDULED` to day after tomorrow at 4:00 PM.
- **Speak:**
  > "Next, Kabir requests tomorrow 2 PM, where all three technicians are already booked. The backend preserves his original 10 AM visit and lists open slots. When he replies in Hinglish asking for day after tomorrow at 4 PM, the agent atomically locks the open slot and reschedules."

### 2:00 – 2:25 | RAG Policy Question & Urgent Safety Escalation (Cases 6 & 7)
- **On Screen:** Select **Booking #4 (Diya Roy, Microwave)** -> **Start Simulated Call** -> click **Safety (Burning Smell)**. Then show **Booking #5 (Aditya Bose)** -> click **Cost Question (RAG)**.
- **Speak:**
  > "When Diya reports a burning smell, the Calling Agent short-circuits straight to Human Handoff, instructs her to switch off the main power, and flags the booking. For Aditya's cost question, RAG retrieves `faq_and_pricing.md`, cites the ₹299 diagnostic visit fee, refuses to invent an exact repair quote, and escalates to a human coordinator."

### 2:25 – 2:45 | Databases, SQL & MongoDB Queries
- **On Screen:** Open **Schedule & Bookings** tab -> click **Show PostgreSQL Query** to display tomorrow's technician schedule. Then open **Observability & Tests** tab -> show the saved MongoDB session document and `db.sessions.find({"human_escalated": true})`.
- **Speak:**
  > "In Schedule & Bookings, this PostgreSQL query shows tomorrow's schedule grouped by technician alongside the updated waitlist. In Observability, we see the persisted MongoDB session JSON and the live query filtering human-escalated cases."

### 2:45 – 3:00 | Test Results & Conclusion
- **On Screen:** Click **Run Evaluation Suite** in **Observability & Tests** (12/12 PASS) and mention the Pytest suite.
- **Speak:**
  > "Finally, the automated evaluation suite passes 12/12 cases across English, Hindi, Hinglish, RAG grounding, and prompt-injection defense, alongside our full pytest integration suite. Thank you!"
