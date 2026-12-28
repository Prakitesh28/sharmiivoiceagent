import React, { useState } from "react";
import { Activity, CheckCircle2, Database, Play, ShieldAlert, Workflow } from "lucide-react";
import { api } from "../api";
import type { EvaluationReport, ObservabilityResponse } from "../types";

interface Props {
  observability: ObservabilityResponse | null;
  onRefresh: () => void;
}

export const ObservabilityTab: React.FC<Props> = ({ observability, onRefresh }) => {
  const [evalRunning, setEvalRunning] = useState(false);
  const [evalReport, setEvalReport] = useState<EvaluationReport | null>(observability?.evaluation || null);

  const handleRunEval = async () => {
    setEvalRunning(true);
    try {
      const report = await api.runEvaluations();
      setEvalReport(report);
      onRefresh();
    } finally {
      setEvalRunning(false);
    }
  };

  const activeReport = evalReport || observability?.evaluation;

  return (
    <div className="section-stack">
      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              <Activity size={16} /> LangSmith &amp; Execution Telemetry
            </h2>
            <span
              className={`pill ${observability?.langsmith.remote_tracing_active ? "pill-ok" : "pill-warn"}`}
            >
              {observability?.langsmith.status_label || "Loading..."}
            </span>
          </div>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv-box">
              <div className="label">LLM Mode</div>
              <div className="val">{observability?.llm.label || "Checking..."}</div>
            </div>
            <div className="kv-box">
              <div className="label">LangSmith Project</div>
              <div className="val">{observability?.langsmith.project || "shramii"}</div>
            </div>
            <div className="kv-box">
              <div className="label">MongoDB Sessions Stored</div>
              <div className="val">{observability?.mongo_sessions.count ?? 0}</div>
            </div>
            <div className="kv-box">
              <div className="label">Pending PG-&gt;Mongo Outbox</div>
              <div className="val">{observability?.pending_outbox_count ?? 0}</div>
            </div>
          </div>
          <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>
            Recent PostgreSQL Call Responses (Audit Log)
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Session</th>
                  <th>Turn</th>
                  <th>Input</th>
                  <th>Intent</th>
                  <th>One-Line Reason</th>
                </tr>
              </thead>
              <tbody>
                {(observability?.recent_call_responses || []).slice(0, 8).map((r) => (
                  <tr key={r.id}>
                    <td style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>{r.session_id}</td>
                    <td>{r.turn}</td>
                    <td>{r.message}</td>
                    <td>
                      <span className="pill">{r.intent || "—"}</span>
                    </td>
                    <td>{r.reason}</td>
                  </tr>
                ))}
                {(observability?.recent_call_responses || []).length === 0 && (
                  <tr>
                    <td colSpan={5} style={{ color: "var(--ink-subtle)" }}>
                      Start a simulated call to populate live PostgreSQL and MongoDB call records.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">
              <Database size={16} /> MongoDB Saved Documents &amp; Human Escalation Query
            </h2>
            <span className="pill pill-warn">
              Escalated docs: {observability?.mongo_escalated_query.count ?? 0}
            </span>
          </div>
          <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 4 }}>
            MongoDB Query (Cases Sent to Human)
          </div>
          <pre className="code-block" style={{ marginBottom: 10 }}>
            {`db.sessions.find(${JSON.stringify(observability?.mongo_escalated_query.query || { human_escalated: true })})`}
          </pre>
          <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 4 }}>
            Latest Saved MongoDB Session Document
          </div>
          <pre className="code-block" style={{ maxHeight: 260, overflowY: "auto" }}>
            {observability?.mongo_sessions.documents?.[0]
              ? JSON.stringify(observability.mongo_sessions.documents[0], null, 2)
              : "// No MongoDB session documents yet. Run a simulated call first."}
          </pre>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <CheckCircle2 size={16} /> Multilingual &amp; Policy Evaluation Suite
          </h2>
          <div className="control-row">
            {activeReport && (
              <span className={`pill ${activeReport.passed === activeReport.total ? "pill-ok" : "pill-warn"}`}>
                Passed {activeReport.passed}/{activeReport.total} ({activeReport.pass_rate}%)
              </span>
            )}
            <button className="btn btn-primary btn-sm" onClick={handleRunEval} disabled={evalRunning}>
              <Play size={13} /> {evalRunning ? "Running Evaluation..." : "Run Evaluation Suite"}
            </button>
          </div>
        </div>
        {activeReport ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Category</th>
                  <th>Input</th>
                  <th>Lang</th>
                  <th>Expected Intent</th>
                  <th>Predicted</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {activeReport.cases.map((c) => (
                  <tr key={c.id}>
                    <td style={{ fontFamily: "var(--font-mono)", fontSize: 11 }}>{c.id}</td>
                    <td>{c.category}</td>
                    <td>{c.input}</td>
                    <td>{c.detected_language}</td>
                    <td>{c.expected_intent}</td>
                    <td>{c.predicted_intent}</td>
                    <td>
                      <span className={`pill ${c.passed ? "pill-ok" : "pill-danger"}`}>
                        {c.passed ? "PASS" : "FAIL"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="notice">
            Click <strong>Run Evaluation Suite</strong> to execute all 12 deterministic multilingual, RAG, safety,
            and security evaluation cases.
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <Workflow size={16} /> Booking Platform Integration Design (One-Page Summary)
          </h2>
          <span className="pill">APIs · Webhooks · Dual-DB · Retry Outbox</span>
        </div>
        <div className="kv-grid">
          <div className="kv-box">
            <div className="label">Inbound / Outbound APIs &amp; Webhooks</div>
            <div className="val" style={{ fontWeight: 500, fontSize: 12.5 }}>
              Platform Scheduler triggers <code>POST /api/calls/start</code> or telephony webhook{" "}
              <code>POST /webhooks/telephony/dtmf</code>. Final outcomes emit signed{" "}
              <code>booking.confirmed</code>, <code>booking.cancelled</code>, <code>booking.rescheduled</code>,
              and <code>handoff.escalated</code> webhooks with idempotency keys.
            </div>
          </div>
          <div className="kv-box">
            <div className="label">Failure Handling &amp; Reliability</div>
            <div className="val" style={{ fontWeight: 500, fontSize: 12.5 }}>
              PostgreSQL remains source-of-truth with partial unique index <code>one_active_visit</code> and
              optimistic locking (<code>version</code>). MongoDB transcript writes use a transactional{" "}
              <code>calls.dirty</code> outbox so MongoDB downtime never drops booking updates.
            </div>
          </div>
          <div className="kv-box">
            <div className="label">LLM &amp; RAG Guardrails</div>
            <div className="val" style={{ fontWeight: 500, fontSize: 12.5 }}>
              Structured Pydantic output + deterministic backend validation prevents LLM SQL generation or
              hallucinated repair prices. Safety hazards and prompt injections short-circuit to{" "}
              <code>human_handoff</code>.
            </div>
          </div>
          <div className="kv-box">
            <div className="label">
              <ShieldAlert size={12} style={{ verticalAlign: "middle" }} /> Human Escalation Queue
            </div>
            <div className="val" style={{ fontWeight: 500, fontSize: 12.5 }}>
              Cases flagged <code>human_escalated=true</code> appear in both PostgreSQL bookings and MongoDB{" "}
              <code>{`{"human_escalated": true}`}</code> for CRM / support agent pickup with full transcript.
            </div>
          </div>
        </div>
      </div>

      <div className="panel architecture-panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <Workflow size={16} /> System flow
          </h2>
          <span className="pill">Code map</span>
        </div>
        <img
          className="architecture-diagram"
          src="/architecture-flow.svg"
          alt="Architecture flow from React dashboard through FastAPI and LangGraph agents to PostgreSQL, MongoDB, RAG, and the inspector"
        />
      </div>

      <div className="panel architecture-panel">
        <div className="panel-header">
          <h2 className="panel-title">
            <Workflow size={16} /> Booking platform integration
          </h2>
          <span className="pill">APIs · webhooks · failure handling</span>
        </div>
        <img
          className="architecture-diagram"
          src="/integration-design.svg"
          alt="Booking platform integration showing scheduler, voice gateway, telephony, CRM, PostgreSQL, MongoDB, and human support"
        />
      </div>
    </div>
  );
};
