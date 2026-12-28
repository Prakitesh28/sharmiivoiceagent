import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Calendar,
  Cpu,
  Mic,
  MicOff,
  PhoneCall,
  PhoneOff,
  RotateCcw,
  Send,
  Volume2,
  VolumeX,
} from "lucide-react";
import { api } from "./api";
import { ObservabilityTab } from "./components/ObservabilityTab";
import { ScheduleBookingsTab } from "./components/ScheduleBookingsTab";
import type {
  BookingItem,
  CallSessionState,
  DashboardResponse,
  HealthResponse,
  ObservabilityResponse,
  RagChunkResult,
  ScheduleSqlResponse,
  WaitlistItem,
} from "./types";

type TabId = "live" | "schedule" | "observability";

const QUICK_SCENARIOS: Array<{ label: string; text: string }> = [
  { label: "Confirm (Hindi)", text: "हाँ, कल 4 बजे ठीक है" },
  { label: "Keep Original (Negation)", text: "Reschedule nahi karna, original appointment hi rakho" },
  { label: "Cancel (Not Home)", text: "Actually, I will not be home" },
  { label: "Ambiguous (After Lunch)", text: "Come sometime after lunch, maybe" },
  { label: "Full Slot (2 PM)", text: "Please reschedule to tomorrow 2 PM" },
  { label: "Open Slot (6 PM)", text: "Please reschedule to tomorrow 6 PM" },
  { label: "Safety (Burning Smell)", text: "There is a burning smell from the appliance" },
  { label: "Cost Question (RAG)", text: "How much will the repair cost?" },
  { label: "DND (Opt Out)", text: "Do not call me again" },
  { label: "Repair Details", text: "AC is not cooling, near Metro Pillar 42" },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("live");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [bookings, setBookings] = useState<BookingItem[]>([]);
  const [schedule, setSchedule] = useState<ScheduleSqlResponse | null>(null);
  const [waitlist, setWaitlist] = useState<WaitlistItem[]>([]);
  const [observability, setObservability] = useState<ObservabilityResponse | null>(null);

  const [selectedBookingId, setSelectedBookingId] = useState<number>(1);
  const [session, setSession] = useState<CallSessionState | null>(null);
  const [composer, setComposer] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  // Browser voice mode states
  const [voiceMode, setVoiceMode] = useState<boolean>(false);
  const [ttsMuted, setTtsMuted] = useState<boolean>(false);
  const [listening, setListening] = useState<boolean>(false);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const recognitionRef = useRef<any>(null);

  // Standalone RAG tester
  const [ragQuery, setRagQuery] = useState<string>("");
  const [ragResults, setRagResults] = useState<RagChunkResult[]>([]);

  const loadAll = useCallback(async () => {
    try {
      const [h, d, b, s, w, o] = await Promise.all([
        api.health(),
        api.dashboard(),
        api.bookings(),
        api.tomorrowSchedule(),
        api.waitlist(),
        api.observability(),
      ]);
      setHealth(h);
      setDashboard(d);
      setBookings(b.bookings);
      setSchedule(s);
      setWaitlist(w.waitlist);
      setObservability(o);
      setErrorBanner(null);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to reach backend API.");
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const speakIfVoiceEnabled = useCallback(
    (text: string, lang: string) => {
      if (!voiceMode || ttsMuted || typeof window === "undefined" || !("speechSynthesis" in window)) return;
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = lang === "Hindi" ? "hi-IN" : "en-IN";
        window.speechSynthesis.speak(utter);
      } catch {
        // ignore speech synthesis errors
      }
    },
    [voiceMode, ttsMuted]
  );

  const handleStartCall = async (bookingIdOverride?: number) => {
    const targetId = bookingIdOverride ?? selectedBookingId;
    setSelectedBookingId(targetId);
    setTab("live");
    setBusy(true);
    setErrorBanner(null);
    try {
      const next = await api.startCall(targetId);
      setSession(next);
      if (next.assistant_reply) {
        speakIfVoiceEnabled(next.assistant_reply, next.current_language);
      }
      await loadAll();
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to start simulated call.");
    } finally {
      setBusy(false);
    }
  };

  const handleSendTurn = async (textOverride?: string) => {
    const msg = (textOverride ?? composer).trim();
    if (!msg || !session?.session_id) return;
    setBusy(true);
    setErrorBanner(null);
    if (!textOverride) setComposer("");
    try {
      const next = await api.sendTurn(session.session_id, msg);
      setSession(next);
      if (next.assistant_reply) {
        speakIfVoiceEnabled(next.assistant_reply, next.current_language);
      }
      await loadAll();
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to process customer turn.");
    } finally {
      setBusy(false);
    }
  };

  const handleEndCall = () => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
    }
    setListening(false);
    setSession(null);
  };

  const handleToggleVoiceMode = () => {
    setVoiceMode((enabled) => {
      const nextEnabled = !enabled;
      if (!nextEnabled && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      return nextEnabled;
    });
    setVoiceNotice(null);
  };

  const handleToggleTts = () => {
    setTtsMuted((muted) => {
      const nextMuted = !muted;
      if (nextMuted && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      return nextMuted;
    });
  };

  const handleToggleMic = async () => {
    const win = window as any;
    const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceNotice("Browser SpeechRecognition is unavailable here; using text simulation mode.");
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    try {
      if (navigator.mediaDevices?.getUserMedia) {
        await navigator.mediaDevices.getUserMedia({ audio: true });
      }
      const rec = new SpeechRec();
      rec.lang = session?.current_language === "Hindi" ? "hi-IN" : "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event: any) => {
        const spoken = event.results?.[0]?.[0]?.transcript;
        if (spoken) {
          setComposer(spoken);
          if (session?.session_id) {
            handleSendTurn(spoken);
          }
        }
      };
      rec.onerror = (event: any) => {
        setListening(false);
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          setVoiceNotice("Microphone permission denied; falling back cleanly to text simulation.");
          setVoiceMode(false);
        } else {
          setVoiceNotice(`Voice recognition fallback (${event.error}); type your reply below.`);
        }
      };
      rec.onend = () => setListening(false);
      recognitionRef.current = rec;
      rec.start();
      setVoiceMode(true);
      setVoiceNotice(null);
      setListening(true);
    } catch {
      setListening(false);
      setVoiceMode(false);
      setVoiceNotice("Microphone access denied or unavailable; continuing in text simulation mode.");
    }
  };

  const handleDirectAction = async (action: "confirm" | "cancel" | "escalate") => {
    if (!session?.booking?.id) return;
    setBusy(true);
    setErrorBanner(null);
    try {
      const res = await api.bookingAction(session.booking.id, action, session.booking.version);
      setSession((prev) => (prev ? { ...prev, booking: res.booking, final_booking_outcome: res.booking.status } : prev));
      await loadAll();
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Booking update failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleRagSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ragQuery.trim()) return;
    const res = await api.ragSearch(ragQuery, 3);
    setRagResults(res.results);
  };

  const handleResetDemo = async () => {
    setBusy(true);
    try {
      await api.resetDemo();
      setSession(null);
      setRagResults([]);
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const m = dashboard?.metrics;
  const activeBooking = session?.booking || bookings.find((b) => b.id === selectedBookingId) || null;
  const graphNodes = [
    { id: "calling_agent", label: "Calling Agent" },
    { id: "detail_verification_agent", label: "Detail & RAG" },
    { id: "decision_agent", label: "Decision Agent" },
    { id: "human_handoff", label: "Human Handoff" },
    { id: "persist", label: "PG + Mongo Sync" },
  ];

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">SH</div>
          <div>
            <h1 className="brand-title">Shramii Voice AI Operations Console</h1>
            <p className="brand-subtitle">
              Multi-agent appointment confirmation, technician dispatch &amp; multilingual NLU
            </p>
          </div>
        </div>
        <div className="status-pills">
          <span className={`pill ${voiceMode ? "pill-info" : "pill"}`}>
            {voiceMode ? "Browser Voice Mode" : "Text Simulation Mode"}
          </span>
          <span className={`pill ${health?.llm.mode === "real-llm" ? "pill-ok" : "pill-warn"}`}>
            {health?.llm.label || "Checking LLM..."}
          </span>
          <span className={`pill ${health?.langsmith.remote_tracing_active ? "pill-ok" : "pill-warn"}`}>
            {health?.langsmith.status_label || "Checking LangSmith..."}
          </span>
          <span className={`pill ${health?.postgres.connected ? "pill-ok" : "pill-danger"}`}>
            PostgreSQL {health?.postgres.connected ? "Connected" : "Offline"}
          </span>
          <span className={`pill ${health?.mongodb.connected ? "pill-ok" : "pill-warn"}`}>
            MongoDB {health?.mongodb.connected ? "Connected" : "Pending"}
          </span>
          <button className="btn btn-sm" onClick={handleResetDemo} disabled={busy} title="Reset seeded demo data">
            <RotateCcw size={13} /> Reset Demo
          </button>
        </div>
      </header>

      {errorBanner && (
        <div className="notice notice-danger" style={{ marginBottom: 12 }}>
          {errorBanner}
        </div>
      )}

      <section className="kpi-strip" aria-label="Appointment metrics">
        <div className="kpi-card">
          <div className="kpi-label">Tomorrow Visits</div>
          <div className="kpi-value">{m?.tomorrow_total ?? "—"}</div>
          <div className="kpi-sub">Total seeded: {m?.total ?? "—"}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Confirmed</div>
          <div className="kpi-value" style={{ color: "var(--confirmed)" }}>
            {m?.confirmed ?? "—"}
          </div>
          <div className="kpi-sub">Ready for dispatch</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Pending</div>
          <div className="kpi-value" style={{ color: "var(--warning)" }}>
            {m?.pending ?? "—"}
          </div>
          <div className="kpi-sub">Awaiting confirmation</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Rescheduled</div>
          <div className="kpi-value" style={{ color: "var(--rescheduled)" }}>
            {m?.rescheduled ?? "—"}
          </div>
          <div className="kpi-sub">Moved to open slot</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Cancelled</div>
          <div className="kpi-value" style={{ color: "var(--cancelled)" }}>
            {m?.cancelled ?? "—"}
          </div>
          <div className="kpi-sub">Slot freed for waitlist</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Escalated</div>
          <div className="kpi-value">{m?.escalated ?? "—"}</div>
          <div className="kpi-sub">DND opt-outs: {m?.opted_out ?? 0}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Waitlist Queue</div>
          <div className="kpi-value">{m?.waitlist_waiting ?? "—"}</div>
          <div className="kpi-sub">Promoted: {m?.waitlist_promoted ?? 0}</div>
        </div>
      </section>

      <nav className="nav-tabs" aria-label="Workspace sections">
        <div className="tab-group">
          <button className={`tab-btn ${tab === "live" ? "active" : ""}`} onClick={() => setTab("live")}>
            <PhoneCall size={15} /> Live Call &amp; Inspector
          </button>
          <button className={`tab-btn ${tab === "schedule" ? "active" : ""}`} onClick={() => setTab("schedule")}>
            <Calendar size={15} /> Schedule &amp; Bookings
          </button>
          <button
            className={`tab-btn ${tab === "observability" ? "active" : ""}`}
            onClick={() => setTab("observability")}
          >
            <Activity size={15} /> Observability &amp; Tests
          </button>
        </div>
        <div style={{ fontSize: 12, color: "var(--ink-subtle)" }}>
          Simulated outbound calls only · No real phone calls placed
        </div>
      </nav>

      {tab === "live" && (
        <main className="workspace-grid">
          {/* Left: Simulated Call Console */}
          <section className="panel">
            <div className="panel-header">
              <h2 className="panel-title">
                <PhoneCall size={16} /> Simulated Customer Call
              </h2>
              <div className="control-row">
                <button
                  className="btn btn-sm"
                  onClick={handleToggleVoiceMode}
                  title="Toggle Browser Web Speech API mode"
                >
                  {voiceMode ? "Switch to Text Mode" : "Enable Browser Voice"}
                </button>
                {voiceMode && (
                    <button
                      className={ttsMuted ? "btn btn-sm btn-muted-active" : "btn btn-sm"}
                      onClick={handleToggleTts}
                      aria-pressed={ttsMuted}
                      title={ttsMuted ? "Turn text-to-speech back on" : "Mute text-to-speech playback"}
                    >
                    {ttsMuted ? <VolumeX size={14} /> : <Volume2 size={14} />}
                    {ttsMuted ? "Unmute TTS" : "Mute TTS"}
                  </button>
                )}
              </div>
            </div>

            <div className="control-row" style={{ marginBottom: 12 }}>
              <select
                className="select-input"
                style={{ flex: 1 }}
                value={selectedBookingId}
                onChange={(e) => setSelectedBookingId(Number(e.target.value))}
                aria-label="Select booking to simulate"
              >
                {bookings.map((b) => (
                  <option key={b.id} value={b.id}>
                    #{b.id} · {b.name} ({b.language}) — {b.service} · {b.date} {b.time_label} [{b.status}]
                  </option>
                ))}
              </select>
              <button
                className="btn btn-primary"
                onClick={() => handleStartCall()}
                disabled={busy || !bookings.length}
              >
                <PhoneCall size={14} /> {session ? "Restart Call" : "Start Simulated Call"}
              </button>
              {session && (
                <button className="btn" onClick={handleEndCall} disabled={busy}>
                  <PhoneOff size={14} /> End Call
                </button>
              )}
            </div>

            {voiceNotice && (
              <div className="notice notice-warn" style={{ marginBottom: 10 }}>
                {voiceNotice}
              </div>
            )}

            {activeBooking && (
              <div className="booking-summary-box">
                <div className="meta-item">
                  <label>Customer</label>
                  <span>
                    {activeBooking.name} ({activeBooking.language})
                  </span>
                </div>
                <div className="meta-item">
                  <label>Service &amp; Technician</label>
                  <span>
                    {activeBooking.service} · {activeBooking.technician}
                  </span>
                </div>
                <div className="meta-item">
                  <label>Scheduled Window</label>
                  <span>
                    {activeBooking.date} · {activeBooking.time_label}
                  </span>
                </div>
                <div className="meta-item">
                  <label>Booking Outcome</label>
                  <span>
                    <span className={`status-badge status-${activeBooking.status}`}>{activeBooking.status}</span>
                    {activeBooking.human_escalated && (
                      <span className="pill pill-warn" style={{ marginLeft: 6 }}>
                        Human
                      </span>
                    )}
                  </span>
                </div>
              </div>
            )}

            {session?.waitlist_promoted && (
              <div className="notice notice-ok" style={{ marginBottom: 10 }}>
                Waitlist promoted: <strong>{session.waitlist_promoted.customer_name}</strong> assigned to freed slot{" "}
                {session.waitlist_promoted.slot_label} (New Booking #{session.waitlist_promoted.new_booking_id}).
              </div>
            )}

            {session?.human_escalated && (
              <div className="notice notice-warn" style={{ marginBottom: 10 }}>
                <AlertTriangle size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
                <strong>Escalated to Human Agent:</strong> {session.escalation_reason}
              </div>
            )}

            <div className="transcript-box" aria-label="Call transcript">
              {!session ? (
                <div style={{ margin: "auto", textAlign: "center", color: "var(--ink-subtle)", maxWidth: 420 }}>
                  Select a customer booking above and click <strong>Start Simulated Call</strong> to run the LangGraph
                  Calling, Detail, and Decision workflow.
                </div>
              ) : (
                session.messages.map((msg, idx) => (
                  <div key={idx} className={`msg-row ${msg.speaker}`}>
                    <div className="msg-meta">
                      <span>{msg.speaker === "agent" ? `Agent (${msg.node})` : "Customer"}</span>
                      <span>· {msg.language}</span>
                    </div>
                    <div className="msg-bubble">{msg.text}</div>
                  </div>
                ))
              )}
            </div>

            <div className="keypad-bar" aria-label="IVR keypad controls">
              <button
                className="btn btn-sm"
                disabled={!session || busy}
                onClick={() => handleSendTurn("1")}
              >
                Press 1 · Confirm
              </button>
              <button
                className="btn btn-sm"
                disabled={!session || busy}
                onClick={() => handleSendTurn("2")}
              >
                Press 2 · Cancel
              </button>
              <button
                className="btn btn-sm"
                disabled={!session || busy}
                onClick={() => handleSendTurn("3")}
              >
                Press 3 · Reschedule
              </button>
              <button
                className="btn btn-sm btn-warn"
                disabled={!session || busy}
                onClick={() => handleSendTurn("7")}
              >
                Press 7 · Wrong Key
              </button>
              <button
                className="btn btn-sm"
                disabled={!session || busy}
                onClick={() => handleSendTurn("[NO_ANSWER]")}
              >
                No Answer
              </button>
            </div>

            <form
              className="control-row"
              onSubmit={(e) => {
                e.preventDefault();
                handleSendTurn();
              }}
            >
              <input
                className="text-input"
                style={{ flex: 1 }}
                placeholder="Type customer reply in English, Hindi, or Hinglish..."
                value={composer}
                onChange={(e) => setComposer(e.target.value)}
                disabled={!session || busy}
              />
              <button
                type="button"
                className={`btn ${listening ? "btn-danger" : ""}`}
                onClick={handleToggleMic}
                disabled={busy}
                title="Speak via Browser Microphone"
              >
                {listening ? <MicOff size={15} /> : <Mic size={15} />}
              </button>
              <button className="btn btn-primary" type="submit" disabled={!session || busy || !composer.trim()}>
                <Send size={14} /> {busy ? "Running..." : "Send"}
              </button>
            </form>

            <div className="sample-chips" aria-label="Test case quick replies">
              {QUICK_SCENARIOS.map((sc) => (
                <button
                  key={sc.label}
                  className="chip-btn"
                  disabled={!session || busy}
                  onClick={() => handleSendTurn(sc.text)}
                >
                  {sc.label}
                </button>
              ))}
            </div>

            {session && (
              <div
                style={{
                  marginTop: 14,
                  paddingTop: 12,
                  borderTop: "1px solid var(--border)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: 8,
                }}
              >
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                  <strong>Extracted JSON:</strong> Problem: {session.extracted_details?.appliance_problem || "—"} ·
                  Landmark: {session.extracted_details?.address_landmark || "—"} · Slot:{" "}
                  {session.extracted_details?.preferred_time_slot || "—"}
                </div>
                <div className="control-row">
                  <button className="btn btn-sm" disabled={busy} onClick={() => handleDirectAction("confirm")}>
                    Mark Confirmed
                  </button>
                  <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => handleDirectAction("cancel")}>
                    Force Cancel
                  </button>
                  <button className="btn btn-sm btn-warn" disabled={busy} onClick={() => handleDirectAction("escalate")}>
                    Escalate
                  </button>
                </div>
              </div>
            )}
          </section>

          {/* Right: Agent Inspector */}
          <aside className="section-stack">
            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <Cpu size={16} /> LangGraph Agent Inspector
                </h2>
                {session?.latency_ms !== undefined && (
                  <span className="pill">{session.latency_ms} ms</span>
                )}
              </div>

              <div className="graph-nodes" aria-label="LangGraph nodes">
                {graphNodes.map((n) => {
                  const isActive = session?.active_node === n.id;
                  const isEsc = n.id === "human_handoff" && session?.human_escalated;
                  return (
                    <div
                      key={n.id}
                      className={`graph-node ${isActive ? "active" : ""} ${isEsc ? "escalated" : ""}`}
                    >
                      {n.label}
                    </div>
                  );
                })}
              </div>

              <div className="kv-grid" style={{ marginBottom: 12 }}>
                <div className="kv-box">
                  <div className="label">Detected Intent</div>
                  <div className="val">{session?.detected_intent || "—"}</div>
                </div>
                <div className="kv-box">
                  <div className="label">Language &amp; Stage</div>
                  <div className="val">
                    {session ? `${session.current_language} · ${session.conversation_stage}` : "—"}
                  </div>
                </div>
                <div className="kv-box" style={{ gridColumn: "1 / -1" }}>
                  <div className="label">Decision Agent One-Line Reason</div>
                  <div className="val">{session?.one_line_reason || "No call session active yet."}</div>
                </div>
              </div>

              <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>
                LangChain Tool Executions ({session?.tool_calls?.length || 0})
              </div>
              {session?.tool_calls?.length ? (
                <div style={{ maxHeight: 190, overflowY: "auto", marginBottom: 12 }}>
                  <pre className="code-block">
                    {JSON.stringify(
                      session.tool_calls.map((t) => ({
                        tool: t.tool,
                        args: t.args,
                        ok: t.result?.ok ?? true,
                      })),
                      null,
                      2
                    )}
                  </pre>
                </div>
              ) : (
                <div className="notice" style={{ marginBottom: 12 }}>
                  Tool invocations (`get_booking_details`, `verify_customer_details`, `reschedule_appointment`, etc.)
                  appear here during a call.
                </div>
              )}

              <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>
                Graph Transitions ({session?.graph_transitions?.length || 0})
              </div>
              <pre className="code-block" style={{ maxHeight: 120, overflowY: "auto" }}>
                {session?.graph_transitions?.length
                  ? session.graph_transitions.map((t) => `${t.from} -> ${t.to} (${t.reason})`).join("\n")
                  : "START -> calling_agent -> detail_verification_agent -> decision_agent -> persist"}
              </pre>
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2 className="panel-title">
                  <BookOpen size={16} /> RAG Policy Evidence &amp; Citations
                </h2>
                <span className="pill">{health?.rag.chunks ?? 0} indexed chunks</span>
              </div>

              <form className="control-row" style={{ marginBottom: 10 }} onSubmit={handleRagSearch}>
                <input
                  className="text-input"
                  style={{ flex: 1 }}
                  placeholder="Inspect RAG knowledge base (e.g. repair cost, burning smell)..."
                  value={ragQuery}
                  onChange={(e) => setRagQuery(e.target.value)}
                />
                <button className="btn btn-sm btn-primary" type="submit">
                  Search KB
                </button>
              </form>

              {(session?.retrieved_documents?.length ? session.retrieved_documents : ragResults).length ? (
                <div className="section-stack" style={{ gap: 8 }}>
                  {(session?.retrieved_documents?.length ? session.retrieved_documents : ragResults).map((doc) => (
                    <div key={doc.doc_id} className="kv-box">
                      <div className="label" style={{ display: "flex", justifyContent: "space-between" }}>
                        <span>{doc.citation}</span>
                        <span>score: {doc.score}</span>
                      </div>
                      <div style={{ fontSize: 12.5, marginTop: 4 }}>{doc.content}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="notice">
                  Retrieved FAQ, pricing limitation, and safety chunks with citations appear here when triggered or
                  searched.
                </div>
              )}
            </section>
          </aside>
        </main>
      )}

      {tab === "schedule" && (
        <ScheduleBookingsTab
          bookings={bookings}
          schedule={schedule}
          waitlist={waitlist}
          onRefresh={loadAll}
          onStartCallForBooking={(id) => handleStartCall(id)}
        />
      )}

      {tab === "observability" && <ObservabilityTab observability={observability} onRefresh={loadAll} />}
    </div>
  );
}
