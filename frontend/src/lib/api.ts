import type {
  ApiEnvelope,
  AuditRow,
  HealthInfo,
  Incident,
  IncidentDetail,
  IncidentStatus,
  JobRecord,
  Plan,
  PlanCitation,
  PlanContent,
  RagResult,
  ReadyInfo,
  ResourceItem,
  SensorType,
} from "../types/api";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();
export const API_BASE_URL = (RAW_BASE || "https://aegis-ai-8f65.onrender.com").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  let json: ApiEnvelope<T> | null = null;
  try {
    json = (await resp.json()) as ApiEnvelope<T>;
  } catch {
    json = null;
  }

  if (!resp.ok || !json?.ok) {
    const code = json?.error?.code ?? `HTTP_${resp.status}`;
    const msg = json?.error?.message ?? `Request failed (${resp.status})`;
    throw new ApiError(resp.status, code, msg);
  }
  return json.data;
}

export const api = {
  health: () => request<HealthInfo>("/health"),
  ready: () => request<ReadyInfo>("/ready"),

  listIncidents: (token: string, limit = 50, offset = 0) =>
    request<Incident[]>(`/incidents?limit=${limit}&offset=${offset}`, {}, token),

  getIncident: (token: string, id: string) =>
    request<IncidentDetail>(`/incidents/${encodeURIComponent(id)}`, {}, token),

  updateIncidentStatus: (token: string, id: string, status: IncidentStatus, note?: string) =>
    request<Incident>(
      `/incidents/${encodeURIComponent(id)}`,
      { method: "PATCH", body: JSON.stringify({ status, note }) },
      token,
    ),

  generatePlan: (token: string, incidentId: string) =>
    request<{ plan: Plan; citations: PlanCitation[] }>(
      `/incidents/${encodeURIComponent(incidentId)}/plan`,
      { method: "POST" },
      token,
    ),

  patchPlan: (
    token: string,
    planId: string,
    payload: { action: "approve" | "edit" | "reject"; plan?: PlanContent; note?: string },
  ) =>
    request<Plan>(
      `/plans/${encodeURIComponent(planId)}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      token,
    ),

  listResources: (token: string) => request<ResourceItem[]>("/resources", {}, token),

  updateResource: (token: string, id: string, quantity: number, location_name?: string) =>
    request<ResourceItem>(
      `/resources/${encodeURIComponent(id)}`,
      { method: "PATCH", body: JSON.stringify({ quantity, location_name }) },
      token,
    ),

  listAudit: (token: string, limit = 50, offset = 0) =>
    request<AuditRow[]>(`/audit?limit=${limit}&offset=${offset}`, {}, token),

  queryRag: (token: string, query: string, top_k = 6) =>
    request<RagResult>(
      "/rag/query",
      { method: "POST", body: JSON.stringify({ query, top_k }) },
      token,
    ),

  ingestAudio: (token: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ event: Record<string, unknown>; incident?: Incident; cached?: boolean }>(
      "/ingest/audio",
      { method: "POST", body: fd },
      token,
    );
  },

  ingestVideo: (token: string, file: File, lat: number, lng: number) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("lat", String(lat));
    fd.append("lng", String(lng));
    return request<{ job_id: string; status: string }>(
      "/ingest/video",
      { method: "POST", body: fd },
      token,
    );
  },

  ingestImage: (token: string, file: File, lat: number, lng: number, note = "") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("lat", String(lat));
    fd.append("lng", String(lng));
    if (note.trim()) fd.append("note", note.trim());
    return request<{ image_url: string; event: Record<string, unknown>; incident?: Incident }>(
      "/ingest/image",
      { method: "POST", body: fd },
      token,
    );
  },

  getJob: (token: string, jobId: string) =>
    request<JobRecord>(`/jobs/${encodeURIComponent(jobId)}`, {}, token),

  ingestSensor: (
    token: string,
    payload: {
      sensor_id: string;
      sensor_type: SensorType;
      value: number;
      unit: string;
      lat?: number | null;
      lng?: number | null;
    },
  ) =>
    request<{ reading: Record<string, unknown>; alert: Record<string, unknown> | null; incident?: Incident }>(
      "/ingest/sensor",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    ),

  issueWsTicket: (token: string) =>
    request<{ ticket: string; expires_in: number }>("/ws/ticket", { method: "POST" }, token),
};
