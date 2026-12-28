import React, { useState } from "react";
import { CalendarClock, PhoneCall, Search, Users } from "lucide-react";
import { api } from "../api";
import type { BookingItem, ScheduleSqlResponse, WaitlistItem } from "../types";

interface Props {
  bookings: BookingItem[];
  schedule: ScheduleSqlResponse | null;
  waitlist: WaitlistItem[];
  onRefresh: () => void;
  onStartCallForBooking: (bookingId: number) => void;
}

const POSTGRES_SCHEMA_DDL = `customers(id PK, name, language, opted_out)
technicians(id PK, name UNIQUE)
technician_availability(id PK, technician FK->technicians, start TIMESTAMPTZ, UNIQUE(technician, start))
bookings(id PK, customer FK->customers, slot FK->technician_availability, service, status, version,
         human_escalated, escalation_reason, appliance_problem, address_landmark, preferred_time_slot)
  -- Partial unique index: one_active_visit ON bookings(slot) WHERE status != 'CANCELLED'
waitlist(id PK, customer FK->customers, service, day, promoted FK->bookings UNIQUE)
calls(id PK, booking FK->bookings, rev, state JSON, dirty BOOL)
call_responses(id PK, session FK->calls, turn, message, intent, reason, UNIQUE(session, turn))
booking_status_history(id PK, booking FK->bookings, session FK->calls, status, old_slot, new_slot)`;

export const ScheduleBookingsTab: React.FC<Props> = ({
  bookings,
  schedule,
  waitlist,
  onRefresh,
  onStartCallForBooking,
}) => {
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [selectedDetail, setSelectedDetail] = useState<{
    booking: BookingItem;
    history: Array<Record<string, unknown>>;
  } | null>(null);
  const [showSql, setShowSql] = useState(false);
  const [showSchema, setShowSchema] = useState(false);

  const filtered = bookings.filter((b) => {
    if (statusFilter === "ESCALATED") {
      if (!b.human_escalated) return false;
    } else if (statusFilter !== "ALL" && b.status !== statusFilter) {
      return false;
    }
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      b.name.toLowerCase().includes(q) ||
      b.service.toLowerCase().includes(q) ||
      b.technician.toLowerCase().includes(q) ||
      b.language.toLowerCase().includes(q) ||
      String(b.id).includes(q)
    );
  });

  const handleInspectBooking = async (id: number) => {
    try {
      const detail = await api.bookingDetail(id);
      setSelectedDetail({ booking: detail.booking, history: detail.history });
    } catch {
      // ignore transient error
    }
  };

  const handleQuickAction = async (id: number, action: "confirm" | "cancel" | "escalate", version: number) => {
    await api.bookingAction(id, action, version);
    await handleInspectBooking(id);
    onRefresh();
  };

  return (
    <div className="section-stack">
      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              <CalendarClock size={16} /> Tomorrow&apos;s Technician Schedule ({schedule?.target_date || "..."})
            </h2>
            <div className="control-row">
              <button className="btn btn-sm" onClick={() => setShowSchema((s) => !s)}>
                {showSchema ? "Hide Table Schema" : "Show Table Schema"}
              </button>
              <button className="btn btn-sm" onClick={() => setShowSql((s) => !s)}>
                {showSql ? "Hide SQL Query" : "Show PostgreSQL Query"}
              </button>
            </div>
          </div>
          {showSchema && (
            <pre className="code-block" style={{ marginBottom: 12 }}>
              {POSTGRES_SCHEMA_DDL}
            </pre>
          )}
          {showSql && schedule?.sql && (
            <pre className="code-block" style={{ marginBottom: 12 }}>
              {schedule.sql}
            </pre>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Technician</th>
                  <th>Slot (IST)</th>
                  <th>Customer</th>
                  <th>Service</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {(schedule?.rows || []).map((row) => (
                  <tr key={row.slot_id}>
                    <td>{row.technician}</td>
                    <td>{row.slot_time_ist.slice(11)}</td>
                    <td>{row.customer_name || <span style={{ color: "var(--ink-subtle)" }}>Open slot</span>}</td>
                    <td>{row.service_type || "—"}</td>
                    <td>
                      <span
                        className={`status-badge ${
                          row.slot_status === "AVAILABLE" ? "pill-ok" : `status-${row.slot_status}`
                        }`}
                      >
                        {row.slot_status}
                      </span>
                      {row.human_escalated && (
                        <span className="pill pill-warn" style={{ marginLeft: 6 }}>
                          Escalated
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              <Users size={16} /> Waiting List ({waitlist.length})
            </h2>
            <span className="pill">Auto-promoted on cancellation</span>
          </div>
          <div className="table-wrap" style={{ marginBottom: 14 }}>
            <table>
              <thead>
                <tr>
                  <th>Customer</th>
                  <th>Language</th>
                  <th>Service</th>
                  <th>Target Day</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {waitlist.map((w) => (
                  <tr key={w.id}>
                    <td>{w.customer_name}</td>
                    <td>{w.language}</td>
                    <td>{w.service}</td>
                    <td>{w.day}</td>
                    <td>
                      <span className={`pill ${w.status === "PROMOTED" ? "pill-ok" : "pill-info"}`}>
                        {w.status}
                        {w.promoted_booking_id ? ` (#${w.promoted_booking_id})` : ""}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selectedDetail && (
            <div className="panel" style={{ background: "#fafbfc" }}>
              <div className="panel-header">
                <h3 className="panel-title">
                  Booking #{selectedDetail.booking.id} — {selectedDetail.booking.name}
                </h3>
                <div className="control-row">
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => onStartCallForBooking(selectedDetail.booking.id)}
                  >
                    <PhoneCall size={13} /> Call
                  </button>
                  <button
                    className="btn btn-sm"
                    onClick={() =>
                      handleQuickAction(selectedDetail.booking.id, "confirm", selectedDetail.booking.version)
                    }
                  >
                    Confirm
                  </button>
                  <button
                    className="btn btn-sm btn-danger"
                    onClick={() =>
                      handleQuickAction(selectedDetail.booking.id, "cancel", selectedDetail.booking.version)
                    }
                  >
                    Cancel
                  </button>
                </div>
              </div>
              <div className="kv-grid" style={{ marginBottom: 10 }}>
                <div className="kv-box">
                  <div className="label">Appliance Problem</div>
                  <div className="val">{selectedDetail.booking.appliance_problem || "Not collected yet"}</div>
                </div>
                <div className="kv-box">
                  <div className="label">Address Landmark</div>
                  <div className="val">{selectedDetail.booking.address_landmark || "Not collected yet"}</div>
                </div>
                <div className="kv-box">
                  <div className="label">Escalation Status</div>
                  <div className="val">
                    {selectedDetail.booking.human_escalated
                      ? selectedDetail.booking.escalation_reason || "Escalated"
                      : "None"}
                  </div>
                </div>
                <div className="kv-box">
                  <div className="label">DND / Opted Out</div>
                  <div className="val">{selectedDetail.booking.opted_out ? "Yes (Opted Out)" : "No"}</div>
                </div>
              </div>
              <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>Status History</div>
              {selectedDetail.history.length === 0 ? (
                <div style={{ fontSize: 12, color: "var(--ink-subtle)" }}>No status transitions recorded yet.</div>
              ) : (
                <pre className="code-block">{JSON.stringify(selectedDetail.history, null, 2)}</pre>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">All Repair Bookings ({filtered.length})</h2>
          <div className="control-row">
            <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
              <Search size={14} style={{ position: "absolute", left: 10, color: "var(--ink-subtle)" }} />
              <input
                className="text-input"
                style={{ paddingLeft: 30, width: 220 }}
                placeholder="Search customer, service, tech..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            {["ALL", "PENDING", "CONFIRMED", "RESCHEDULED", "CANCELLED", "ESCALATED"].map((st) => (
              <button
                key={st}
                className={`btn btn-sm ${statusFilter === st ? "btn-primary" : ""}`}
                onClick={() => setStatusFilter(st)}
              >
                {st}
              </button>
            ))}
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Customer</th>
                <th>Language</th>
                <th>Service</th>
                <th>Date &amp; Slot</th>
                <th>Technician</th>
                <th>Status</th>
                <th>Flags</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((b) => (
                <tr key={b.id} className="clickable" onClick={() => handleInspectBooking(b.id)}>
                  <td>#{b.id}</td>
                  <td>{b.name}</td>
                  <td>{b.language}</td>
                  <td>{b.service}</td>
                  <td>
                    {b.date} · {b.time_label}
                  </td>
                  <td>{b.technician}</td>
                  <td>
                    <span className={`status-badge status-${b.status}`}>{b.status}</span>
                  </td>
                  <td>
                    {b.human_escalated && <span className="pill pill-warn">Human</span>}
                    {b.opted_out && (
                      <span className="pill pill-danger" style={{ marginLeft: 4 }}>
                        DND
                      </span>
                    )}
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <button className="btn btn-sm" onClick={() => onStartCallForBooking(b.id)}>
                      Simulate Call
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
