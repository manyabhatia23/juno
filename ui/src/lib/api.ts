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
  // Respondents built for experiments; never part of the square or panels.
  sample?: number;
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

export type PersonaStatus = 'active' | 'draft' | 'rejected' | 'retired' | 'sample';

// What a person is for: the interactive panel (square, chats, calls, round
// tables) or a respondent built for an experiment sample. A respondent joins
// the panel by promotion, which sets status active and keeps the role.
export type PersonaRole = 'panel' | 'respondent';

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
  role?: PersonaRole;
  origin?: string;
  kind?: string;
  in_panel?: boolean;
}

// ----------------------------------------------------------------- customers

// One row of the Customers explorer (GET /customers): enough to filter, sort
// and recognise a person without loading their full profile.
export interface CustomerRow {
  id: string;
  name: string;
  kind: string;
  role: PersonaRole;
  status: PersonaStatus;
  origin: string;
  origin_label: string;
  version: number;
  segment_id: string | null;
  segment_name: string | null;
  age: number | null;
  age_band: string | null;
  gender: string | null;
  residence: string | null;
  occupation: string | null;
  income: number | null;
  price_sensitivity: 'high' | 'medium' | 'low';
  decision_styles: string[];
  quote: string | null;
  calibration: Calibration;
  in_panel: boolean;
  participation: Partial<Record<'experiments' | 'studies' | 'panels' | 'ab_tests' | 'audiences' | 'chats', number>>;
  participation_total: number;
  created_at: string;
}

export interface FacetCount {
  key: string;
  label: string;
  count: number;
}

export interface CustomerFacets {
  segments: FacetCount[];
  roles: FacetCount[];
  statuses: FacetCount[];
  origins: FacetCount[];
  age_bands: FacetCount[];
  price_sensitivity: FacetCount[];
  in_panel: number;
  took_part: number;
}

export interface CustomerPage {
  total: number;
  offset: number;
  limit: number;
  items: CustomerRow[];
  facets: CustomerFacets;
}

export type CustomerSort = 'name' | 'age' | 'segment' | 'participation' | 'newest';

export interface CustomerQuery {
  q?: string;
  segment_id?: string[];
  role?: string[];
  status?: string[];
  origin?: string[];
  age_band?: string[];
  price?: string[];
  calibration?: 'passed' | 'failed' | 'not_run' | null;
  took_part?: 'any' | 'none' | null;
  /** Only the members of one audience (a built sample or a saved set). */
  audience_id?: string;
  sort?: CustomerSort;
  limit?: number;
  offset?: number;
}

export interface Counted {
  label: string;
  count: number;
}

// The aggregate sheet of a segment's synthetic members, computed in code.
export interface ArchetypeProfile {
  size: number;
  composition: { share: number | null; note: string };
  demographics: {
    age: { n: number; min: number | null; median: number | null; max: number | null; bands: Counted[] };
    gender: Counted[];
    regions: Counted[];
    cities: Counted[];
    income: { n: number; median: number | null; min: number | null; max: number | null; currency_note: string };
    education: Counted[];
    occupations: Counted[];
  };
  psychographics: {
    traits: Counted[];
    motivations: Counted[];
    barriers: Counted[];
    goals: Counted[];
    pains: Counted[];
    beliefs: Counted[];
  };
  buying: {
    price_sensitivity: { high: number; medium: number; low: number; note: string };
    decision_styles: Counted[];
    triggers: Counted[];
    time_to_buy: Counted[];
    behaviours: Counted[];
  };
  media: { channels: Counted[]; follows: Counted[]; favorite_brands: Counted[]; hobbies: Counted[] };
  preferences: { likes: Counted[]; dislikes: Counted[] };
  calibration: Partial<Record<'passed' | 'failed' | 'not run', number>>;
  coverage: Record<string, number>;
}

export interface Archetype {
  id: string;
  name: string;
  description: string;
  jtbd: string;
  share: number | null;
  share_note: string;
  size: number;
  in_panel: number;
  respondents: number;
  experiments: string[];
  profile: ArchetypeProfile;
}

export interface HistoryAnswer {
  variant: string;
  variant_name: string;
  primary_metric: string | null;
  value: number | null;
  measures: Record<string, number>;
  reason: string | null;
}

export interface HistoryEvent {
  kind: 'study' | 'panel' | 'ab_test' | 'experiment';
  id: string;
  title: string;
  subtitle: string;
  at: string | null;
  link: string;
  answers?: HistoryAnswer[];
}

export interface PersonaHistory {
  persona_id: string;
  events: HistoryEvent[];
  audiences: { id: string; label: string; kind: 'sample' | 'saved'; size: number; status: string }[];
  note: string;
}

export interface PanelMove {
  id: string;
  status: PersonaStatus;
  role: PersonaRole;
  in_panel: boolean;
}

// An audience (GET /audiences): a generated sample or a saved, hand-picked set.
export interface Audience extends Sample {
  present: number;
  editable: boolean;
  used_by: { id: string; name: string; status: string; snapshot: boolean }[];
  /** Present members by segment, computed from the rows. */
  composition?: { segment_id: string | null; name: string; count: number }[];
  /** How many present members are in the interactive panel. */
  in_panel?: number;
}

export interface SavedAudienceBody {
  label: string;
  description: string;
  persona_ids: string[];
}

export interface FrozenAudience {
  experiment_id: string;
  frozen: boolean;
  audience: {
    source: string;
    sample_id: string | null;
    label: string | null;
    kind: string | null;
    calibration: string | null;
    persona_ids: string[];
    versions: Record<string, number>;
  } | null;
  people: CustomerRow[];
  minimum: number;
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

// ---------------------------------------------------------------------------
// Vera's experiments (/experiments, /samples). Every number is computed
// server-side in code from stored responses; the dashboard never calls a model.
// ---------------------------------------------------------------------------

export type ExperimentStatus = 'draft' | 'running' | 'complete' | 'failed';
export type MetricType = 'binary' | 'continuous';
export type DesignKind = 'paired' | 'independent';

export interface MeasureSpec {
  key: string;
  label: string;
  type: MetricType;
  scale: [number, number] | null;
  question: string | null;
  unit: string;
  custom?: boolean;
}

export interface ObjectiveSpec {
  key: string;
  label: string;
  description: string;
  primary: string;
  measures: string[];
  caveat: string | null;
}

export interface ExperimentCatalogue {
  assumptions: Record<string, number>;
  objectives: ObjectiveSpec[];
  measures: Record<string, MeasureSpec>;
  designs: DesignKind[];
  directions: string[];
  calibration_modes: string[];
  audience_sources: string[];
  min_respondents: number;
  default_respondents: number;
  sample_presets: number[];
  min_variants: number;
  max_variants: number;
  max_repeats: number;
}

export interface CustomKpi {
  key: string;
  label: string;
  type: MetricType;
  question: string;
  scale?: [number, number] | null;
  unit?: string;
}

export interface ExperimentHypothesis {
  primary_metric: string;
  alpha: number;
  power: number;
  direction: string;
  threshold: number | null;
  kpis: CustomKpi[];
  values: Record<string, number>;
  statements?: { null: string; alternative: string } | null;
}

export interface ExperimentVariant {
  letter: string;
  name: string;
  text: string;
  image: string | null;
  image_description: string;
  cost_per_mille: number | null;
}

export interface ExperimentDesign {
  kind: DesignKind;
  variants: ExperimentVariant[];
  repeats: number;
  seed: number;
  randomise_order: boolean;
}

export interface ExperimentAudience {
  source: 'sample' | 'active' | 'ids';
  size: number;
  calibration: string;
  segments: { name: string; share: number }[];
  persona_ids: string[];
  sample_id: string | null;
  angle: string | null;
}

export interface ExperimentExecution {
  started_at: string | null;
  finished_at: string | null;
  respondents: number;
  calls_planned: number;
  calls_failed: number;
  vision: boolean;
  vision_note: string | null;
  assignment: Record<string, string[]>;
  measures: string[];
  estimate: RunEstimate | null;
  error?: string;
  // Who took part, frozen at execution (see GET /experiments/{id}/audience).
  audience?: FrozenAudience['audience'];
}

export interface ExperimentSummary {
  id: string;
  name: string;
  objective: string;
  status: ExperimentStatus;
  hypothesis: ExperimentHypothesis;
  design: ExperimentDesign;
  audience: ExperimentAudience;
  execution: ExperimentExecution | null;
  created_at: string;
  updated_at: string;
  problems: string[];
  // Set on the sample experiment served from a packaged fixture (id "sample").
  meta?: { sample?: string; brand?: string; note?: string; segment_names?: Record<string, string> };
}

export interface Experiment extends ExperimentSummary {
  result: Analysis | null;
  markdown: string | null;
}

export interface ExperimentBody {
  name: string;
  objective: string;
  hypothesis: Partial<ExperimentHypothesis>;
  design: Partial<Omit<ExperimentDesign, 'variants'>> & { variants: Partial<ExperimentVariant>[] };
  audience: Partial<ExperimentAudience>;
}

export interface CostEstimate {
  calls: number;
  usd: number | null;
  lines: { role: string; calls: number; model: string; usd: number | null }[];
  as_of: string;
  source: string;
  note: string;
}

export interface RunEstimate extends CostEstimate {
  respondents: number;
  vision: boolean;
  has_images: boolean;
  problems: string[];
  ready: boolean;
  status: ExperimentStatus;
}

export interface RunStarted {
  job_id: string;
  already_running: boolean;
  calls: number;
}

export interface Sample {
  id: string;
  label: string;
  size: number;
  persona_ids: string[];
  count: number;
  segments: { name: string; share: number }[];
  calibration: string;
  angle: string | null;
  status: 'building' | 'ready' | 'failed';
  created_at: string;
  meta: Record<string, unknown>;
  kind?: 'sample' | 'saved';
  description?: string;
  updated_at?: string;
}

// How a new sample treats people who already exist: build everyone fresh,
// fill from compatible existing people and generate only the shortfall, or
// use existing people only with no model call.
export type ReuseMode = 'none' | 'prefer' | 'only';

export interface SampleBody {
  label: string;
  size: number;
  segments: { name: string; share: number }[];
  calibration: string;
  angle: string | null;
  reuse?: ReuseMode;
  persona_ids?: string[];
}

export interface SampleEstimate extends CostEstimate {
  size: number;
  calibration: string;
  reused: number;
  personas_generated: number;
  reuse: { mode: ReuseMode; reused: number; to_generate: number; people: string[]; compatible?: number };
}

export interface AnalyseBody {
  variants?: string[] | null;
  segment_ids?: string[] | null;
  persona_ids?: string[] | null;
  metric?: string | null;
  alpha?: number | null;
  threshold?: number | null;
  assumptions?: Record<string, number>;
}

export interface EffectSize {
  name: string;
  value: number | null;
}

export interface Classification {
  statistical: boolean | null;
  practical: 'meaningful' | 'not_meaningful' | 'uncertain' | 'not_assessed';
  inconclusive: boolean;
  verdict: string;
}

export interface VariantSummary {
  letter: string;
  n: number;
  estimate: number | null;
  ci: [number, number] | null;
  rank: number | null;
  mean?: number | null;
  sd?: number | null;
  rate?: number | null;
  successes?: number;
  spread?: number | null;
}

export interface PairResult {
  a: string;
  b: string;
  n: number | number[];
  estimate: number | null;
  ci: [number, number] | null;
  bootstrap_ci: [number, number] | null;
  effect_size: EffectSize | null;
  p_value: number | null;
  adjusted_p: number | null;
  classification: Classification;
  test: Record<string, unknown>;
  companion: Record<string, unknown> | null;
}

export interface VsControl {
  variant: string;
  control: string;
  estimate: number | null;
  ci: [number, number] | null;
  p_value: number | null;
  adjusted_p: number | null;
  classification: Classification;
}

export interface Decision {
  highest: string | null;
  winner: string | null;
  status: 'supported' | 'partial' | 'inconclusive' | 'no_difference';
  reason: string;
}

export interface Comparison {
  selection: {
    pairwise: string;
    companion: string | null;
    omnibus: string | null;
    correction: string | null;
    rationale: string;
  };
  alpha: number;
  threshold: number | null;
  control: string;
  higher_is_better: boolean;
  variants: VariantSummary[];
  omnibus: { test: string; p_value: number | null; statistic?: number | null } | null;
  pairwise: PairResult[];
  vs_control: VsControl[];
  decision: Decision;
}

export interface DistributionPoint {
  value: number;
  label: string;
  count: number;
}

export interface SegmentRow {
  segment_id: string;
  segment: string;
  cells: Record<string, { n: number; estimate: number | null }>;
}

export interface MetricAnalysis {
  key: string;
  label: string;
  type: MetricType;
  scale: [number, number] | null;
  unit: string | null;
  custom: boolean;
  primary: boolean;
  comparison: Comparison | null;
  distribution: Record<string, DistributionPoint[]>;
  by_segment: SegmentRow[];
}

export interface RespondentVariant {
  measures: Record<string, number[]>;
  reasons: string[];
  errors: number;
  repeats: number;
}

export interface RespondentRow {
  persona_id: string;
  name: string;
  segment_id: string | null;
  segment: string | null;
  age: number | null;
  occupation: string | null;
  order: string[];
  variants: Record<string, RespondentVariant>;
}

export interface ProfitLine {
  measure: string;
  label: string;
  rate: number | null;
  value_per_outcome: number;
  value: number | null;
  ci: [number, number] | null;
  gross: number | null;
  cost: number;
  break_even_rate: number | null;
}

export interface ProfitRow {
  letter: string;
  gross_per_mille: number | null;
  cost_per_mille: number;
  net_per_mille: number | null;
  ci: [number, number] | null;
  lines: ProfitLine[];
  rank: number | null;
}

export interface Profitability {
  valued_measures: string[];
  per_mille: boolean;
  variants: ProfitRow[];
  best: string | null;
  note: string;
}

export interface CostBenefit {
  juno: {
    usd: number | null;
    lines: { item: string; calls: number; usd: number | null }[];
    respondents: number;
    time: string;
    prices_as_of: string;
  };
  traditional: {
    respondents: number;
    panel_only_usd: number;
    full_service_low_usd: number;
    full_service_high_usd: number;
    fielding_days: number;
    assumptions: Record<string, number>;
    sources: { figure: string; note: string; url: string; as_of: string }[];
  };
  note: string;
}

export interface Analysis {
  experiment_id: string;
  name: string;
  objective: string;
  objective_caveat: string | null;
  status: ExperimentStatus;
  plan: {
    primary_metric: string;
    alpha: number;
    threshold: number | null;
    direction: string;
    design: DesignKind;
    variants: string[];
    statements: { null: string; alternative: string } | null;
    power: number | null;
  };
  view: {
    variants: string[];
    segment_ids: string[];
    persona_ids: string[];
    metric: string;
    alpha: number;
    threshold: number | null;
  };
  exploratory: boolean;
  exploratory_reasons: string[];
  respondents_total: number;
  respondents_in_view: number;
  respondents: RespondentRow[];
  variants: Record<string, ExperimentVariant>;
  metrics: Record<string, MetricAnalysis>;
  primary: string;
  hypothesis_result: {
    test: string | null;
    test_label?: string;
    p_value: number | null;
    reject_null: boolean | null;
    statement: string;
  };
  decision: Decision;
  ranking: { by: string; label: string; order: string[] };
  profitability: Profitability | null;
  cost_benefit: CostBenefit;
  execution: ExperimentExecution | null;
  validation: { validated: boolean; note: string };
  simulation_note: string;
}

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

async function put<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    return parseError(res);
  }
  return (await res.json()) as T;
}

async function del<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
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
  experiment: (id: string) => `${BASE}/export/experiments/${encodeURIComponent(id)}.docx`,
};

/** Where a variant's uploaded creative is served from. */
export function variantImageUrl(experimentId: string, letter: string): string {
  return `${BASE}/experiments/${encodeURIComponent(experimentId)}/variants/${encodeURIComponent(letter)}/image`;
}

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

  getExperimentCatalogue: (): Promise<ExperimentCatalogue> =>
    get<ExperimentCatalogue>('/experiments/catalogue'),
  listExperiments: (): Promise<ExperimentSummary[]> => get<ExperimentSummary[]>('/experiments'),
  getExperiment: (id: string): Promise<Experiment> =>
    get<Experiment>(`/experiments/${encodeURIComponent(id)}`),
  createExperiment: (body: ExperimentBody): Promise<Experiment> =>
    post<Experiment>('/experiments', body),
  updateExperiment: (id: string, body: ExperimentBody): Promise<Experiment> =>
    put<Experiment>(`/experiments/${encodeURIComponent(id)}`, body),
  deleteExperiment: (id: string): Promise<{ deleted: string }> =>
    del<{ deleted: string }>(`/experiments/${encodeURIComponent(id)}`),
  getRunEstimate: (id: string): Promise<RunEstimate> =>
    get<RunEstimate>(`/experiments/${encodeURIComponent(id)}/estimate`),
  runExperiment: (id: string): Promise<RunStarted> =>
    post<RunStarted>(`/experiments/${encodeURIComponent(id)}/run`, {}),
  analyseExperiment: (id: string, body: AnalyseBody): Promise<Analysis> =>
    post<Analysis>(`/experiments/${encodeURIComponent(id)}/analyse`, body),
  uploadVariantImage: async (id: string, letter: string, file: File): Promise<Experiment> => {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(variantImageUrl(id, letter), { method: 'POST', body: form });
    if (!res.ok) return parseError(res);
    return (await res.json()) as Experiment;
  },
  listSamples: (): Promise<Sample[]> => get<Sample[]>('/samples'),
  getSample: (id: string): Promise<Sample> => get<Sample>(`/samples/${encodeURIComponent(id)}`),
  createSample: (body: SampleBody): Promise<{ sample: Sample; job_id: string }> =>
    post<{ sample: Sample; job_id: string }>('/samples', body),
  getSampleEstimate: (size: number, calibration: string, reuse: ReuseMode = 'none'): Promise<SampleEstimate> =>
    get<SampleEstimate>(
      `/samples/estimate?size=${size}&calibration=${encodeURIComponent(calibration)}&reuse=${reuse}`,
    ),

  listCustomers: (query: CustomerQuery): Promise<CustomerPage> => {
    const params = new URLSearchParams();
    if (query.q) params.set('q', query.q);
    for (const key of ['segment_id', 'role', 'status', 'origin', 'age_band', 'price'] as const) {
      for (const value of query[key] ?? []) params.append(key, value);
    }
    if (query.calibration) params.set('calibration', query.calibration);
    if (query.took_part) params.set('took_part', query.took_part);
    if (query.audience_id) params.set('audience_id', query.audience_id);
    if (query.sort) params.set('sort', query.sort);
    if (query.limit) params.set('limit', String(query.limit));
    if (query.offset) params.set('offset', String(query.offset));
    const suffix = params.toString();
    return get<CustomerPage>(`/customers${suffix ? `?${suffix}` : ''}`);
  },
  listArchetypes: (): Promise<Archetype[]> => get<Archetype[]>('/customers/archetypes'),
  getPersonaHistory: (id: string): Promise<PersonaHistory> =>
    get<PersonaHistory>(`/customers/${encodeURIComponent(id)}/history`),
  setPanel: (id: string, panel: boolean): Promise<PanelMove> =>
    post<PanelMove>(`/customers/${encodeURIComponent(id)}/panel`, { panel }),
  listAudiences: (): Promise<Audience[]> => get<Audience[]>('/audiences'),
  createAudience: (body: SavedAudienceBody): Promise<Audience> => post<Audience>('/audiences', body),
  updateAudience: (id: string, body: SavedAudienceBody): Promise<Audience> =>
    put<Audience>(`/audiences/${encodeURIComponent(id)}`, body),
  duplicateAudience: (id: string): Promise<Audience> =>
    post<Audience>(`/audiences/${encodeURIComponent(id)}/duplicate`, {}),
  deleteAudience: (id: string): Promise<{ deleted: string }> =>
    del<{ deleted: string }>(`/audiences/${encodeURIComponent(id)}`),
  getExperimentAudience: (id: string): Promise<FrozenAudience> =>
    get<FrozenAudience>(`/experiments/${encodeURIComponent(id)}/audience`),
  listCompatibleSamples: (size: number, calibration: string, angle: string | null): Promise<Sample[]> =>
    get<Sample[]>(
      `/samples/compatible?size=${size}&calibration=${encodeURIComponent(calibration)}${angle ? `&angle=${encodeURIComponent(angle)}` : ''}`,
    ),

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
