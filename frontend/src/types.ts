export interface HealthResponse {
  status: string;
  postgres: { connected: boolean; error: string | null };
  mongodb: { connected: boolean; error: string | null; pending_outbox: number };
  rag: { chunks: number };
  llm: { api_key_configured: boolean; model: string; mode: string; label: string };
  langsmith: {
    tracing_enabled: boolean;
    remote_tracing_active: boolean;
    langsmith_tracing_flag: boolean;
    api_key_configured: boolean;
    project: string;
    status_label: string;
  };
  tomorrow_date: string;
}

export interface DashboardResponse {
  metrics: {
    total: number;
    tomorrow_total: number;
    pending: number;
    confirmed: number;
    cancelled: number;
    rescheduled: number;
    escalated: number;
    opted_out: number;
    waitlist_waiting: number;
    waitlist_promoted: number;
  };
  call_stats: { sessions: number; responses_logged: number };
  tomorrow_date: string;
}

export interface BookingItem {
  id: number;
  customer_id: number;
  name: string;
  language: string;
  opted_out: boolean;
  service: string;
  status: "PENDING" | "CONFIRMED" | "CANCELLED" | "RESCHEDULED";
  version: number;
  slot: number;
  start: string;
  date: string;
  time_label: string;
  technician: string;
  technician_id: number;
  human_escalated: boolean;
  escalation_reason: string | null;
  appliance_problem: string | null;
  address_landmark: string | null;
  preferred_time_slot: string | null;
  updated_at: string | null;
}

export interface TranscriptMessage {
  speaker: "agent" | "customer";
  node: string;
  text: string;
  language: string;
  timestamp: string;
}

export interface RagChunkResult {
  doc_id: string;
  source: string;
  title: string;
  section: string;
  content: string;
  score: number;
  citation: string;
}

export interface ToolCallLog {
  tool: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
  timestamp: string;
}

export interface GraphTransition {
  from: string;
  to: string;
  reason: string;
  timestamp: string;
}

export interface CallSessionState {
  session_id: string;
  booking_id: number;
  booking: BookingItem;
  messages: TranscriptMessage[];
  current_language: string;
  detected_intent: string;
  retrieved_documents: RagChunkResult[];
  rag_citations: string[];
  proposed_appointment_slot: Record<string, unknown> | null;
  available_slots: Array<{
    slot_id: number;
    technician: string;
    date: string;
    hour: number;
    time_label: string;
    start: string;
  }>;
  extracted_details: {
    appliance_problem?: string | null;
    address_landmark?: string | null;
    preferred_time_slot?: string | null;
    preferred_day?: string | null;
  };
  verification_status: string;
  conversation_stage: string;
  final_booking_outcome: string;
  human_escalated: boolean;
  escalation_reason: string | null;
  one_line_reason: string;
  active_node: string;
  graph_transitions: GraphTransition[];
  tool_calls: ToolCallLog[];
  decision_log: Array<Record<string, unknown>>;
  turn_count: number;
  error_state: string | null;
  llm_mode: string;
  langsmith_status: HealthResponse["langsmith"];
  latency_ms?: number;
  assistant_reply?: string;
  waitlist_promoted?: {
    waitlist_id: number;
    new_booking_id: number;
    customer_name: string;
    service: string;
    slot_label: string;
    technician: string;
  } | null;
}

export interface ScheduleSqlResponse {
  target_date: string;
  sql: string;
  rows: Array<{
    technician: string;
    slot_id: number;
    slot_time_ist: string;
    booking_id: number | null;
    customer_name: string | null;
    preferred_language: string | null;
    service_type: string | null;
    slot_status: string;
    human_escalated: boolean;
    opted_out: boolean | null;
  }>;
}

export interface WaitlistItem {
  id: number;
  customer_id: number;
  customer_name: string;
  language: string;
  service: string;
  day: string | null;
  promoted_booking_id: number | null;
  status: "WAITING" | "PROMOTED";
}

export interface EvalCaseResult {
  id: string;
  category: string;
  input: string;
  expected_intent: string;
  predicted_intent: string;
  detected_language: string;
  rag_citations: string[];
  one_line_reason: string;
  passed: boolean;
}

export interface EvaluationReport {
  total: number;
  passed: number;
  pass_rate: number;
  cases: EvalCaseResult[];
}

export interface ObservabilityResponse {
  langsmith: HealthResponse["langsmith"];
  llm: HealthResponse["llm"];
  mongo_sessions: { connected: boolean; count: number; documents: Array<Record<string, unknown>>; error?: string };
  mongo_escalated_query: {
    connected: boolean;
    query: Record<string, unknown>;
    count: number;
    documents: Array<Record<string, unknown>>;
    error?: string;
  };
  recent_call_responses: Array<{
    id: number;
    session_id: string;
    turn: number | null;
    message: string | null;
    intent: string | null;
    reason: string | null;
    created: string | null;
  }>;
  pending_outbox_count: number;
  evaluation: EvaluationReport | null;
}
