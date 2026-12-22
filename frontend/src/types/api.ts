export type HazardType = "flood" | "fire" | "structural_collapse" | "chemical_leak" | "other";
export type VerificationStatus = "unverified" | "verified" | "conflicting";
export type IncidentStatus = "open" | "monitoring" | "resolved";
export type PlanStatus = "pending" | "edited" | "approved" | "rejected" | "no_protocol_found";
export type SensorType = "water_level" | "gas" | "vibration";
export type UserRole = "viewer" | "commander";

export interface ApiEnvelope<T> {
  ok: boolean;
  data: T;
  error?: { code: string; message: string } | null;
}

export interface SeverityBreakdown {
  base?: number;
  people_at_risk?: number;
  people_at_risk_bonus?: number;
  sensor_critical_bonus?: number;
  video_confirmed_bonus?: number;
  multi_call_bonus?: number;
  raw_total?: number;
  capped_score?: number;
}

export interface Incident {
  id: string;
  hazard_type: HazardType;
  status: IncidentStatus;
  verification: VerificationStatus;
  verification_reason: string;
  severity: number;
  severity_breakdown: SeverityBreakdown;
  triage_severity: number;
  people_at_risk: number;
  lat: number | null;
  lng: number | null;
  location_name: string | null;
  latest_event_at: string;
  created_at: string;
  updated_at: string;
  resolved_at?: string | null;
}

export interface IncidentEvent {
  id: string;
  incident_id: string | null;
  source: "audio" | "video" | "sensor";
  hazard_type: HazardType;
  confidence: number;
  lat: number | null;
  lng: number | null;
  location_name: string | null;
  people_at_risk: number;
  summary: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface PlanStepResource {
  type: string;
  quantity: number;
}

export interface PlanStep {
  step: number;
  action: string;
  citation_ids: string[];
  resources: PlanStepResource[];
}

export interface PlanContent {
  summary: string;
  steps: PlanStep[];
}

export interface PlanShortage {
  step: number;
  type: string;
  requested: number;
  allocated: number;
  shortage: number;
}

export interface Plan {
  id: string;
  incident_id: string;
  status: PlanStatus;
  approved: boolean;
  approved_by: string | null;
  approved_at: string | null;
  note: string | null;
  plan: PlanContent;
  shortages: PlanShortage[];
  unverified_flag: boolean;
  created_at: string;
  updated_at: string;
}

export interface PlanCitation {
  id?: string;
  chunk_id: string;
  doc_name: string;
  page: number;
  snippet: string;
}

export interface IncidentDetail {
  incident: Incident;
  events: IncidentEvent[];
  plan: Plan | null;
  citations: PlanCitation[];
}

export interface ResourceItem {
  id: string;
  name: string;
  type: string;
  quantity: number;
  unit: string;
  location_name: string | null;
  lat: number | null;
  lng: number | null;
  updated_at: string;
}

export interface AuditRow {
  id: string;
  actor: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  created_at: string;
}

export interface SensorReading {
  id?: string;
  sensor_id: string;
  sensor_type: SensorType;
  value: number;
  unit: string;
  lat: number | null;
  lng: number | null;
  z_score?: number | null;
  is_alert?: boolean;
  recorded_at: string;
}

export interface RagResult {
  status: "answered" | "no_protocol_found";
  answer: string;
  citations: PlanCitation[];
  best_similarity: number;
}

export interface JobRecord {
  id: string;
  kind: string;
  status: "queued" | "running" | "done" | "failed";
  result: Record<string, unknown> | null;
  error: string | null;
}

export interface HealthInfo {
  status: string;
  version?: string;
  built_at?: string;
}

export interface ReadyInfo {
  status: string;
  demo_mode: boolean;
  embedding_dim: number;
}
