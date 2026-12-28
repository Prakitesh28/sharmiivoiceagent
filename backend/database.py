import contextlib
import logging
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    func,
    select,
    text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

IST = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger("shramii.database")


def now() -> datetime:
    """Return current timezone-aware timestamp in Asia/Kolkata."""
    return datetime.now(IST)


def tomorrow():
    """Return tomorrow's date in Asia/Kolkata."""
    return now().date() + timedelta(days=1)


DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@127.0.0.1:55432/postgres",
)
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://127.0.0.1:57017")
MONGO_DB = os.environ.get("MONGO_DB", "shramii")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_timeout=5,
    connect_args={
        "connect_timeout": 5,
        "options": "-c lock_timeout=4000 -c statement_timeout=15000",
    },
)
Session = sessionmaker(engine, expire_on_commit=False)

mongo_client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=2500, timeoutMS=3000)
mongo_db = mongo_client[MONGO_DB]
mongo = mongo_db.sessions

Base = declarative_base()


def pk():
    return Column(Integer, primary_key=True)


def fk(table: str):
    return Column(Integer, ForeignKey(f"{table}.id"), nullable=False)


def stamp():
    return Column(DateTime(timezone=True), default=now, nullable=False)


class Customer(Base):
    __tablename__ = "customers"
    id = pk()
    name = Column(String, nullable=False)
    language = Column(String, nullable=False)
    opted_out = Column(Boolean, default=False, nullable=False)


class Technician(Base):
    __tablename__ = "technicians"
    id = pk()
    name = Column(String, unique=True, nullable=False)


class Slot(Base):
    __tablename__ = "technician_availability"
    id = pk()
    technician = fk("technicians")
    start = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("technician", "start"),)


class Booking(Base):
    __tablename__ = "bookings"
    id = pk()
    customer = fk("customers")
    slot = fk("technician_availability")
    service = Column(String, nullable=False)
    status = Column(String, nullable=False, default="PENDING")
    version = Column(Integer, nullable=False, default=0)
    human_escalated = Column(Boolean, nullable=False, default=False)
    escalation_reason = Column(String, nullable=True)
    appliance_problem = Column(String, nullable=True)
    address_landmark = Column(String, nullable=True)
    preferred_time_slot = Column(String, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now, nullable=True)


Index(
    "one_active_visit",
    Booking.slot,
    unique=True,
    postgresql_where=Booking.status != "CANCELLED",
)


class Wait(Base):
    __tablename__ = "waitlist"
    id = pk()
    customer = fk("customers")
    service = Column(String)
    day = Column(DateTime(timezone=True))
    promoted = Column(Integer, ForeignKey("bookings.id"), unique=True)
    __table_args__ = (UniqueConstraint("customer", "day"),)


class Call(Base):
    __tablename__ = "calls"
    id = Column(String, primary_key=True)
    booking = fk("bookings")
    rev = Column(Integer, nullable=False, default=0)
    state = Column(JSON, nullable=False, default=dict)
    dirty = Column(Boolean, default=True)
    created = stamp()


class Response(Base):
    __tablename__ = "call_responses"
    id = pk()
    session = Column(String, ForeignKey("calls.id"), nullable=False)
    turn = Column(Integer)
    message = Column(String)
    intent = Column(String)
    reason = Column(String)
    created = stamp()
    __table_args__ = (UniqueConstraint("session", "turn"),)


class History(Base):
    __tablename__ = "booking_status_history"
    id = pk()
    booking = fk("bookings")
    session = Column(String, ForeignKey("calls.id"), nullable=True)
    status = Column(String, nullable=False)
    old_slot = fk("technician_availability")
    new_slot = fk("technician_availability")
    created = stamp()


def ensure_schema() -> None:
    """Create missing tables and apply idempotent column/constraint updates."""
    Base.metadata.create_all(engine)
    statements = [
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS human_escalated BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS escalation_reason VARCHAR",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS appliance_problem VARCHAR",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS address_landmark VARCHAR",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS preferred_time_slot VARCHAR",
        "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
        "ALTER TABLE booking_status_history DROP CONSTRAINT IF EXISTS booking_status_history_session_key",
    ]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def describe(db, b: Booking) -> dict:
    """Return enriched dictionary view for a booking row."""
    c = db.get(Customer, b.customer)
    s = db.get(Slot, b.slot)
    t = db.get(Technician, s.technician)
    return {
        "id": b.id,
        "customer_id": c.id,
        "name": c.name,
        "language": c.language,
        "opted_out": c.opted_out,
        "service": b.service,
        "status": b.status,
        "version": b.version,
        "slot": b.slot,
        "start": s.start.astimezone(IST).isoformat(),
        "date": s.start.astimezone(IST).strftime("%Y-%m-%d"),
        "time_label": s.start.astimezone(IST).strftime("%I:%M %p").lstrip("0"),
        "technician": t.name,
        "technician_id": t.id,
        "human_escalated": bool(b.human_escalated),
        "escalation_reason": b.escalation_reason,
        "appliance_problem": b.appliance_problem,
        "address_landmark": b.address_landmark,
        "preferred_time_slot": b.preferred_time_slot,
        "updated_at": b.updated_at.astimezone(IST).isoformat() if b.updated_at else None,
    }


def sync(session_id: str) -> bool:
    """Persist dirty call state from PostgreSQL outbox to MongoDB."""
    with Session.begin() as db:
        call = db.get(Call, session_id, with_for_update=True)
        if not call:
            return False
        if not call.dirty:
            return True
        doc = {
            "_id": call.id,
            "session_id": call.id,
            "booking_id": call.booking,
            "rev": call.rev,
            "created": call.created.isoformat() if call.created else now().isoformat(),
            **(call.state or {}),
        }
        try:
            mongo.replace_one({"_id": call.id}, doc, upsert=True)
        except PyMongoError as exc:
            logger.warning('{"event":"mongo_pending","session_id":"%s","error":"%s"}', session_id, str(exc))
            return False
        call.dirty = False
        return True


def retry_pending_syncs() -> int:
    """Retry any Call rows whose MongoDB document is still pending."""
    synced = 0
    with Session() as db:
        pending_ids = list(db.scalars(select(Call.id).where(Call.dirty.is_(True))))
    for sid in pending_ids:
        if sync(sid):
            synced += 1
    return synced


TOMORROW_SCHEDULE_SQL = """
SELECT
    t.name AS technician,
    ta.id AS slot_id,
    TO_CHAR(ta.start AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM-DD HH24:MI') AS slot_time_ist,
    b.id AS booking_id,
    c.name AS customer_name,
    c.language AS preferred_language,
    b.service AS service_type,
    COALESCE(b.status, 'AVAILABLE') AS slot_status,
    COALESCE(b.human_escalated, FALSE) AS human_escalated,
    c.opted_out AS opted_out
FROM technician_availability ta
JOIN technicians t ON t.id = ta.technician
LEFT JOIN bookings b ON b.slot = ta.id AND b.status != 'CANCELLED'
LEFT JOIN customers c ON c.id = b.customer
WHERE (ta.start AT TIME ZONE 'Asia/Kolkata')::date = :target_date
ORDER BY t.name, ta.start;
""".strip()


def get_tomorrow_schedule_sql() -> dict:
    """Execute SQL query listing tomorrow's technician schedule."""
    target = tomorrow()
    with engine.connect() as conn:
        rows = conn.execute(text(TOMORROW_SCHEDULE_SQL), {"target_date": target}).mappings().all()
    return {
        "target_date": target.isoformat(),
        "sql": TOMORROW_SCHEDULE_SQL,
        "rows": [dict(r) for r in rows],
    }


def get_mongo_escalated_cases() -> dict:
    """Run MongoDB query finding sessions escalated to a human agent."""
    query = {"human_escalated": True}
    try:
        docs = list(mongo.find(query).sort("created", -1).limit(50))
        return {"connected": True, "query": query, "count": len(docs), "documents": docs}
    except PyMongoError as exc:
        return {"connected": False, "query": query, "count": 0, "documents": [], "error": str(exc)}


def get_mongo_sessions(limit: int = 30) -> dict:
    """Return recent MongoDB call session documents."""
    try:
        docs = list(mongo.find({}).sort("created", -1).limit(limit))
        return {"connected": True, "count": len(docs), "documents": docs}
    except PyMongoError as exc:
        return {"connected": False, "count": 0, "documents": [], "error": str(exc)}


def seed(reset: bool = False) -> None:
    """Ensure schema and seed 10 tomorrow visits, 2 day+2 visits, 3 techs, and 4 waitlisted customers."""
    ensure_schema()
    with Session.begin() as db:
        db.execute(select(func.pg_advisory_xact_lock(71642)))
        if reset:
            db.execute(
                text(
                    "TRUNCATE TABLE booking_status_history, call_responses, calls, waitlist, bookings, technician_availability, technicians, customers RESTART IDENTITY CASCADE"
                )
            )
            with contextlib.suppress(PyMongoError):
                mongo.delete_many({})
        elif db.scalar(select(Booking.id)):
            return

        techs = [Technician(name=n) for n in ("Ravi Kumar", "Neha Singh", "Arjun Das")]
        db.add_all(techs)
        db.flush()

        base = now().replace(hour=0, minute=0, second=0, microsecond=0)
        slots = []
        for d in range(1, 9):
            for h in (10, 12, 14, 16, 18):
                for t in techs:
                    slots.append(Slot(technician=t.id, start=base + timedelta(days=d, hours=h)))
        db.add_all(slots)
        db.flush()

        names = (
            "Aarav Sharma",
            "Priya Verma",
            "Kabir Mehta",
            "Diya Roy",
            "Aditya Bose",
            "Sneha Rao",
            "Ananya Joshi",
            "Vikram Shah",
            "Meera Patel",
            "Rohan Gupta",
            "Isha Jain",
            "Kunal Sen",
            "Tara Nair",
            "Dev Soni",
            "Anil Paul",
            "Zoya Khan",
        )
        for i, name in enumerate(names):
            c = Customer(name=name, language=["English", "Hindi", "Hinglish"][i % 3])
            db.add(c)
            db.flush()
            service = ["AC repair", "Washing machine", "Refrigerator", "Microwave", "Dishwasher"][i % 5]
            if 10 <= i < 14:
                db.add(Wait(customer=c.id, service=service, day=base + timedelta(days=1)))
            else:
                slot = [9, 0, 1, 2, 3, 4, 5, 6, 7, 8, 15, 16][i if i < 10 else i - 4]
                db.add(
                    Booking(
                        customer=c.id,
                        service=service,
                        slot=slots[slot].id,
                        status={7: "CONFIRMED", 8: "CONFIRMED", 14: "RESCHEDULED", 15: "CANCELLED"}.get(
                            i, "PENDING"
                        ),
                    )
                )


if __name__ == "__main__":
    seed()
