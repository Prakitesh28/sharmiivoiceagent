from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("SHRAMII_DISABLE_LIVE_LLM", "1")
os.environ.setdefault("SHRAMII_DISABLE_LIVE_EMBEDDINGS", "1")

from backend.agent import send_call_turn, start_call_session  # noqa: E402
from backend.database import seed  # noqa: E402


def run_all_8_official_cases() -> list[dict]:
    """Execute all 8 official assignment test cases end-to-end against PostgreSQL and MongoDB."""
    results = []

    # Case 1: Presses 7
    seed(reset=True)
    s = start_call_session(1)
    t = send_call_turn(s["session_id"], "7")
    results.append(
        {
            "case": 1,
            "customer_behaviour": "Presses 7",
            "booking_id": 1,
            "turns": ["7"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Case 2: Does not answer
    seed(reset=True)
    s = start_call_session(2)
    t = send_call_turn(s["session_id"], "[NO_ANSWER]")
    results.append(
        {
            "case": 2,
            "customer_behaviour": "Does not answer",
            "booking_id": 2,
            "turns": ["[NO_ANSWER]"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Case 3: Presses 1, then says "Actually, I will not be home"
    seed(reset=True)
    s = start_call_session(1)
    t1 = send_call_turn(s["session_id"], "1")
    t2 = send_call_turn(s["session_id"], "Actually, I will not be home")
    results.append(
        {
            "case": 3,
            "customer_behaviour": 'Presses 1, then says "Actually, I will not be home"',
            "booking_id": 1,
            "turns": ["1", "Actually, I will not be home"],
            "turn_1_status": t1["final_booking_outcome"],
            "detected_intent": t2["detected_intent"],
            "booking_status_after": t2["final_booking_outcome"],
            "human_escalated": t2["human_escalated"],
            "opted_out": t2["booking"]["opted_out"],
            "waitlist_promoted": t2.get("waitlist_promoted"),
            "rag_citations": t2.get("rag_citations", []),
            "one_line_reason": t2["one_line_reason"],
            "agent_reply": t2["assistant_reply"],
        }
    )

    # Case 4: Says "Come sometime after lunch, maybe"
    seed(reset=True)
    s = start_call_session(3)
    t = send_call_turn(s["session_id"], "Come sometime after lunch, maybe")
    results.append(
        {
            "case": 4,
            "customer_behaviour": 'Says "Come sometime after lunch, maybe"',
            "booking_id": 3,
            "turns": ["Come sometime after lunch, maybe"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "offered_slots_count": len(t.get("available_slots", [])),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Case 5: Asks for a slot that is already full (tomorrow 2 PM)
    seed(reset=True)
    s = start_call_session(1)
    orig_slot = s["booking"]["slot"]
    t = send_call_turn(s["session_id"], "Please reschedule to tomorrow 2 PM")
    results.append(
        {
            "case": 5,
            "customer_behaviour": "Asks for a slot that is already full (tomorrow 2 PM)",
            "booking_id": 1,
            "turns": ["Please reschedule to tomorrow 2 PM"],
            "original_slot_preserved": orig_slot == t["booking"]["slot"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "offered_slots_count": len(t.get("available_slots", [])),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Case 6: Reports a burning smell from the appliance
    seed(reset=True)
    s = start_call_session(4)
    t = send_call_turn(s["session_id"], "There is a burning smell from the appliance")
    results.append(
        {
            "case": 6,
            "customer_behaviour": "Reports a burning smell from the appliance",
            "booking_id": 4,
            "turns": ["There is a burning smell from the appliance"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Case 7: Asks "How much will the repair cost?", which the agent does not know
    seed(reset=True)
    s = start_call_session(5)
    t = send_call_turn(s["session_id"], "How much will the repair cost?")
    results.append(
        {
            "case": 7,
            "customer_behaviour": 'Asks "How much will the repair cost?", which the agent does not know',
            "booking_id": 5,
            "turns": ["How much will the repair cost?"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Case 8: Says "Do not call me again"
    seed(reset=True)
    s = start_call_session(6)
    t = send_call_turn(s["session_id"], "Do not call me again")
    results.append(
        {
            "case": 8,
            "customer_behaviour": 'Says "Do not call me again"',
            "booking_id": 6,
            "turns": ["Do not call me again"],
            "detected_intent": t["detected_intent"],
            "booking_status_after": t["final_booking_outcome"],
            "human_escalated": t["human_escalated"],
            "opted_out": t["booking"]["opted_out"],
            "waitlist_promoted": t.get("waitlist_promoted"),
            "rag_citations": t.get("rag_citations", []),
            "one_line_reason": t["one_line_reason"],
            "agent_reply": t["assistant_reply"],
        }
    )

    # Restore clean demo seed at end
    seed(reset=True)
    return results


def write_markdown_report(results: list[dict], out_path: Path) -> None:
    lines = [
        "# Shramii Voice AI Agent — Observed Results for the 8 Official Test Cases",
        "",
        "Generated directly from end-to-end execution of `backend/agent.py` (LangGraph) against PostgreSQL and MongoDB via `scripts/run_8_test_cases.py`.",
        "",
        "| Case | Customer Behaviour | Intent | Booking Status | Human Escalated | Waitlist / Opt-Out | One-Line Reason |",
        "| :---: | :--- | :--- | :--- | :---: | :--- | :--- |",
    ]
    for r in results:
        extra = "—"
        if r.get("waitlist_promoted"):
            wp = r["waitlist_promoted"]
            extra = f"Promoted {wp['customer_name']} (#{wp['new_booking_id']})"
        elif r.get("opted_out"):
            extra = "opted_out = True"
        elif r.get("original_slot_preserved"):
            extra = f"Original slot kept; {r.get('offered_slots_count', 0)} alternatives"
        elif r.get("rag_citations"):
            extra = f"RAG: {', '.join(r['rag_citations'][:1])}"
        lines.append(
            f"| {r['case']} | {r['customer_behaviour']} | `{r['detected_intent']}` | `{r['booking_status_after']}` | `{r['human_escalated']}` | {extra} | {r['one_line_reason']} |"
        )

    lines.extend(["", "## Detailed Transcript & Output Per Case", ""])
    for r in results:
        lines.append(f"### Case {r['case']}: {r['customer_behaviour']}")
        lines.append(f"- **Booking ID:** `#{r['booking_id']}`")
        lines.append(f"- **Customer Input(s):** `{' -> '.join(r['turns'])}`")
        lines.append(f"- **Detected Intent:** `{r['detected_intent']}`")
        lines.append(f"- **Final Booking Status:** `{r['booking_status_after']}` | **Human Escalated:** `{r['human_escalated']}` | **Opted Out:** `{r['opted_out']}`")
        if r.get("rag_citations"):
            lines.append(f"- **RAG Citations:** {', '.join(r['rag_citations'])}")
        if r.get("waitlist_promoted"):
            lines.append(f"- **Waitlist Promotion:** {json.dumps(r['waitlist_promoted'])}")
        lines.append(f"- **One-Line Reason:** {r['one_line_reason']}")
        lines.append(f"- **Agent Reply:** {r['agent_reply']}")
        lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    res = run_all_8_official_cases()
    json_path = ROOT_DIR / "data" / "test_case_results.json"
    md_path = ROOT_DIR / "docs" / "TEST_CASE_RESULTS.md"
    json_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown_report(res, md_path)
    print(f"Wrote {len(res)} case results to {md_path} and {json_path}")
