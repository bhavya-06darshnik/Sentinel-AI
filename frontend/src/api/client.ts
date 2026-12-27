import type {
  DatasetRecord,
  DocumentRecord,
  EvalRun,
  HealthResponse,
  InvestigationDetail,
  InvestigationPlan,
  InvestigationSummary,
  RuntimeSettings,
  SourceType,
  SpanRecord,
  TraceEvent,
} from "../types";

export const API_BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export interface BYOKConfig {
  apiKey: string;
  baseUrl: string;
  model: string;
  fastModel: string;
}

const BYOK_STORAGE_KEY = "sentinel_byok_session";

export function getByokConfig(): BYOKConfig | null {
  try {
    const raw = sessionStorage.getItem(BYOK_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as BYOKConfig;
    return parsed?.apiKey ? parsed : null;
  } catch {
    return null;
  }
}

export function setByokConfig(cfg: BYOKConfig): void {
  sessionStorage.setItem(BYOK_STORAGE_KEY, JSON.stringify(cfg));
}

export function clearByokConfig(): void {
  sessionStorage.removeItem(BYOK_STORAGE_KEY);
}

function byokHeaders(): Record<string, string> {
  const cfg = getByokConfig();
  if (!cfg?.apiKey) return {};
  const headers: Record<string, string> = { "X-BYOK-Api-Key": cfg.apiKey.trim() };
  if (cfg.baseUrl?.trim()) headers["X-BYOK-Base-Url"] = cfg.baseUrl.trim();
  if (cfg.model?.trim()) headers["X-BYOK-Model"] = cfg.model.trim();
  if (cfg.fastModel?.trim()) headers["X-BYOK-Fast-Model"] = cfg.fastModel.trim();
  return headers;
}

export interface SessionInfo {
  session_id: string;
  display_name: string;
  token: string;
  ttl_hours: number;
  expires_at: string;
}

const SESSION_STORAGE_KEY = "sentinel_private_session";

export function getStoredSession(): SessionInfo | null {
  try {
    const raw = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as SessionInfo;
    if (!parsed?.token) return null;
    if (parsed.expires_at && new Date(parsed.expires_at).getTime() <= Date.now()) {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function setStoredSession(session: SessionInfo): void {
  sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
}

export function clearStoredSession(): void {
  sessionStorage.removeItem(SESSION_STORAGE_KEY);
  sessionStorage.removeItem(BYOK_STORAGE_KEY);
}

export function withSessionQuery(url: string): string {
  const s = getStoredSession();
  if (!s?.token) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}session_token=${encodeURIComponent(s.token)}`;
}

function sessionHeaders(): Record<string, string> {
  const s = getStoredSession();
  return s?.token ? { "X-Session-Token": s.token } : {};
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(url), {
    ...options,
    headers: {
      ...(options?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...sessionHeaders(),
      ...byokHeaders(),
      ...(options?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      msg = (await res.text()) || msg;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  startSession: (displayName: string, passphrase = "") =>
    request<SessionInfo>("/api/session", {
      method: "POST",
      body: JSON.stringify({ display_name: displayName, passphrase }),
    }),
  checkSession: () => request<Omit<SessionInfo, "token">>("/api/session/me"),
  wipeSession: () =>
    request<{ wiped: boolean }>("/api/session/wipe", { method: "POST" }),
  getSettings: () => request<RuntimeSettings>("/api/settings/runtime"),
  updateSettings: (patch: Partial<RuntimeSettings>) =>
    request<RuntimeSettings>("/api/settings/runtime", {
      method: "PUT",
      body: JSON.stringify(patch),
    }),

  listInvestigations: () =>
    request<{ items: InvestigationSummary[] }>("/api/investigations"),
  getInvestigation: (id: string) =>
    request<InvestigationDetail>(`/api/investigations/${id}`),
  createInvestigation: (body: {
    question: string;
    enabled_sources: SourceType[];
    selected_doc_ids: string[];
    selected_dataset_ids: string[];
    max_iterations: number;
    review_plan: boolean;
    auto_eval: boolean;
  }) =>
    request<{ id: string; status: string }>("/api/investigations", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteInvestigation: (id: string) =>
    request<{ deleted: boolean }>(`/api/investigations/${id}`, { method: "DELETE" }),
  cancelInvestigation: (id: string) =>
    request<{ cancelled: boolean }>(`/api/investigations/${id}/cancel`, { method: "POST" }),
  resumeInvestigation: (id: string, plan: InvestigationPlan) =>
    request<{ resumed: boolean }>(`/api/investigations/${id}/resume`, {
      method: "POST",
      body: JSON.stringify({ plan }),
    }),
  getSpans: (id: string) =>
    request<{ items: SpanRecord[] }>(`/api/investigations/${id}/spans`),

  listDocuments: () => request<{ items: DocumentRecord[] }>("/api/sources/documents"),
  uploadDocument: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<DocumentRecord>("/api/sources/documents", { method: "POST", body: fd });
  },
  deleteDocument: (id: string) =>
    request<{ deleted: boolean }>(`/api/sources/documents/${id}`, { method: "DELETE" }),

  listDatasets: () => request<{ items: DatasetRecord[] }>("/api/sources/datasets"),
  uploadDataset: (file: File, name?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (name) fd.append("name", name);
    return request<DatasetRecord>("/api/sources/datasets", { method: "POST", body: fd });
  },
  deleteDataset: (id: string) =>
    request<{ deleted: boolean }>(`/api/sources/datasets/${id}`, { method: "DELETE" }),
  queryDataset: (id: string, sql: string, maxRows = 50) =>
    request<{
      sql: string;
      columns: string[];
      rows: unknown[][];
      row_count: number;
      truncated: boolean;
    }>(`/api/sources/datasets/${id}/query`, {
      method: "POST",
      body: JSON.stringify({ sql, max_rows: maxRows }),
    }),

  runEval: (invId: string) =>
    request<EvalRun>(`/api/evals/investigations/${invId}`, { method: "POST" }),
  listEvals: () =>
    request<{ items: EvalRun[]; averages: Record<string, number> }>("/api/evals"),
};

export function subscribeInvestigationStream(
  invId: string,
  afterSeq: number,
  handlers: {
    onTrace: (event: TraceEvent) => void;
    onDone: (status: string) => void;
  }
): () => void {
  const es = new EventSource(
    apiUrl(withSessionQuery(`/api/investigations/${invId}/stream?after_seq=${afterSeq}`))
  );
  es.addEventListener("trace", (e) => {
    try {
      handlers.onTrace(JSON.parse((e as MessageEvent).data) as TraceEvent);
    } catch {
      // ignore malformed event
    }
  });
  es.addEventListener("done", (e) => {
    try {
      const parsed = JSON.parse((e as MessageEvent).data) as { status: string };
      handlers.onDone(parsed.status);
    } catch {
      handlers.onDone("completed");
    }
    es.close();
  });
  es.onerror = () => {
    // Allow browser native reconnect for transient blips
  };
  return () => es.close();
}
