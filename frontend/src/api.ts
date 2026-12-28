import type {
  BookingItem,
  CallSessionState,
  DashboardResponse,
  EvaluationReport,
  HealthResponse,
  ObservabilityResponse,
  RagChunkResult,
  ScheduleSqlResponse,
  WaitlistItem,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore non-json body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  dashboard: () => request<DashboardResponse>("/api/dashboard"),
  bookings: (params?: { status?: string; search?: string; escalated_only?: boolean }) => {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.search) sp.set("search", params.search);
    if (params?.escalated_only) sp.set("escalated_only", "true");
    const qs = sp.toString();
    return request<{ bookings: BookingItem[]; count: number }>(`/api/bookings${qs ? `?${qs}` : ""}`);
  },
  bookingDetail: (id: number) =>
    request<{ booking: BookingItem; history: Array<Record<string, unknown>>; latest_session: CallSessionState | null }>(
      `/api/bookings/${id}`
    ),
  bookingAction: (id: number, action: "confirm" | "cancel" | "reschedule" | "escalate", version?: number) =>
    request<{ ok: boolean; booking: BookingItem }>(`/api/bookings/${id}/action`, {
      method: "POST",
      body: JSON.stringify({ action, version }),
    }),
  tomorrowSchedule: () => request<ScheduleSqlResponse>("/api/schedule/tomorrow"),
  waitlist: () => request<{ waitlist: WaitlistItem[]; count: number }>("/api/waitlist"),
  startCall: (bookingId: number) =>
    request<CallSessionState>("/api/calls/start", {
      method: "POST",
      body: JSON.stringify({ booking_id: bookingId }),
    }),
  sendTurn: (sessionId: string, message: string) =>
    request<CallSessionState>(`/api/calls/${encodeURIComponent(sessionId)}/turn`, {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
  ragSearch: (query: string, topK = 3) =>
    request<{ query: string; results: RagChunkResult[]; citations: string[]; retriever: string }>("/api/rag/search", {
      method: "POST",
      body: JSON.stringify({ query, top_k: topK }),
    }),
  observability: () => request<ObservabilityResponse>("/api/observability"),
  runEvaluations: () => request<EvaluationReport>("/api/evaluations/run", { method: "POST" }),
  resetDemo: () => request<{ ok: boolean; message: string }>("/api/admin/reset", { method: "POST" }),
};
