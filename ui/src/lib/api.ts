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
  // Count of synthetic-vs-real distribution comparisons on record. Optional so
  // the client stays forward-compatible with backends that predate validation.
  validation_count?: number;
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

export type PersonaStatus = 'active' | 'draft' | 'rejected' | 'retired';

export interface PersonaSummary {
  id: string;
  name: string;
  status: PersonaStatus;
  version: number;
  segment_name: string | null;
  occupation: string | null;
  age: number | null;
  calibration: Calibration | null;
  sources: PersonaSources | null;
}

// What a persona was built from, counted in code (GET /personas).
export interface PersonaSources {
  total: number;
  by_type: Record<string, number>;
  tiers: Record<string, number>;
  built_from: string;
  tier_mix: string;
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
  // Evidence the reply is based on (persona turns of saved chats only).
  evidence_ids?: string[];
}

export interface ChatRequest {
  turns: ChatTurn[];
  message: string;
  // Continue a saved conversation; omit to start a new one.
  chat_id?: string | null;
}

export interface ChatResponse {
  reply: string;
  turns: ChatTurn[];
  chat_id: string;
  evidence_ids: string[];
}

// GET /personas/:id/chat: the persona's most recent saved conversation.
export interface SavedChat {
  chat_id: string | null;
  turns: ChatTurn[];
}

// Panels (/panel): a round table transcript or a reaction wall.
export type PanelKind = 'table' | 'wall';

export interface PanelTurn {
  round: number;
  position: number;
  persona_id: string;
  persona_name: string;
  text: string;
}

export interface WallReaction {
  persona_id: string;
  persona_name: string;
  reaction?: string;
  objection?: string;
  would_share?: boolean;
  error?: string;
}

export interface WallSummary {
  responded: number;
  failed: number;
  would_share: number;
  would_not_share: number;
  share_rate: number | null;
  sharers: string[];
}

export interface WallResult {
  concept: string;
  reactions: WallReaction[];
  summary: WallSummary;
}

interface PanelBase {
  id: string;
  prompt: string;
  persona_ids: string[];
  created_at: string;
}

export type Panel =
  | (PanelBase & { kind: 'table'; result: PanelTurn[] })
  | (PanelBase & { kind: 'wall'; result: WallResult });

// Vera A/B tests (/abtest). Every number is computed server-side in code.
export interface ABObjection {
  persona: string;
  text: string;
  score: number;
}

export interface ABVariantResult {
  letter: string;
  text: string;
  rank: number | null;
  n: number;
  mean: number | null;
  spread: number | null;
  share_count: number;
  alienates: string[];
  objections: ABObjection[];
  reasons: ABObjection[];
}

export interface ABReadiness {
  tier: string;
  label: string;
  breadth: number;
  panel_size: number;
  reliability: number;
  capped: boolean;
  cap_reason: string;
}

export interface ABResult {
  label: string;
  variants: { letter: string; text: string }[];
  panel: { persona_id: string; persona_name: string }[];
  results: ABVariantResult[];
  readiness: ABReadiness;
}

export interface ABTestSummary {
  id: string;
  label: string;
  variants: string[];
  persona_ids: string[];
  created_at: string;
}

export interface ABTest extends ABTestSummary {
  result: ABResult;
  markdown: string;
}

export interface ABTestRequest {
  variants: string[];
  persona_ids: string[];
  label: string;
}

export interface PanelTableRequest {
  prompt: string;
  persona_ids: string[];
  rounds: number;
}

export interface PanelWallRequest {
  concept: string;
  persona_ids: string[];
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
  // Distinct personas actually interviewed (present in transcripts). This is the
  // breadth denominator for decision-readiness, not the enrolled roster.
  interviewed_persona_count: number;
  has_report: boolean;
  // Explicit research questions the study set out to answer, in order.
  research_questions: string[];
  // Per-question coverage: how many coded themes (synthetic findings) map to
  // each research question index.
  research_question_coverage: { index: number; question: string; theme_count: number }[];
  // Mapping state for findings -> questions. 'none' = no research questions;
  // 'unavailable' = mapping not computed yet (re-run the report); 'complete' =
  // findings have been mapped. Widened to string for forward compatibility.
  research_question_mapping: 'none' | 'unavailable' | 'complete' | string;
  // Indices (into research_questions) that drew zero synthetic findings. NULL
  // when mapping is not complete; a list only after a successful mapping ([]
  // means mapping ran and found no gaps).
  unanswered_research_questions: number[] | null;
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
  // Indices (into the owning study's research_questions) this theme maps to.
  research_question_ids: number[];
  // Goodhart-safe decision-readiness tier key: single | narrow | moderate | broad.
  decision_readiness: string;
  // Human label for the tier, e.g. "Broad panel signal".
  decision_readiness_label: string;
}

export interface Report {
  id: string;
  markdown: string;
  created_at: string;
}

/**
 * A synthetic-vs-real fidelity check: one question posed to both the simulated
 * panel and a real sample, compared with a two-sample t-test and a
 * Kolmogorov-Smirnov test.
 *
 * `same_distribution` reports only that the KS test failed to reject the null at
 * the chosen alpha. With small samples that is absence of evidence, NOT evidence
 * of a match: read it alongside `n_simulated`/`n_real` before trusting it. It is
 * never a claim that the simulation is "validated."
 */
export type ValidationVerdict = 'match' | 'mismatch' | 'insufficient_power' | string;

export interface Validation {
  id: string;
  project_id?: string;
  question: string;
  scale_min?: number;
  scale_max?: number;
  simulated_responses?: number[];
  real_responses?: number[];
  t_stat?: number;
  t_pvalue?: number;
  ks_stat?: number;
  ks_pvalue: number;
  same_distribution: boolean;
  n_simulated: number;
  n_real: number;
  verdict?: ValidationVerdict | null;
  interpretation?: string | null;
  effect_size?: number | null;
  created_at: string;
  meta?: Record<string, unknown>;
}

export type Verdict = 'PASS' | 'WARN' | 'BLOCK';

export interface DeliverableSummary {
  id: string;
  kind: string;
  created_at: string;
  // Headline signal: decision readiness gates whether the artifact can drive a
  // decision at all. "NOT USABLE" means a grounding/quantification floor failed
  // or a veto is open; "HYPOTHESIS ONLY" means a synthetic-persona-derived cap
  // applies. This is more load-bearing than the artifact-quality verdict below.
  decision_readiness: string;
  // Non-compensatory reasons the readiness tier was set (floors failed, vetoes
  // open, synthetic cap). Populated on the list DTO and the detail payload.
  decision_readiness_reasons: string[];
  // Artifact-quality verdict only. A PASS here never implies decision readiness.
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

// Nora's language bank: verbatim consumer phrases (GET /language).
export interface LanguagePhrase {
  id: string;
  evidence_id: string;
  text: string;
  sentiment: string;
  segment_id: string | null;
  segment_name: string | null;
  word_count: number;
  created_at: string;
}

// Nora's Instagram concepts (GET /concepts).
export interface Concept {
  id: string;
  persona_id: string;
  persona_name: string | null;
  brief_id: string;
  hook: string;
  caption: string;
  visual: string;
  format: string;
  phrase_ids: string[];
  created_at: string;
}

// The project's sources (GET /sources) and adding your own.
export interface SourceItem {
  id: string;
  title: string;
  source_type: string;
  url: string | null;
  domain: string | null;
  tier: string;
  captured_at: string;
  snippet: string;
}

export interface SourceList {
  total: number;
  accepts: string[];
  items: SourceItem[];
}

export interface UploadResult {
  files: { file: string; added: number; parsed?: number; error?: string }[];
  total: number;
}

export interface LinkResult {
  url: string;
  title: string;
  added: number;
  parts: number;
  total: number;
}

// Cleo's report on the persona interviews (GET/POST /persona-report).
export interface PersonaReport {
  company: string;
  created_at: string;
  summary: string;
  personas: {
    persona_id: string;
    name: string;
    headline: string;
    cares_about: string[];
    objections: string[];
    stance: string;
    quotes: string[];
    exchanges: number;
  }[];
  themes: { theme: string; personas: string[]; names: string[]; detail: string }[];
  recommendations: string[];
  exchanges: number;
}

export interface PersonaReportState {
  report: PersonaReport | null;
  personas_interviewed: number;
  exchanges: number;
}

// Nora's influencer collaboration ideas (GET/POST /collabs).
export interface CollabIdea {
  id: string;
  archetype: string;
  platform: string;
  follower_range: string;
  persona_ids: string[];
  persona_names: string[];
  why: string;
  evidence_ids: string[];
  formats: string[];
  hooks: string[];
  search: { label: string; url: string }[];
  named_creators: { name: string; evidence_id: string }[];
}

export interface Collabs {
  created_at: string | null;
  ideas: CollabIdea[];
}

// Juno's answer to a question about the research (POST /ask).
export interface JunoAnswer {
  answer: string;
  room: 'library' | 'agora' | 'scriptorium' | 'observatory' | 'archive' | null;
  sources: { id: string; title: string; url: string | null }[];
}

// A company's look, read from its website (GET/POST /brand).
export interface Brand {
  website?: string | null;
  name?: string | null;
  accent?: string | null;
  accent_text?: string | null;
  fonts?: string[];
  google_fonts?: string[];
  font_match?: string | null;
  logo?: string | null;
  image?: string | null;
  from_icon?: boolean;
  /** The second colour of the official logo (McDonald's yellow beside its red). */
  accent2?: string | null;
  error?: string;
}

// One company the UI knows about (GET /projects).
export interface ProjectSummary {
  id: string;
  company: string;
  active: boolean;
  evidence: number;
  personas: number;
  has_brief: boolean;
  job_id: string | null;
  job_status: JobStatus | null;
  created_at: string | null;
}

// The research as slides (GET /deck); numbers are counted server-side.
export interface ChartDatum {
  label: string;
  value: number;
}

export interface ChartSpec {
  type: 'bar' | 'donut' | 'compare' | 'line';
  title?: string;
  /** Story charts: the unit the values are in ("%", "$B"…). */
  unit?: string;
  data: (ChartDatum & { source?: string | null })[];
}

export interface DeckSlide {
  number: number;
  kind:
    | 'title'
    | 'bullets'
    | 'chart'
    | 'segments'
    | 'swot'
    | 'pestle'
    | 'forces'
    | 'scatter'
    | 'matrix'
    | 'voices'
    | 'abtest'
    | 'sources'
    | 'headline'
    | 'portfolio'
    | 'moments'
    | 'opportunities'
    | 'risks'
    | 'moves'
    | 'story'
    | 'people';
  title: string;
  /** How-this-was-built: the best sources, as short citations. */
  top_sources?: { label: string; url: string | null }[];
  /** Cover: the company's logo and a credited picture found on the web. */
  logo?: string | null;
  image?: WebImage | null;
  /** Headline: the recommended route, set apart. */
  callout?: string | null;
  /** Portfolio: product lines with photos. */
  products?: { name: string; description?: string | null; image: string | null; source_url: string; photo_of?: string | null }[];
  source_url?: string | null;
  /** Scatter: the company's own point, drawn in its colour. */
  highlight?: string;
  /** Scatter: why each brand sits where it does, and what the map tells us. */
  reasons?: Record<string, string>;
  takeaway?: string;
  /** Scatter: brand logos to draw as the points, by label. */
  logos?: Record<string, string>;
  /** The act the slide belongs to ("The strategy", "Appendix"…). */
  act?: string;
  /** Story: a pull quote for the "quote" layout. */
  quote?: { text: string; who?: string | null; source?: string | null } | null;
  /** Story: a small line-art spot drawing (app, store, drive-thru, family…). */
  illustration?: string | null;
  survey_note?: string | null;
  /** Moments: the dates coming up, worked out in code. */
  market?: string | null;
  /** Range: product-line categories with a photo and a few item names. */
  categories?: { name: string; items: string[]; image: string | null; source_url?: string | null }[];
  subtitle?: string;
  caption?: string;
  note?: string | null;
  facts?: { label: string; value: number }[];
  items?: unknown[];
  charts?: ChartSpec[];
  chart?: ChartSpec;
  quadrants?: Record<string, string[]>;
  factors?: { name: string; items: string[] }[];
  quotes?: string[];
  forces?: { name: string; intensity: 'low' | 'medium' | 'high' | 'unclear'; items: string[] }[];
  points?: { label: string; x: number; y: number; assumed?: boolean }[];
  x_axis?: string;
  y_axis?: string;
  cells?: { name: string; detail: string; items: string[] }[];
}

export interface Deck {
  company: string | null;
  /** The company's logo, shown small on every slide. */
  logo?: string | null;
  created_at: string | null;
  slides: DeckSlide[];
  /** Desk-research frameworks not drafted yet (deliverable kinds). */
  missing_frameworks?: string[];
  /** False while the background picture hunt is still running. */
  visuals_ready?: boolean;
  outdated?: boolean;
}

// A picture found on the web, with where it came from.
export interface WebImage {
  url: string;
  thumbnail?: string;
  title?: string;
  creator?: string | null;
  license?: string | null;
  source_url: string;
  provider?: string | null;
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

/** Download links Cleo hands out (served as attachments). */
export const exportUrls = {
  deck: `${BASE}/export/deck.pptx`,
  brief: `${BASE}/export/brief.docx`,
  personaReport: `${BASE}/export/persona-report.docx`,
  deliverable: (id: string) => `${BASE}/export/deliverables/${encodeURIComponent(id)}.docx`,
};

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
  getSavedChat: (id: string): Promise<SavedChat> =>
    get<SavedChat>(`/personas/${encodeURIComponent(id)}/chat`),

  listABTests: (): Promise<ABTestSummary[]> => get<ABTestSummary[]>('/abtest'),
  getABTest: (id: string): Promise<ABTest> => get<ABTest>(`/abtest/${encodeURIComponent(id)}`),
  runABTest: (req: ABTestRequest): Promise<ABTest> => post<ABTest>('/abtest', req),

  listPanels: (): Promise<Panel[]> => get<Panel[]>('/panel'),
  runPanelTable: (req: PanelTableRequest): Promise<Panel> => post<Panel>('/panel/table', req),
  runPanelWall: (req: PanelWallRequest): Promise<Panel> => post<Panel>('/panel/wall', req),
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

  listValidations: (): Promise<Validation[]> => get<Validation[]>('/validations'),
  getValidation: (id: string): Promise<Validation> =>
    get<Validation>(`/validations/${encodeURIComponent(id)}`),

  listLanguage: (): Promise<LanguagePhrase[]> => get<LanguagePhrase[]>('/language'),
  listConcepts: (): Promise<Concept[]> => get<Concept[]>('/concepts'),

  listProjects: (): Promise<ProjectSummary[]> => get<ProjectSummary[]>('/projects'),
  startProject: (company: string, market?: string | null, horizon?: string | null, focus?: string | null): Promise<ProjectSummary> =>
    post<ProjectSummary>('/projects', { company, market: market || null, horizon: horizon || null, focus: focus || null }),
  updateResearch: (horizon?: string | null): Promise<ProjectSummary> =>
    post<ProjectSummary>('/research/update', { horizon: horizon || null }),
  rangeLines: (company: string): Promise<{ lines: string[] }> =>
    get<{ lines: string[] }>(`/range-lines?company=${encodeURIComponent(company)}`),
  activateProject: (id: string): Promise<ProjectSummary> =>
    post<ProjectSummary>(`/projects/${encodeURIComponent(id)}/activate`, {}),
  getDeck: (): Promise<Deck> => get<Deck>('/deck'),
  getBrand: (): Promise<Brand> => get<Brand>('/brand'),
  ask: (question: string): Promise<JunoAnswer> => post<JunoAnswer>('/ask', { question }),
  getCollabs: (): Promise<Collabs> => get<Collabs>('/collabs'),
  listSources: (): Promise<SourceList> => get<SourceList>('/sources'),
  addLink: (url: string): Promise<LinkResult> => post<LinkResult>('/sources/link', { url }),
  uploadSources: async (files: File[]): Promise<UploadResult> => {
    const form = new FormData();
    files.forEach((file) => form.append('files', file));
    const res = await fetch(`${BASE}/sources/upload`, { method: 'POST', body: form });
    if (!res.ok) return parseError(res);
    return (await res.json()) as UploadResult;
  },
  getPersonaReport: (): Promise<PersonaReportState> => get<PersonaReportState>('/persona-report'),
  draftPersonaReport: (): Promise<PersonaReport> => post<PersonaReport>('/persona-report', {}),
  draftCollabs: (): Promise<Collabs> => post<Collabs>('/collabs', {}),
  learnBrand: (website?: string): Promise<Brand> => post<Brand>('/brand', { website: website ?? null }),

  listJobs: (): Promise<Job[]> => get<Job[]>('/jobs'),
  getJob: (id: string): Promise<Job> => get<Job>(`/jobs/${encodeURIComponent(id)}`),
  createJob: (argv: string[]): Promise<CreateJobResponse> =>
    post<CreateJobResponse>('/jobs', { argv }),
};
