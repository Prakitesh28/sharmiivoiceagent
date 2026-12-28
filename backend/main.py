from __future__ import annotations

import json
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError
from sqlalchemy import func, select, text

from backend.agent import get_langsmith_status, get_llm_status, send_call_turn, start_call_session
from backend.database import (
    IST,
    Booking,
    Call,
    Customer,
    Response,
    Session,
    Slot,
    Wait,
    describe,
    ensure_schema,
    get_mongo_escalated_cases,
    get_mongo_sessions,
    get_tomorrow_schedule_sql,
    mongo_client,
    retry_pending_syncs,
    seed,
    tomorrow,
)
from backend.rag import get_rag
from backend.tools import (
    cancel_appointment,
    confirm_appointment,
    escalate_to_human,
    get_available_slots,
    get_booking_details,
    reschedule_appointment,
    search_knowledge_base,
)

logging.basicConfig(
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)s}',
)
logger = logging.getLogger("shramii.api")

ROOT_DIR = Path(__file__).resolve().parent.parent
EVAL_REPORT_PATH = ROOT_DIR / ".local" / "eval_results.json"


def redact_secrets(value: str) -> str:
    """Redact API keys, passwords, and connection credentials from log/error strings."""
    patterns = [
        (r"AIza[0-9A-Za-z\-_]{20,}", "[REDACTED_GEMINI_KEY]"),
        (r"lsv2_[0-9A-Za-z\-_]{10,}", "[REDACTED_LANGSMITH_KEY]"),
        (r"postgresql(?:\+\w+)?://[^:@]+:[^@]+@", "postgresql://***:***@"),
    ]
    out = value
    for pat, repl in patterns:
        out = re.sub(pat, repl, out)
    return out


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema()
    seed()
    get_rag()
    retry_pending_syncs()
    yield


app = FastAPI(
    title="Shramii Voice AI Agent API",
    version="1.0.0",
    description="Multilingual LangGraph voice appointment confirmation & scheduling backend.",
    lifespan=lifespan,
)

allowed_origins = os.getenv(
    "CORS_ORIGINS",
    "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:4173,http://localhost:4173",
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


class StartCallRequest(BaseModel):
    booking_id: int = Field(gt=0)


class CallTurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class RagSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=400)
    top_k: int = Field(default=3, ge=1, le=8)


class DirectBookingActionRequest(BaseModel):
    action: str = Field(pattern="^(confirm|cancel|reschedule|escalate)$")
    new_slot_id: int | None = None
    reason: str = Field(default="Operator console update", max_length=240)
    version: int | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    pg_ok = False
    pg_error = None
    pending_syncs = 0
    try:
        with Session() as db:
            db.execute(text("SELECT 1"))
            pending_syncs = db.scalar(select(func.count(Call.id)).where(Call.dirty.is_(True))) or 0
        pg_ok = True
    except Exception as exc:
        pg_error = redact_secrets(str(exc))

    mongo_ok = False
    mongo_error = None
    try:
        mongo_client.admin.command("ping")
        mongo_ok = True
    except PyMongoError as exc:
        mongo_error = redact_secrets(str(exc))

    rag = get_rag()
    return {
        "status": "ok" if (pg_ok and mongo_ok) else "degraded",
        "postgres": {"connected": pg_ok, "error": pg_error},
        "mongodb": {"connected": mongo_ok, "error": mongo_error, "pending_outbox": pending_syncs},
        "rag": {"chunks": len(rag.chunks)},
        "llm": get_llm_status(),
        "langsmith": get_langsmith_status(),
        "tomorrow_date": tomorrow().isoformat(),
    }


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    with Session() as db:
        bookings = list(db.scalars(select(Booking)))
        customers = {c.id: c for c in db.scalars(select(Customer))}
        slots = {s.id: s for s in db.scalars(select(Slot))}
        wait_rows = list(db.scalars(select(Wait)))

        target = tomorrow()
        tomorrow_bookings = [
            b for b in bookings if slots.get(b.slot) and slots[b.slot].start.astimezone(IST).date() == target
        ]

        counts = {
            "total": len(bookings),
            "tomorrow_total": len(tomorrow_bookings),
            "pending": sum(1 for b in bookings if b.status == "PENDING"),
            "confirmed": sum(1 for b in bookings if b.status == "CONFIRMED"),
            "cancelled": sum(1 for b in bookings if b.status == "CANCELLED"),
            "rescheduled": sum(1 for b in bookings if b.status == "RESCHEDULED"),
            "escalated": sum(1 for b in bookings if b.human_escalated),
            "opted_out": sum(1 for c in customers.values() if c.opted_out),
            "waitlist_waiting": sum(1 for w in wait_rows if w.promoted is None),
            "waitlist_promoted": sum(1 for w in wait_rows if w.promoted is not None),
        }

        total_calls = db.scalar(select(func.count(Call.id))) or 0
        total_responses = db.scalar(select(func.count(Response.id))) or 0

    return {
        "metrics": counts,
        "call_stats": {"sessions": total_calls, "responses_logged": total_responses},
        "tomorrow_date": target.isoformat(),
    }


@app.get("/api/bookings")
def list_bookings(
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    escalated_only: bool = Query(default=False),
) -> dict[str, Any]:
    with Session() as db:
        rows = list(db.scalars(select(Booking).order_by(Booking.id.asc())))
        items = [describe(db, b) for b in rows]

    if status and status.upper() != "ALL":
        items = [i for i in items if i["status"] == status.upper()]
    if escalated_only:
        items = [i for i in items if i["human_escalated"]]
    if search and search.strip():
        q = search.strip().lower()
        items = [
            i
            for i in items
            if q in i["name"].lower()
            or q in i["service"].lower()
            or q in i["technician"].lower()
            or q in i["language"].lower()
            or q in str(i["id"])
        ]
    return {"bookings": items, "count": len(items)}


@app.get("/api/bookings/{booking_id}")
def get_booking(booking_id: int) -> dict[str, Any]:
    res = get_booking_details.invoke({"booking_id": booking_id})
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail=res.get("error", "Booking not found"))
    with Session() as db:
        latest_call = db.scalar(
            select(Call).where(Call.booking == booking_id).order_by(Call.created.desc())
        )
        res["latest_session"] = latest_call.state if latest_call else None
    return res


@app.post("/api/bookings/{booking_id}/action")
def booking_action(booking_id: int, req: DirectBookingActionRequest) -> dict[str, Any]:
    session_id = f"manual_op_{booking_id}"
    if req.action == "confirm":
        res = confirm_appointment.invoke(
            {"booking_id": booking_id, "session_id": session_id, "reason": req.reason, "expected_version": req.version}
        )
    elif req.action == "cancel":
        res = cancel_appointment.invoke(
            {"booking_id": booking_id, "session_id": session_id, "reason": req.reason, "expected_version": req.version}
        )
    elif req.action == "reschedule":
        if not req.new_slot_id:
            raise HTTPException(status_code=400, detail="new_slot_id is required for reschedule")
        res = reschedule_appointment.invoke(
            {
                "booking_id": booking_id,
                "new_slot_id": req.new_slot_id,
                "session_id": session_id,
                "reason": req.reason,
                "expected_version": req.version,
            }
        )
    else:
        res = escalate_to_human.invoke(
            {"booking_id": booking_id, "session_id": session_id, "reason": req.reason, "category": "operator_console"}
        )

    if not res.get("ok"):
        code = 409 if res.get("conflict") else 400
        raise HTTPException(status_code=code, detail=res.get("error", "Action failed"))
    return res


@app.get("/api/schedule/tomorrow")
def tomorrow_schedule() -> dict[str, Any]:
    return get_tomorrow_schedule_sql()


@app.get("/api/waitlist")
def list_waitlist() -> dict[str, Any]:
    with Session() as db:
        rows = list(db.scalars(select(Wait).order_by(Wait.id.asc())))
        items = []
        for w in rows:
            c = db.get(Customer, w.customer)
            items.append(
                {
                    "id": w.id,
                    "customer_id": w.customer,
                    "customer_name": c.name if c else "Unknown",
                    "language": c.language if c else "English",
                    "service": w.service,
                    "day": w.day.astimezone(IST).strftime("%Y-%m-%d") if w.day else None,
                    "promoted_booking_id": w.promoted,
                    "status": "PROMOTED" if w.promoted else "WAITING",
                }
            )
    return {"waitlist": items, "count": len(items)}


@app.get("/api/slots/available")
def available_slots(target_date: str | None = None, limit: int = 12) -> dict[str, Any]:
    return get_available_slots.invoke({"target_date": target_date, "limit": limit})


@app.post("/api/calls/start")
def api_start_call(req: StartCallRequest) -> dict[str, Any]:
    result = start_call_session(req.booking_id)
    if result.get("error_state") and not result.get("booking"):
        raise HTTPException(status_code=404, detail=result["error_state"])
    return result


@app.post("/api/calls/{session_id}/turn")
def api_call_turn(session_id: str, req: CallTurnRequest) -> dict[str, Any]:
    result = send_call_turn(session_id, req.message)
    if result.get("error_state") and "not found" in str(result.get("error_state")).lower():
        raise HTTPException(status_code=404, detail=result["error_state"])
    return result


@app.get("/api/calls/{session_id}")
def api_get_call(session_id: str) -> dict[str, Any]:
    with Session() as db:
        call = db.get(Call, session_id)
        if not call:
            raise HTTPException(status_code=404, detail=f"Call session '{session_id}' not found.")
        return dict(call.state or {})


@app.post("/api/rag/search")
def api_rag_search(req: RagSearchRequest) -> dict[str, Any]:
    return search_knowledge_base.invoke({"query": req.query, "top_k": req.top_k})


@app.get("/api/observability")
def api_observability() -> dict[str, Any]:
    sessions = get_mongo_sessions(limit=25)
    escalated = get_mongo_escalated_cases()
    with Session() as db:
        responses = list(db.scalars(select(Response).order_by(Response.id.desc()).limit(25)))
        recent_responses = [
            {
                "id": r.id,
                "session_id": r.session,
                "turn": r.turn,
                "message": r.message,
                "intent": r.intent,
                "reason": r.reason,
                "created": r.created.astimezone(IST).isoformat() if r.created else None,
            }
            for r in responses
        ]
        pending_outbox = db.scalar(select(func.count(Call.id)).where(Call.dirty.is_(True))) or 0

    eval_summary = None
    if EVAL_REPORT_PATH.exists():
        try:
            eval_summary = json.loads(EVAL_REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            eval_summary = None

    return {
        "langsmith": get_langsmith_status(),
        "llm": get_llm_status(),
        "mongo_sessions": sessions,
        "mongo_escalated_query": escalated,
        "recent_call_responses": recent_responses,
        "pending_outbox_count": pending_outbox,
        "evaluation": eval_summary,
    }


@app.post("/api/evaluations/run")
def api_run_evaluations() -> dict[str, Any]:
    from scripts.evaluate import run_evaluation_suite

    report = run_evaluation_suite()
    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


@app.post("/api/admin/reset")
def api_reset_demo() -> dict[str, Any]:
    seed(reset=True)
    return {"ok": True, "message": "Demo PostgreSQL and MongoDB data reset to clean seed state."}


DIST_DIR = ROOT_DIR / "frontend" / "dist"
if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="frontend")
