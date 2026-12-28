# Shramii Voice AI Agent — LangSmith Traces

LangSmith tracing is wired into `backend/agent.py` via `COMPILED_GRAPH.invoke(..., config={...})` and environment variables (`LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`).

## Current Status
- Remote LangSmith tracing is **disabled** in this repository checkout because `LANGSMITH_API_KEY` is intentionally left blank in `.env` / `.env.example` (no fabricated trace IDs are stored).

## Generating Your Two Submission Traces (1 Successful + 1 Failed/Escalated)

1. Add your credentials to `.env`:
   ```env
   GEMINI_API_KEY=your_gemini_api_key
   LANGSMITH_TRACING=true
   LANGSMITH_API_KEY=your_langsmith_api_key
   LANGSMITH_PROJECT=shramii
   LANGSMITH_WORKSPACE_ID=your_workspace_id
   ```
2. Copy the workspace ID from LangSmith workspace settings into `LANGSMITH_WORKSPACE_ID`, then run the trace capture script:
   ```powershell
   .venv\Scripts\python scripts\generate_langsmith_traces.py
   ```
3. The script executes:
   - **Trace 1 (Successful Flow):** Booking `#1` (`Aarav Sharma`) — keypad `1` confirm + detail extraction (`AC is not cooling, near Metro Pillar 42 at 4 PM`).
   - **Trace 2 (Failed / Escalated Flow):** Booking `#5` (`Aditya Bose`) — Case 7 (`How much will the repair cost?`), showing RAG retrieval + honest fallback + human escalation.
4. Copy the two printed LangSmith run URLs into your submission (and share them publicly via LangSmith's **Share** toggle if required by the evaluator).
