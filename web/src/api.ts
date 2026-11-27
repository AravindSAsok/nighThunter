/** Typed API client for the NightHunter REST + SSE surface. */

export type Bucket = "reach" | "target" | "safety" | "unscored";

export interface Salary {
  min: number | null;
  max: number | null;
  currency: string | null;
  period: string | null;
  is_estimated?: boolean;
}

export interface Job {
  id: number;
  title: string;
  company: string;
  location: string;
  work_mode: string;
  source: string;
  url: string;
  apply_url: string;
  seniority: string;
  employment_type: string;
  skills: string[];
  salary: Salary;
  posted_at: string;
  trust_score: number;
  trust_flags: string[];
  ghost_score: number;
  ghost_flags: string[];
  is_repost: boolean;
  times_seen: number;
  closed_at: string;
  score: number;
  confidence: number;
  bucket: Bucket;
  why: string[];
  gaps: string[];
  how_to_close: string[];
  red_flags: string[];
  breakdown: Record<string, number>;
  judge: Record<string, unknown>;
  description?: string;
  artifacts?: ArtifactSummary[];
  application?: { id: number; stage: string } | null;
}

export interface ArtifactSummary {
  id: number;
  kind: string;
  title: string;
  keyword_coverage?: number;
  truth_check?: { ok?: boolean; violations?: string[] };
}

export interface Artifact extends ArtifactSummary {
  job_id: number | null;
  format: string;
  body: string;
  provenance?: Record<string, unknown>;
  critic?: Record<string, unknown>;
  created_at?: string;
}

export interface Hunt {
  id: number;
  mode: string;
  status: string;
  trigger: string;
  is_demo: boolean;
  summary: string;
  jobs_found: number;
  jobs_ranked: number;
  started_at: string;
  finished_at: string;
  stats?: Record<string, unknown>;
  plan?: Record<string, unknown>;
  error?: string;
}

export interface Briefing {
  id?: number;
  date: string;
  headline: string;
  top_jobs: Array<{ title?: string; company?: string; score?: number; job_id?: number }>;
  apply_plan: Array<{ title?: string; company?: string; score?: number; reason?: string }>;
  expiring: Array<{ title?: string; company?: string }>;
  followups: Array<{ title?: string; company?: string; when?: string }>;
  stats?: Record<string, unknown>;
}

export interface AgentEvent {
  id?: number;
  agent: string;
  kind: string;
  message: string;
  data?: Record<string, unknown>;
  at?: string;
  seq?: number;
  hunt_id?: number | null;
}

export interface AgentInfo {
  id: string;
  label: string;
  description: string;
}

export interface SourceInfo {
  id: string;
  label: string;
  tier: number;
  enabled: boolean;
  requires_key: boolean;
  has_credentials: boolean;
  jobs: number;
  terms: string;
}

export interface Check {
  area: string;
  status: "ok" | "warn" | "fail" | "skip";
  detail: string;
  fix: string;
}

export interface Insights {
  jobs: number;
  skills: Array<{ skill: string; count: number }>;
  sources: Array<{ source: string; jobs: number }>;
  salary_bands: Record<string, { min: number; median: number; max: number; n: number }>;
  funnel: Record<string, number>;
  buckets: Record<string, number>;
  feedback: Record<string, number>;
  hunts: Array<{ id: number; status: string; jobs_found: number; summary: string }>;
  learning: Record<string, unknown>;
}

export interface PipelineCard {
  id: number;
  job_id: number;
  title: string;
  company: string;
  stage: string;
  next_action_at: string;
}

export interface Preferences {
  roles: string[];
  seniority: string[];
  locations: string[];
  must_have_skills: string[];
  nice_to_have_skills: string[];
  avoid_skills: string[];
  salary_floor: number;
  salary_target: number;
  salary_currency: string;
  salary_period: string;
  work_modes: string[];
  employment_types: string[];
  posted_within_days: number;
}

export const emptyPrefs: Preferences = {
  roles: [], seniority: [], locations: [], must_have_skills: [], nice_to_have_skills: [],
  avoid_skills: [], salary_floor: 0, salary_target: 0, salary_currency: "INR",
  salary_period: "year", work_modes: ["remote", "hybrid"], employment_types: ["full-time"],
  posted_within_days: 14,
};

const BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
    ...init,
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload.detail) detail = payload.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  health: () => request<{ status: string; version: string; mode: string; privacy_mode: string }>("/health"),
  hunts: () => request<Hunt[]>("/hunts"),
  hunt: (id: number) => request<Hunt>(`/hunts/${id}`),
  huntEvents: (id: number) => request<AgentEvent[]>(`/hunts/${id}/events`),
  startDemo: () => request<{ hunt_id: number; status: string }>("/hunts/demo", { method: "POST" }),
  startHunt: (body: { mode: string; prefs: Preferences; is_demo: boolean }) =>
    request<{ hunt_id: number; status: string }>("/hunts", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  cancelHunt: (id: number) => request<{ cancelled: boolean }>(`/hunts/${id}/cancel`, { method: "POST" }),
  pauseHunt: (id: number) => request<{ paused: boolean }>(`/hunts/${id}/pause`, { method: "POST" }),
  resumeHunt: (id: number) => request<{ paused?: boolean }>(`/hunts/${id}/resume`, { method: "POST" }),
  briefing: () => request<Briefing>("/briefings/latest"),
  jobs: (params: Record<string, string | number | boolean> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== "" && value !== false && value !== 0) query.set(key, String(value));
    });
    return request<{ total: number; jobs: Job[] }>(`/jobs?${query.toString()}`);
  },
  job: (id: number) => request<Job>(`/jobs/${id}`),
  feedback: (id: number, action: string, reason = "") =>
    request<{ ok: boolean }>(`/jobs/${id}/feedback`, {
      method: "POST",
      body: JSON.stringify({ action, reason }),
    }),
  tailor: (jobId: number) =>
    request<{ artifact_id: number; title: string; keyword_coverage?: number; truth_check?: { ok?: boolean; violations?: string[] } }>(
      "/tailor",
      { method: "POST", body: JSON.stringify({ job_id: jobId }) },
    ),
  artifacts: (jobId?: number) =>
    request<Artifact[]>(`/artifacts${jobId ? `?job_id=${jobId}` : ""}`),
  artifact: (id: number) => request<Artifact>(`/artifacts/${id}`),
  exportArtifact: (id: number, fmt = "pdf,docx,md") =>
    request<{ title: string; files: Record<string, string> }>(
      `/artifacts/${id}/export?fmt=${fmt}`,
      { method: "POST" },
    ),
  pipeline: () => request<{ columns: Record<string, PipelineCard[]> }>("/pipeline"),
  moveApplication: (id: number, stage: string) =>
    request<{ application_id: number; stage: string }>(`/pipeline/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ stage }),
    }),
  pipelineIcs: () => request<{ ics: string; count: number }>("/pipeline/ics"),
  copilot: (message: string) =>
    request<{ answer: string; tool_calls: string[]; needs_confirmation: boolean }>("/copilot", {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
  insights: () => request<Insights>("/insights"),
  settings: () => request<Record<string, unknown>>("/settings"),
  patchSettings: (body: Record<string, unknown>) =>
    request<{ ok: boolean }>("/settings", { method: "PATCH", body: JSON.stringify(body) }),
  sources: () => request<{ sources: SourceInfo[]; jobspy_notice: string }>("/sources"),
  toggleSource: (id: string, enabled: boolean) =>
    request<{ id: string; enabled: boolean }>(`/sources/${id}/toggle`, {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  providers: () =>
    request<{ mode: string; privacy_mode: string; configured_providers: Record<string, string>; tasks: Record<string, string[]> }>(
      "/providers",
    ),
  doctor: () => request<{ ok: boolean; counts: Record<string, number>; checks: Check[] }>("/doctor"),
  agents: () => request<AgentInfo[]>("/agents"),
  profile: () =>
    request<{
      mode: string;
      profile: Record<string, unknown>;
      preferences?: Preferences;
      json_resume?: Record<string, unknown>;
      resumes: Array<{ id: number; label: string; is_base: boolean }>;
    }>("/profile"),
  saveProfile: (body: { prefs: Preferences; json_resume?: Record<string, unknown> | null }) =>
    request<{ ok: boolean; mode: string }>("/profile", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  uploadResume: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    const response = await fetch(`${BASE}/resume`, { method: "POST", body: form });
    if (!response.ok) throw new ApiError(response.status, "Upload failed");
    return (await response.json()) as { ok: boolean; format: string; enriched: Record<string, unknown> };
  },
  testNotification: (channel: string) =>
    request<{ ok: boolean; detail?: string }>("/notifications/test", {
      method: "POST",
      body: JSON.stringify({ channel }),
    }),
  exportAll: () => request<Record<string, unknown>>("/export"),
  deleteAll: () => request<{ ok: boolean; removed: Record<string, number> }>("/data", { method: "DELETE" }),
};

/** Subscribe to the SSE event stream. Returns an unsubscribe function. */
export function subscribeEvents(onEvent: (event: AgentEvent) => void): () => void {
  const source = new EventSource(`${BASE}/events`);
  source.onmessage = (message) => {
    try {
      onEvent(JSON.parse(message.data) as AgentEvent);
    } catch {
      /* ignore malformed frames */
    }
  };
  source.onerror = () => {
    // EventSource reconnects on its own; nothing to do here.
  };
  return () => source.close();
}
