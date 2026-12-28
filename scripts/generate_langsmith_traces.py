from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")


def main() -> int:
    ls_key = os.getenv("LANGSMITH_API_KEY", "").strip()
    ls_tracing = os.getenv("LANGSMITH_TRACING", "").strip().lower() == "true"
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    workspace_id = os.getenv("LANGSMITH_WORKSPACE_ID", "").strip()

    if not ls_key or not ls_tracing:
        print(
            "LangSmith remote tracing is disabled. Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env "
            "(and optionally GEMINI_API_KEY) before running this script to capture live trace URLs."
        )
        return 1

    from langsmith import Client
    from langsmith.run_helpers import trace
    import truststore

    truststore.inject_into_ssl()

    from backend.agent import send_call_turn, start_call_session
    from backend.database import seed

    client_kwargs = {}
    client_kwargs["api_key"] = ls_key
    if workspace_id:
        client_kwargs["workspace_id"] = workspace_id
    client = Client(**client_kwargs)
    project = os.getenv("LANGSMITH_PROJECT", "shramii").strip() or "shramii"

    seed(reset=True)
    trace_urls: list[tuple[str, str]] = []

    with trace(name="shramii_trace_1_success_confirm", project_name=project) as run_ok:
        s1 = start_call_session(1)
        send_call_turn(s1["session_id"], "1")
        t2 = send_call_turn(s1["session_id"], "AC is not cooling, near Metro Pillar 42 at 4 PM")
        run_ok.end(outputs={"status": t2["final_booking_outcome"], "details": t2.get("extracted_details")})
        trace_urls.append(("Successful Confirmation + Detail Extraction", client.get_run_url(run=run_ok)))

    with trace(name="shramii_trace_2_escalated_failure_case", project_name=project) as run_fail:
        s2 = start_call_session(5)
        t3 = send_call_turn(s2["session_id"], "How much will the repair cost?")
        run_fail.end(
            outputs={"human_escalated": t3["human_escalated"], "reason": t3["escalation_reason"]},
            error="Escalated: exact repair cost unavailable in RAG knowledge base",
        )
        trace_urls.append(("Escalated / Failed-Resolution Case", client.get_run_url(run=run_fail)))

    seed(reset=True)
    md_lines = [
        "# Shramii Voice AI Agent — LangSmith Traces",
        "",
        f"- **Project:** `{project}`",
        f"- **Gemini Live Mode:** `{'enabled' if bool(gemini_key) else 'deterministic-fallback'}`",
        "",
    ]
    for label, url in trace_urls:
        md_lines.append(f"- **{label}:** {url}")
        print(f"{label}: {url}")

    (ROOT_DIR / "docs" / "LANGSMITH_TRACES.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
