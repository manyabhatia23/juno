// Typed REST client for the Agora backend. Base path is '/api' (proxied to the
// FastAPI server in dev, served same-origin in production).

const BASE = '/api';

/**
 * Error raised for any non-2xx API response. Carries the HTTP status and the
 * parsed `detail` string from the JSON error body when available.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

// ---------------------------------------------------------------------------
// Contract types
// ---------------------------------------------------------------------------

export interface PersonaCounts {
  active: number;
  draft: number;
  rejected: number;
}

export interface Status {
  evidence: number;
  briefs: number;
  personas: PersonaCounts;
  studies: number;
  transcripts: number;
  themes: number;
  reports: number;
  deliverables: number;
  pulses: number;
  project: string;
  company: string | null;
  auto_prime: boolean;
}

export interface BriefSummary {
  id: string;
  company: string;
  created_at: string;
  mode: string;
}

export interface Brief {
  id: string;
  company: string;
  markdown: string;
  created_at: string;
  meta: Record<string, unknown>;
}

export interface Calibration {
  adherence?: number;
  consistency?: number;
  sycophancy_ok?: boolean;
  passed?: boolean;
  notes?: string;
}

export type PersonaStatus = 'active' | 'draft' | 'rejected';

export interface PersonaSummary {
  id: string;
  name: string;
  status: PersonaStatus;
  version: number;
  segment_name: string | null;
  occupation: string | null;
  age: number | null;
  calibration: Calibration | null;
}

export interface Persona extends PersonaSummary {
  profile: Record<string, unknown>;
  provenance: string[];
}

// Background persona-priming status (GET/POST /personas/prime).
export type PrimeState = 'no_brief' | 'ready' | 'priming' | 'capped' | 'needed' | 'failed';

export interface PrimeStatus {
  state: PrimeState;
  active: number;
  draft: number;
  rejected: number;
  total: number;
  target: number;
  max_total: number;
  job_id: string | null;
  auto_prime: boolean;
  // Present only when state is 'failed': the background primer's last error.
  error?: string;
}

export type ChatRole = 'moderator' | 'persona';

export interface ChatTurn {
  role: ChatRole;
  text: string;
}

export interface ChatRequest {
  turns: ChatTurn[];
  message: string;
}

export interface ChatResponse {
  reply: string;
  turns: ChatTurn[];
}

export interface StudySummary {
  id: string;
  kind: string;
  goal: string;
  status: string;
  created_at: string;
  persona_count: number;
  transcript_count: number;
  has_report: boolean;
}

export interface Study {
  id: string;
  kind: string;
  goal: string;
  status: string;
  created_at: string;
  persona_count: number;
  transcript_count: number;
  has_report: boolean;
  [key: string]: unknown;
}

export interface Transcript {
  id: string;
  persona_id: string;
  persona_name: string;
  turns: ChatTurn[];
  status: string;
}

export interface StudyDetail {
  study: Study;
  transcripts: Transcript[];
}

export interface ThemeQuote {
  persona_id: string;
  transcript_id: string;
  turn_idx: number;
  text: string;
}

export interface Theme {
  id: string;
  label: string;
  description: string;
  support: number;
  agreement: number;
  quotes: ThemeQuote[];
}

export interface Report {
  id: string;
  markdown: string;
  created_at: string;
}

export type Verdict = 'PASS' | 'WARN' | 'BLOCK';

export interface DeliverableSummary {
  id: string;
  kind: string;
  created_at: string;
  verdict: Verdict | string;
  composite: number;
  revision_of: string | null;
}

export interface Deliverable extends DeliverableSummary {
  markdown: string;
  gate: Record<string, unknown>;
  meta: Record<string, unknown>;
}

export interface PulseSummary {
  id: string;
  query: string;
  window_days: number;
  created_at: string;
  total_relevant: number;
  directional: boolean;
}

export interface Pulse extends PulseSummary {
  stats: Record<string, unknown>;
  markdown: string;
}

export type JobStatus = 'running' | 'completed' | 'failed';

export interface Job {
  id: string;
  argv: string[];
  status: JobStatus;
  returncode: number | null;
  output_tail: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface CreateJobResponse {
  id: string;
  argv: string[];
  status: JobStatus;
}

// ---------------------------------------------------------------------------
// Core fetch helpers
// ---------------------------------------------------------------------------

async function parseError(res: Response): Promise<never> {
  let detail = res.statusText;
  try {
    const body = (await res.json()) as { detail?: string };
    if (body && typeof body.detail === 'string') {
      detail = body.detail;
    }
  } catch {
    // Non-JSON error body; keep statusText.
  }
  throw new ApiError(res.status, detail);
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    return parseError(res);
  }
  return (await res.json()) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    return parseError(res);
  }
  return (await res.json()) as T;
}

// ---------------------------------------------------------------------------
// Endpoint wrappers
// ---------------------------------------------------------------------------

export const api = {
  getStatus: (): Promise<Status> => get<Status>('/status'),

  listBriefs: (): Promise<BriefSummary[]> => get<BriefSummary[]>('/briefs'),
  getBriefLatest: (): Promise<Brief> => get<Brief>('/briefs/latest'),
  getBrief: (id: string): Promise<Brief> => get<Brief>(`/briefs/${encodeURIComponent(id)}`),

  listPersonas: (status?: PersonaStatus): Promise<PersonaSummary[]> => {
    const suffix = status ? `?status=${encodeURIComponent(status)}` : '';
    return get<PersonaSummary[]>(`/personas${suffix}`);
  },
  getPersona: (id: string): Promise<Persona> => get<Persona>(`/personas/${encodeURIComponent(id)}`),
  chat: (id: string, req: ChatRequest): Promise<ChatResponse> =>
    post<ChatResponse>(`/personas/${encodeURIComponent(id)}/chat`, req),
  getPrimeStatus: (): Promise<PrimeStatus> => get<PrimeStatus>('/personas/prime'),
  prime: (): Promise<PrimeStatus> => post<PrimeStatus>('/personas/prime', {}),

  listStudies: (): Promise<StudySummary[]> => get<StudySummary[]>('/studies'),
  getStudy: (id: string): Promise<StudyDetail> =>
    get<StudyDetail>(`/studies/${encodeURIComponent(id)}`),
  getStudyThemes: (id: string): Promise<Theme[]> =>
    get<Theme[]>(`/studies/${encodeURIComponent(id)}/themes`),
  getStudyReport: (id: string): Promise<Report> =>
    get<Report>(`/studies/${encodeURIComponent(id)}/report`),

  listDeliverables: (): Promise<DeliverableSummary[]> =>
    get<DeliverableSummary[]>('/deliverables'),
  getDeliverable: (id: string): Promise<Deliverable> =>
    get<Deliverable>(`/deliverables/${encodeURIComponent(id)}`),

  listPulses: (): Promise<PulseSummary[]> => get<PulseSummary[]>('/pulses'),
  getPulse: (id: string): Promise<Pulse> => get<Pulse>(`/pulses/${encodeURIComponent(id)}`),

  listJobs: (): Promise<Job[]> => get<Job[]>('/jobs'),
  getJob: (id: string): Promise<Job> => get<Job>(`/jobs/${encodeURIComponent(id)}`),
  createJob: (argv: string[]): Promise<CreateJobResponse> =>
    post<CreateJobResponse>('/jobs', { argv }),
};
