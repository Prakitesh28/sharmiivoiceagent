from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import (
    IST,
    Booking,
    Call,
    Customer,
    History,
    Response,
    Session,
    Slot,
    Technician,
    Wait,
    describe,
    now,
    sync,
    tomorrow,
)
from backend.rag import get_rag

logger = logging.getLogger("shramii.tools")


def _parse_date(target_date: str | None):
    if not target_date or target_date.lower() == "tomorrow":
        return tomorrow()
    if target_date.lower() in ("day_after_tomorrow", "parso"):
        return tomorrow() + timedelta(days=1)
    try:
        return datetime.fromisoformat(target_date[:10]).date()
    except ValueError:
        return tomorrow()


def _promote_waitlist_in_tx(db, freed_slot: Slot, service_hint: str | None = None) -> dict[str, Any] | None:
    """Promote next eligible waitlisted customer into a freed slot inside the caller's transaction."""
    slot_day = freed_slot.start.astimezone(IST).date()
    wait_rows = list(
        db.scalars(
            select(Wait)
            .where(Wait.promoted.is_(None))
            .order_by(Wait.id.asc())
            .with_for_update()
        )
    )
    chosen: Wait | None = None
    # Prefer matching day + service, then matching day.
    for w in wait_rows:
        if w.day and w.day.astimezone(IST).date() == slot_day and service_hint and w.service == service_hint:
            chosen = w
            break
    if chosen is None:
        for w in wait_rows:
            if w.day and w.day.astimezone(IST).date() == slot_day:
                chosen = w
                break
    if chosen is None:
        return None

    customer = db.get(Customer, chosen.customer)
    if not customer or customer.opted_out:
        return None

    promoted_booking = Booking(
        customer=chosen.customer,
        slot=freed_slot.id,
        service=chosen.service or service_hint or "Appliance repair",
        status="PENDING",
        version=0,
        updated_at=now(),
    )
    db.add(promoted_booking)
    db.flush()
    chosen.promoted = promoted_booking.id
    tech = db.get(Technician, freed_slot.technician)
    slot_label = freed_slot.start.astimezone(IST).strftime("%Y-%m-%d %I:%M %p")
    return {
        "waitlist_id": chosen.id,
        "new_booking_id": promoted_booking.id,
        "customer_id": customer.id,
        "customer_name": customer.name,
        "service": promoted_booking.service,
        "slot_id": freed_slot.id,
        "slot_label": slot_label,
        "technician": tech.name if tech else "Technician",
    }


@tool
def get_booking_details(booking_id: int) -> dict[str, Any]:
    """Retrieve a booking, customer profile, technician, slot, and status history from PostgreSQL."""
    if not isinstance(booking_id, int) or booking_id <= 0:
        return {"ok": False, "error": "Invalid booking_id: must be a positive integer."}
    try:
        with Session() as db:
            b = db.get(Booking, booking_id)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            history_rows = list(
                db.scalars(
                    select(History)
                    .where(History.booking == booking_id)
                    .order_by(History.id.desc())
                    .limit(10)
                )
            )
            history = [
                {
                    "id": h.id,
                    "session_id": h.session,
                    "status": h.status,
                    "old_slot": h.old_slot,
                    "new_slot": h.new_slot,
                    "created": h.created.astimezone(IST).isoformat() if h.created else None,
                }
                for h in history_rows
            ]
            return {"ok": True, "booking": describe(db, b), "history": history}
    except SQLAlchemyError as exc:
        logger.exception("Database error in get_booking_details")
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def verify_customer_details(
    booking_id: int,
    appliance_problem: str | None = None,
    address_landmark: str | None = None,
    preferred_time_slot: str | None = None,
) -> dict[str, Any]:
    """Store verified repair details on the booking and return any missing required fields."""
    if booking_id <= 0:
        return {"ok": False, "error": "Invalid booking_id."}
    try:
        with Session.begin() as db:
            b = db.get(Booking, booking_id, with_for_update=True)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            if appliance_problem and appliance_problem.strip():
                b.appliance_problem = appliance_problem.strip()[:240]
            if address_landmark and address_landmark.strip():
                b.address_landmark = address_landmark.strip()[:240]
            if preferred_time_slot and preferred_time_slot.strip():
                b.preferred_time_slot = preferred_time_slot.strip()[:120]
            b.updated_at = now()

            missing = []
            if not b.appliance_problem:
                missing.append("appliance_problem")
            if not b.address_landmark:
                missing.append("address_landmark")
            if not b.preferred_time_slot:
                missing.append("preferred_time_slot")

            return {
                "ok": True,
                "booking_id": b.id,
                "collected": {
                    "appliance_problem": b.appliance_problem,
                    "address_landmark": b.address_landmark,
                    "preferred_time_slot": b.preferred_time_slot,
                },
                "missing_fields": missing,
                "complete": len(missing) == 0,
            }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def check_technician_availability(
    target_date: str | None = None,
    time_hour: int | None = None,
    technician_name: str | None = None,
) -> dict[str, Any]:
    """Check whether technician slots are available or already booked for a given date/hour."""
    day = _parse_date(target_date)
    try:
        with Session() as db:
            slots = list(db.scalars(select(Slot).order_by(Slot.start.asc(), Slot.id.asc())))
            active_slot_ids = set(
                db.scalars(select(Booking.slot).where(Booking.status != "CANCELLED"))
            )
            tech_map = {t.id: t.name for t in db.scalars(select(Technician))}

            matching_open = []
            matching_full = []
            for s in slots:
                local_dt = s.start.astimezone(IST)
                if local_dt.date() != day:
                    continue
                if time_hour is not None and local_dt.hour != time_hour:
                    continue
                t_name = tech_map.get(s.technician, "Technician")
                if technician_name and technician_name.lower() not in t_name.lower():
                    continue
                entry = {
                    "slot_id": s.id,
                    "technician": t_name,
                    "date": local_dt.strftime("%Y-%m-%d"),
                    "hour": local_dt.hour,
                    "time_label": local_dt.strftime("%I:%M %p").lstrip("0"),
                    "start": local_dt.isoformat(),
                    "available": s.id not in active_slot_ids,
                }
                if entry["available"]:
                    matching_open.append(entry)
                else:
                    matching_full.append(entry)

            return {
                "ok": True,
                "date": day.isoformat(),
                "requested_hour": time_hour,
                "is_available": len(matching_open) > 0,
                "available_slots": matching_open,
                "occupied_slots": matching_full,
            }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def get_available_slots(target_date: str | None = None, limit: int = 8) -> dict[str, Any]:
    """List open technician slots starting from target_date (defaults to tomorrow)."""
    start_day = _parse_date(target_date)
    try:
        with Session() as db:
            slots = list(db.scalars(select(Slot).order_by(Slot.start.asc(), Slot.id.asc())))
            active_slot_ids = set(
                db.scalars(select(Booking.slot).where(Booking.status != "CANCELLED"))
            )
            tech_map = {t.id: t.name for t in db.scalars(select(Technician))}
            open_slots = []
            for s in slots:
                local_dt = s.start.astimezone(IST)
                if local_dt.date() < start_day:
                    continue
                if s.id in active_slot_ids:
                    continue
                open_slots.append(
                    {
                        "slot_id": s.id,
                        "technician": tech_map.get(s.technician, "Technician"),
                        "date": local_dt.strftime("%Y-%m-%d"),
                        "hour": local_dt.hour,
                        "time_label": local_dt.strftime("%I:%M %p").lstrip("0"),
                        "start": local_dt.isoformat(),
                    }
                )
                if len(open_slots) >= limit:
                    break
            return {"ok": True, "slots": open_slots, "count": len(open_slots)}
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def confirm_appointment(
    booking_id: int,
    session_id: str,
    reason: str,
    expected_version: int | None = None,
) -> dict[str, Any]:
    """Confirm a customer's scheduled booking inside an atomic PostgreSQL transaction."""
    if booking_id <= 0:
        return {"ok": False, "error": "Invalid booking_id."}
    try:
        with Session.begin() as db:
            b = db.get(Booking, booking_id, with_for_update=True)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            if expected_version is not None and b.version != expected_version:
                return {
                    "ok": False,
                    "conflict": True,
                    "error": f"Version conflict: expected {expected_version}, current {b.version}.",
                }
            if b.status == "CANCELLED":
                return {
                    "ok": False,
                    "error": "Cannot confirm an already cancelled booking without selecting an open slot.",
                }
            if b.status == "CONFIRMED":
                return {
                    "ok": True,
                    "already_confirmed": True,
                    "booking": describe(db, b),
                    "reason": "Booking was already confirmed; duplicate mutation skipped.",
                }
            b.status = "CONFIRMED"
            b.version += 1
            b.updated_at = now()
            if db.get(Call, session_id):
                db.add(
                    History(
                        booking=b.id,
                        session=session_id,
                        status="CONFIRMED",
                        old_slot=b.slot,
                        new_slot=b.slot,
                    )
                )
            return {
                "ok": True,
                "already_confirmed": False,
                "booking": describe(db, b),
                "reason": reason,
            }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def notify_waitlisted_customer_simulation(
    waitlist_id: int,
    new_booking_id: int,
    customer_name: str,
    slot_label: str,
) -> dict[str, Any]:
    """Simulate notifying a promoted waitlisted customer without placing any real phone call."""
    return {
        "ok": True,
        "simulated": True,
        "waitlist_id": waitlist_id,
        "new_booking_id": new_booking_id,
        "customer_name": customer_name,
        "slot_label": slot_label,
        "message": f"[SIMULATED SMS/CALL] Slot opened at {slot_label} for {customer_name} (Booking #{new_booking_id}).",
    }


@tool
def cancel_appointment(
    booking_id: int,
    session_id: str,
    reason: str,
    promote_waitlist: bool = True,
    expected_version: int | None = None,
) -> dict[str, Any]:
    """Cancel a booking atomically and promote an eligible waitlisted customer into the freed slot."""
    if booking_id <= 0:
        return {"ok": False, "error": "Invalid booking_id."}
    try:
        with Session.begin() as db:
            b = db.get(Booking, booking_id, with_for_update=True)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            if expected_version is not None and b.version != expected_version:
                return {
                    "ok": False,
                    "conflict": True,
                    "error": f"Version conflict: expected {expected_version}, current {b.version}.",
                }
            if b.status == "CANCELLED":
                return {
                    "ok": True,
                    "already_cancelled": True,
                    "booking": describe(db, b),
                    "promoted_waitlist": None,
                    "reason": "Booking was already cancelled; duplicate mutation prevented.",
                }

            freed_slot = db.get(Slot, b.slot)
            service_hint = b.service
            b.status = "CANCELLED"
            b.version += 1
            b.updated_at = now()
            if db.get(Call, session_id):
                db.add(
                    History(
                        booking=b.id,
                        session=session_id,
                        status="CANCELLED",
                        old_slot=b.slot,
                        new_slot=b.slot,
                    )
                )

            promoted = None
            notification = None
            if promote_waitlist and freed_slot is not None:
                promoted = _promote_waitlist_in_tx(db, freed_slot, service_hint=service_hint)
                if promoted:
                    notification = notify_waitlisted_customer_simulation.invoke(
                        {
                            "waitlist_id": promoted["waitlist_id"],
                            "new_booking_id": promoted["new_booking_id"],
                            "customer_name": promoted["customer_name"],
                            "slot_label": promoted["slot_label"],
                        }
                    )

            return {
                "ok": True,
                "already_cancelled": False,
                "booking": describe(db, b),
                "promoted_waitlist": promoted,
                "waitlist_notification": notification,
                "reason": reason,
            }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def reschedule_appointment(
    booking_id: int,
    new_slot_id: int,
    session_id: str,
    reason: str,
    promote_waitlist: bool = True,
    expected_version: int | None = None,
) -> dict[str, Any]:
    """Atomically reschedule a booking to new_slot_id; preserves original booking on slot conflict."""
    if booking_id <= 0 or new_slot_id <= 0:
        return {"ok": False, "error": "Invalid booking_id or new_slot_id."}
    try:
        with Session.begin() as db:
            b = db.get(Booking, booking_id, with_for_update=True)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            if expected_version is not None and b.version != expected_version:
                return {
                    "ok": False,
                    "conflict": True,
                    "error": f"Version conflict: expected {expected_version}, current {b.version}.",
                }
            target_slot = db.get(Slot, new_slot_id, with_for_update=True)
            if not target_slot:
                return {"ok": False, "error": f"Target slot #{new_slot_id} does not exist."}

            if b.slot == new_slot_id and b.status == "RESCHEDULED":
                return {
                    "ok": True,
                    "already_rescheduled": True,
                    "booking": describe(db, b),
                    "promoted_waitlist": None,
                }

            conflict = db.scalar(
                select(Booking).where(
                    Booking.slot == new_slot_id,
                    Booking.status != "CANCELLED",
                    Booking.id != b.id,
                )
            )
            if conflict is not None:
                return {
                    "ok": False,
                    "conflict": True,
                    "error": f"Slot #{new_slot_id} is already occupied; original booking #{b.id} preserved.",
                    "booking": describe(db, b),
                }

            old_slot_id = b.slot
            old_slot = db.get(Slot, old_slot_id)
            service_hint = b.service
            b.slot = new_slot_id
            b.status = "RESCHEDULED"
            b.preferred_time_slot = target_slot.start.astimezone(IST).strftime("%I:%M %p").lstrip("0")
            b.version += 1
            b.updated_at = now()
            db.flush()

            if db.get(Call, session_id):
                db.add(
                    History(
                        booking=b.id,
                        session=session_id,
                        status="RESCHEDULED",
                        old_slot=old_slot_id,
                        new_slot=new_slot_id,
                    )
                )

            promoted = None
            notification = None
            if promote_waitlist and old_slot is not None and old_slot_id != new_slot_id:
                promoted = _promote_waitlist_in_tx(db, old_slot, service_hint=service_hint)
                if promoted:
                    notification = notify_waitlisted_customer_simulation.invoke(
                        {
                            "waitlist_id": promoted["waitlist_id"],
                            "new_booking_id": promoted["new_booking_id"],
                            "customer_name": promoted["customer_name"],
                            "slot_label": promoted["slot_label"],
                        }
                    )

            return {
                "ok": True,
                "already_rescheduled": False,
                "booking": describe(db, b),
                "promoted_waitlist": promoted,
                "waitlist_notification": notification,
                "reason": reason,
            }
    except IntegrityError:
        return {
            "ok": False,
            "conflict": True,
            "error": "Slot lock constraint prevented double-booking; original booking preserved.",
        }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def search_knowledge_base(query: str, top_k: int = 3) -> dict[str, Any]:
    """Search Shramii repair policies, FAQ, and safety guidelines with citations."""
    rag = get_rag()
    return rag.retrieve(query, top_k=top_k)


@tool
def escalate_to_human(
    booking_id: int,
    session_id: str,
    reason: str,
    category: str = "general",
) -> dict[str, Any]:
    """Flag a booking for human agent handoff without inventing unsupported actions."""
    if booking_id <= 0:
        return {"ok": False, "error": "Invalid booking_id."}
    try:
        with Session.begin() as db:
            b = db.get(Booking, booking_id, with_for_update=True)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            b.human_escalated = True
            b.escalation_reason = reason[:300]
            b.version += 1
            b.updated_at = now()
            return {
                "ok": True,
                "human_escalated": True,
                "category": category,
                "reason": reason,
                "booking": describe(db, b),
            }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def opt_out_customer(booking_id: int, session_id: str, reason: str) -> dict[str, Any]:
    """Mark customer as opted_out (Do Not Call) and escalate/log for coordination."""
    if booking_id <= 0:
        return {"ok": False, "error": "Invalid booking_id."}
    try:
        with Session.begin() as db:
            b = db.get(Booking, booking_id, with_for_update=True)
            if not b:
                return {"ok": False, "error": f"Booking #{booking_id} was not found."}
            c = db.get(Customer, b.customer, with_for_update=True)
            c.opted_out = True
            b.human_escalated = True
            b.escalation_reason = f"Customer DND opt-out: {reason[:240]}"
            b.version += 1
            b.updated_at = now()
            return {
                "ok": True,
                "opted_out": True,
                "reason": reason,
                "booking": describe(db, b),
            }
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


@tool
def save_conversation(
    session_id: str,
    booking_id: int,
    state_payload: dict[str, Any],
    turn: int | None = None,
    customer_message: str | None = None,
    intent: str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """Save call state and turn response to PostgreSQL and sync transcript/decisions to MongoDB."""
    try:
        with Session.begin() as db:
            call = db.get(Call, session_id, with_for_update=True)
            if not call:
                call = Call(
                    id=session_id,
                    booking=booking_id,
                    rev=1,
                    state=state_payload,
                    dirty=True,
                )
                db.add(call)
            else:
                call.rev += 1
                call.state = state_payload
                call.dirty = True

            if turn is not None and customer_message is not None:
                existing_resp = db.scalar(
                    select(Response).where(Response.session == session_id, Response.turn == turn)
                )
                if not existing_resp:
                    db.add(
                        Response(
                            session=session_id,
                            turn=turn,
                            message=customer_message[:500],
                            intent=intent,
                            reason=reason[:300] if reason else None,
                        )
                    )
        mongo_synced = sync(session_id)
        return {"ok": True, "session_id": session_id, "mongo_synced": mongo_synced}
    except SQLAlchemyError as exc:
        return {"ok": False, "error": f"Database error: {exc}"}


ALL_TOOLS = [
    get_booking_details,
    verify_customer_details,
    check_technician_availability,
    get_available_slots,
    confirm_appointment,
    cancel_appointment,
    reschedule_appointment,
    search_knowledge_base,
    notify_waitlisted_customer_simulation,
    escalate_to_human,
    opt_out_customer,
    save_conversation,
]
