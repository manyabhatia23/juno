// TanStack Query hooks and mutations wrapping the typed API client. Query keys
// are namespaced per resource so caches invalidate cleanly.

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query';
import { useEffect, useRef } from 'react';
import {
  api,
  type Analysis,
  type AnalyseBody,
  type Archetype,
  type Audience,
  type CustomerPage,
  type CustomerQuery,
  type FrozenAudience,
  type PanelMove,
  type PersonaHistory,
  type ReuseMode,
  type SampleEstimate,
  type SavedAudienceBody,
  type ABTest,
  type ABTestRequest,
  type ABTestSummary,
  type Brief,
  type BriefSummary,
  type ChatRequest,
  type Brand,
  type ChatResponse,
  type Collabs,
  type Concept,
  type CreateJobResponse,
  type Deck,
  type Deliverable,
  type DeliverableSummary,
  type Experiment,
  type ExperimentBody,
  type ExperimentCatalogue,
  type ExperimentSummary,
  type Job,
  type JunoAnswer,
  type LanguagePhrase,
  type Panel,
  type PanelTableRequest,
  type PanelWallRequest,
  type Persona,
  type PersonaStatus,
  type PersonaSummary,
  type PrimeState,
  type LinkResult,
  type PersonaReportState,
  type PrimeStatus,
  type ProjectSummary,
  type Pulse,
  type PulseSummary,
  type Report,
  type RunEstimate,
  type RunStarted,
  type Sample,
  type SampleBody,
  type SavedChat,
  type SourceList,
  type Status,
  type StudyDetail,
  type StudySummary,
  type Theme,
  type UploadResult,
  type Validation,
} from './api';

// Cache windows tuned per resource volatility.
const STALE_SHORT = 15_000;
const STALE_MEDIUM = 60_000;
const JOB_POLL_MS = 2_000;
const PRIME_POLL_MS = 2_500;

export const keys = {
  status: ['status'] as const,
  briefs: ['briefs'] as const,
  briefLatest: ['briefs', 'latest'] as const,
  personas: (status?: PersonaStatus) => ['personas', status ?? 'all'] as const,
  persona: (id: string) => ['personas', id] as const,
  prime: ['personas', 'prime'] as const,
  studies: ['studies'] as const,
  study: (id: string) => ['studies', id] as const,
  studyThemes: (id: string) => ['studies', id, 'themes'] as const,
  studyReport: (id: string) => ['studies', id, 'report'] as const,
  deliverables: ['deliverables'] as const,
  deliverable: (id: string) => ['deliverables', id] as const,
  pulses: ['pulses'] as const,
  pulse: (id: string) => ['pulses', id] as const,
  validations: ['validations'] as const,
  validation: (id: string) => ['validations', id] as const,
  savedChat: (id: string) => ['personas', id, 'chat'] as const,
  panels: ['panels'] as const,
  abtests: ['abtests'] as const,
  abtest: (id: string) => ['abtests', id] as const,
  projects: ['projects'] as const,
  deck: ['deck'] as const,
  brand: ['brand'] as const,
  collabs: ['collabs'] as const,
  personaReport: ['persona-report'] as const,
  sources: ['sources'] as const,
  language: ['language'] as const,
  concepts: ['concepts'] as const,
  jobs: ['jobs'] as const,
  job: (id: string) => ['jobs', id] as const,
  experimentCatalogue: ['experiments', 'catalogue'] as const,
  experiments: ['experiments'] as const,
  experiment: (id: string) => ['experiments', id] as const,
  runEstimate: (id: string) => ['experiments', id, 'estimate'] as const,
  analysis: (id: string, body: AnalyseBody) => ['experiments', id, 'analysis', body] as const,
  samples: ['samples'] as const,
  sample: (id: string) => ['samples', id] as const,
  sampleEstimate: (size: number, calibration: string, reuse: ReuseMode = 'none') =>
    ['samples', 'estimate', size, calibration, reuse] as const,
  customers: (query: CustomerQuery) => ['customers', query] as const,
  archetypes: ['customers', 'archetypes'] as const,
  personaHistory: (id: string) => ['customers', id, 'history'] as const,
  audiences: ['audiences'] as const,
  experimentAudience: (id: string) => ['experiments', id, 'audience'] as const,
  compatibleSamples: (size: number, calibration: string, angle: string | null) =>
    ['samples', 'compatible', size, calibration, angle ?? ''] as const,
};

export function useStatus(): UseQueryResult<Status> {
  return useQuery({
    queryKey: keys.status,
    queryFn: api.getStatus,
    staleTime: STALE_SHORT,
  });
}

export function useBriefs(): UseQueryResult<BriefSummary[]> {
  return useQuery({
    queryKey: keys.briefs,
    queryFn: api.listBriefs,
    staleTime: STALE_MEDIUM,
  });
}

export function useBriefLatest(): UseQueryResult<Brief> {
  return useQuery({
    queryKey: keys.briefLatest,
    queryFn: api.getBriefLatest,
    staleTime: STALE_MEDIUM,
  });
}

export function usePersonas(status?: PersonaStatus): UseQueryResult<PersonaSummary[]> {
  return useQuery({
    queryKey: keys.personas(status),
    queryFn: () => api.listPersonas(status),
    staleTime: STALE_MEDIUM,
  });
}

export function usePersona(id: string): UseQueryResult<Persona> {
  return useQuery({
    queryKey: keys.persona(id),
    queryFn: () => api.getPersona(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useStudies(): UseQueryResult<StudySummary[]> {
  return useQuery({
    queryKey: keys.studies,
    queryFn: api.listStudies,
    staleTime: STALE_MEDIUM,
  });
}

export function useStudy(id: string): UseQueryResult<StudyDetail> {
  return useQuery({
    queryKey: keys.study(id),
    queryFn: () => api.getStudy(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useStudyThemes(id: string): UseQueryResult<Theme[]> {
  return useQuery({
    queryKey: keys.studyThemes(id),
    queryFn: () => api.getStudyThemes(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useStudyReport(id: string): UseQueryResult<Report> {
  return useQuery({
    queryKey: keys.studyReport(id),
    queryFn: () => api.getStudyReport(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useDeliverables(): UseQueryResult<DeliverableSummary[]> {
  return useQuery({
    queryKey: keys.deliverables,
    queryFn: api.listDeliverables,
    staleTime: STALE_MEDIUM,
  });
}

export function useDeliverable(id: string): UseQueryResult<Deliverable> {
  return useQuery({
    queryKey: keys.deliverable(id),
    queryFn: () => api.getDeliverable(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function usePulses(): UseQueryResult<PulseSummary[]> {
  return useQuery({
    queryKey: keys.pulses,
    queryFn: api.listPulses,
    staleTime: STALE_MEDIUM,
  });
}

export function usePulse(id: string): UseQueryResult<Pulse> {
  return useQuery({
    queryKey: keys.pulse(id),
    queryFn: () => api.getPulse(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useValidations(): UseQueryResult<Validation[]> {
  return useQuery({
    queryKey: keys.validations,
    queryFn: api.listValidations,
    staleTime: STALE_MEDIUM,
  });
}

export function useValidation(id: string): UseQueryResult<Validation> {
  return useQuery({
    queryKey: keys.validation(id),
    queryFn: () => api.getValidation(id),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useJobs(): UseQueryResult<Job[]> {
  return useQuery({
    queryKey: keys.jobs,
    queryFn: api.listJobs,
    staleTime: 0,
    // Poll while any job is still running; otherwise stay idle.
    refetchInterval: (query) => {
      const jobs = query.state.data;
      const running = Array.isArray(jobs) && jobs.some((job) => job.status === 'running');
      return running ? JOB_POLL_MS : false;
    },
  });
}

export function useJob(id: string): UseQueryResult<Job> {
  return useQuery({
    queryKey: keys.job(id),
    queryFn: () => api.getJob(id),
    enabled: Boolean(id),
    staleTime: 0,
    refetchInterval: (query) => (query.state.data?.status === 'running' ? JOB_POLL_MS : false),
  });
}

export function useChat(personaId: string): UseMutationResult<ChatResponse, Error, ChatRequest> {
  return useMutation({
    mutationFn: (req: ChatRequest) => api.chat(personaId, req),
  });
}

// The persona's latest saved conversation, read once when the chat opens so a
// conversation resumes where it left off. Never refetched in the background:
// the chat page owns the live turns after that.
export function useSavedChat(personaId: string): UseQueryResult<SavedChat> {
  return useQuery({
    queryKey: keys.savedChat(personaId),
    queryFn: () => api.getSavedChat(personaId),
    enabled: Boolean(personaId),
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
}

export function useProjects(): UseQueryResult<ProjectSummary[]> {
  return useQuery({
    queryKey: keys.projects,
    queryFn: api.listProjects,
    staleTime: STALE_SHORT,
    // Keep polling while any company is still being researched.
    refetchInterval: (query) =>
      query.state.data?.some((p) => p.job_status === 'running') ? 4_000 : false,
  });
}

// Switching or starting a company changes what every endpoint returns, so the
// whole cache is dropped and refetched.
export function useStartProject(): UseMutationResult<
  ProjectSummary,
  Error,
  { company: string; market?: string | null; horizon?: string | null; focus?: string | null }
> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ company, market, horizon, focus }) => api.startProject(company, market, horizon, focus),
    onSuccess: () => {
      void client.resetQueries();
    },
  });
}

export function useActivateProject(): UseMutationResult<ProjectSummary, Error, string> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.activateProject(id),
    onSuccess: () => {
      void client.resetQueries();
    },
  });
}

export function useSources(): UseQueryResult<SourceList> {
  return useQuery({ queryKey: keys.sources, queryFn: api.listSources, staleTime: STALE_SHORT });
}

// New sources change counts everywhere (status, deck, word cloud), so refresh all.
export function useUploadSources(): UseMutationResult<UploadResult, Error, File[]> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (files: File[]) => api.uploadSources(files),
    onSuccess: () => {
      void client.invalidateQueries();
    },
  });
}

export function useAddLink(): UseMutationResult<LinkResult, Error, string> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => api.addLink(url),
    onSuccess: () => {
      void client.invalidateQueries();
    },
  });
}

export function usePersonaReport(): UseQueryResult<PersonaReportState> {
  return useQuery({ queryKey: keys.personaReport, queryFn: api.getPersonaReport, staleTime: STALE_SHORT });
}

export function useDraftPersonaReport(): UseMutationResult<unknown, Error, void> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api.draftPersonaReport(),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.personaReport });
    },
  });
}

export function useCollabs(): UseQueryResult<Collabs> {
  return useQuery({ queryKey: keys.collabs, queryFn: api.getCollabs, staleTime: STALE_MEDIUM });
}

export function useDraftCollabs(): UseMutationResult<Collabs, Error, void> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api.draftCollabs(),
    onSuccess: (data) => client.setQueryData(keys.collabs, data),
  });
}

export function useAskJuno(): UseMutationResult<JunoAnswer, Error, string> {
  return useMutation({ mutationFn: (question: string) => api.ask(question) });
}

export function useBrand(): UseQueryResult<Brand> {
  return useQuery({ queryKey: keys.brand, queryFn: api.getBrand, staleTime: STALE_MEDIUM });
}

export function useLearnBrand(): UseMutationResult<Brand, Error, string | undefined> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (website?: string) => api.learnBrand(website),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.brand });
    },
  });
}

export function useDeck(): UseQueryResult<Deck> {
  return useQuery({
    queryKey: keys.deck,
    queryFn: api.getDeck,
    staleTime: STALE_MEDIUM,
    // Pictures are hunted in the background; check back until they land.
    refetchInterval: (query) =>
      query.state.data?.slides.length && query.state.data.visuals_ready === false ? 5000 : false,
  });
}

export function useLanguage(): UseQueryResult<LanguagePhrase[]> {
  return useQuery({
    queryKey: keys.language,
    queryFn: api.listLanguage,
    staleTime: STALE_MEDIUM,
  });
}

export function useConcepts(): UseQueryResult<Concept[]> {
  return useQuery({
    queryKey: keys.concepts,
    queryFn: api.listConcepts,
    staleTime: STALE_MEDIUM,
  });
}

export function useABTests(): UseQueryResult<ABTestSummary[]> {
  return useQuery({
    queryKey: keys.abtests,
    queryFn: api.listABTests,
    staleTime: STALE_SHORT,
  });
}

export function useABTest(id: string | null): UseQueryResult<ABTest> {
  return useQuery({
    queryKey: keys.abtest(id ?? ''),
    queryFn: () => api.getABTest(id ?? ''),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useRunABTest(): UseMutationResult<ABTest, Error, ABTestRequest> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (req: ABTestRequest) => api.runABTest(req),
    onSuccess: (test) => {
      client.setQueryData(keys.abtest(test.id), test);
      void client.invalidateQueries({ queryKey: keys.abtests });
    },
  });
}

export function usePanels(): UseQueryResult<Panel[]> {
  return useQuery({
    queryKey: keys.panels,
    queryFn: api.listPanels,
    staleTime: STALE_SHORT,
  });
}

export function usePanelTable(): UseMutationResult<Panel, Error, PanelTableRequest> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (req: PanelTableRequest) => api.runPanelTable(req),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.panels });
    },
  });
}

export function usePanelWall(): UseMutationResult<Panel, Error, PanelWallRequest> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (req: PanelWallRequest) => api.runPanelWall(req),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.panels });
    },
  });
}

export function useCreateJob(): UseMutationResult<CreateJobResponse, Error, string[]> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (argv: string[]) => api.createJob(argv),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.jobs });
    },
  });
}

export function usePrimeStatus(): UseQueryResult<PrimeStatus> {
  return useQuery({
    queryKey: keys.prime,
    queryFn: api.getPrimeStatus,
    staleTime: 0,
    // Poll while a round is in flight, or while the server (auto-prime on) is
    // still working toward target; otherwise stay idle.
    refetchInterval: (query) => {
      const status = query.state.data;
      if (!status) return false;
      if (status.state === 'priming') return PRIME_POLL_MS;
      if (status.state === 'needed' && status.auto_prime) return PRIME_POLL_MS;
      return false;
    },
  });
}

/**
 * Observe background priming app-wide: returns the current status and refreshes
 * the persona lists and status counts whenever the prime state, active-persona
 * count, or total-persona count moves (covering capped rounds and rejected
 * personas, not just newly activated ones), so the persona list never goes
 * stale after a round completes without a manual reload. Observe-only;
 * the server owns launching rounds.
 */
export function usePrimeWatcher(): PrimeStatus | undefined {
  const client = useQueryClient();
  const { data } = usePrimeStatus();
  const lastState = useRef<PrimeState | null>(null);
  const lastActive = useRef<number | null>(null);
  const lastTotal = useRef<number | null>(null);
  useEffect(() => {
    if (!data) return;
    const hasPrev = lastState.current !== null;
    if (
      hasPrev &&
      (data.state !== lastState.current ||
        data.active !== lastActive.current ||
        data.total !== lastTotal.current)
    ) {
      void client.invalidateQueries({ queryKey: ['personas'] });
      void client.invalidateQueries({ queryKey: keys.status });
    }
    lastState.current = data.state;
    lastActive.current = data.active;
    lastTotal.current = data.total;
  }, [data, client]);
  return data;
}


// ---------------------------------------------------------------------------
// Vera's experiments
// ---------------------------------------------------------------------------

const EXPERIMENT_POLL_MS = 3_000;

export function useExperimentCatalogue(): UseQueryResult<ExperimentCatalogue> {
  return useQuery({
    queryKey: keys.experimentCatalogue,
    queryFn: api.getExperimentCatalogue,
    staleTime: Infinity,
  });
}

export function useExperiments(): UseQueryResult<ExperimentSummary[]> {
  return useQuery({
    queryKey: keys.experiments,
    queryFn: api.listExperiments,
    staleTime: STALE_SHORT,
    // Keep a running experiment's card fresh while the job works.
    refetchInterval: (query) =>
      query.state.data?.some((e) => e.status === 'running') ? EXPERIMENT_POLL_MS : false,
  });
}

export function useExperiment(id: string | null): UseQueryResult<Experiment> {
  return useQuery({
    queryKey: keys.experiment(id ?? ''),
    queryFn: () => api.getExperiment(id ?? ''),
    enabled: Boolean(id),
    staleTime: STALE_SHORT,
    refetchInterval: (query) =>
      query.state.data?.status === 'running' ? EXPERIMENT_POLL_MS : false,
  });
}

export function useCreateExperiment(): UseMutationResult<Experiment, Error, ExperimentBody> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.createExperiment,
    onSuccess: () => void client.invalidateQueries({ queryKey: keys.experiments }),
  });
}

export function useUpdateExperiment(
  id: string,
): UseMutationResult<Experiment, Error, ExperimentBody> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: ExperimentBody) => api.updateExperiment(id, body),
    onSuccess: (experiment) => {
      client.setQueryData(keys.experiment(id), experiment);
      void client.invalidateQueries({ queryKey: keys.experiments });
      void client.invalidateQueries({ queryKey: keys.runEstimate(id) });
    },
  });
}

export function useDeleteExperiment(): UseMutationResult<{ deleted: string }, Error, string> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.deleteExperiment,
    onSuccess: () => void client.invalidateQueries({ queryKey: keys.experiments }),
  });
}

export function useRunEstimate(id: string | null): UseQueryResult<RunEstimate> {
  return useQuery({
    queryKey: keys.runEstimate(id ?? ''),
    queryFn: () => api.getRunEstimate(id ?? ''),
    enabled: Boolean(id),
    staleTime: STALE_SHORT,
  });
}

export function useRunExperiment(id: string): UseMutationResult<RunStarted, Error, void> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api.runExperiment(id),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.experiment(id) });
      void client.invalidateQueries({ queryKey: keys.experiments });
    },
  });
}

export function useUploadVariantImage(
  id: string,
): UseMutationResult<Experiment, Error, { letter: string; file: File }> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ letter, file }) => api.uploadVariantImage(id, letter, file),
    onSuccess: (experiment) => {
      client.setQueryData(keys.experiment(id), experiment);
      void client.invalidateQueries({ queryKey: keys.runEstimate(id) });
    },
  });
}

/** Recompute the analysis from stored responses. Never calls a model. */
export function useAnalysis(
  id: string | null,
  body: AnalyseBody,
  enabled = true,
): UseQueryResult<Analysis> {
  return useQuery({
    queryKey: keys.analysis(id ?? '', body),
    queryFn: () => api.analyseExperiment(id ?? '', body),
    enabled: Boolean(id) && enabled,
    staleTime: STALE_MEDIUM,
    placeholderData: (previous) => previous,
  });
}

export function useSamples(): UseQueryResult<Sample[]> {
  return useQuery({
    queryKey: keys.samples,
    queryFn: api.listSamples,
    staleTime: STALE_SHORT,
    refetchInterval: (query) =>
      query.state.data?.some((s) => s.status === 'building') ? EXPERIMENT_POLL_MS : false,
  });
}

export function useCreateSample(): UseMutationResult<
  { sample: Sample; job_id: string },
  Error,
  SampleBody
> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.createSample,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.samples });
      void client.invalidateQueries({ queryKey: keys.jobs });
    },
  });
}

export function useSampleEstimate(
  size: number,
  calibration: string,
  reuse: ReuseMode = 'none',
): UseQueryResult<SampleEstimate> {
  return useQuery({
    queryKey: keys.sampleEstimate(size, calibration, reuse),
    queryFn: () => api.getSampleEstimate(size, calibration, reuse),
    staleTime: STALE_SHORT,
    placeholderData: (previous) => previous,
  });
}

// ------------------------------------------------------------------ customers

export function useCustomers(query: CustomerQuery): UseQueryResult<CustomerPage> {
  return useQuery({
    queryKey: keys.customers(query),
    queryFn: () => api.listCustomers(query),
    staleTime: STALE_SHORT,
    placeholderData: (previous) => previous,
  });
}

export function useArchetypes(): UseQueryResult<Archetype[]> {
  return useQuery({
    queryKey: keys.archetypes,
    queryFn: api.listArchetypes,
    staleTime: STALE_MEDIUM,
  });
}

export function usePersonaHistory(id: string | null): UseQueryResult<PersonaHistory> {
  return useQuery({
    queryKey: keys.personaHistory(id ?? ''),
    queryFn: () => api.getPersonaHistory(id ?? ''),
    enabled: Boolean(id),
    staleTime: STALE_SHORT,
  });
}

// Add a respondent to the interactive panel, or take one back out. Every
// persona list, the square and the explorer refresh afterwards.
export function useSetPanel(): UseMutationResult<PanelMove, Error, { id: string; panel: boolean }> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, panel }) => api.setPanel(id, panel),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['personas'] });
      void client.invalidateQueries({ queryKey: ['customers'] });
      void client.invalidateQueries({ queryKey: keys.status });
    },
  });
}

export function useAudiences(): UseQueryResult<Audience[]> {
  return useQuery({
    queryKey: keys.audiences,
    queryFn: api.listAudiences,
    staleTime: STALE_SHORT,
    refetchInterval: (query) =>
      query.state.data?.some((s) => s.status === 'building') ? EXPERIMENT_POLL_MS : false,
  });
}

function useAudienceMutation<TArgs>(
  fn: (args: TArgs) => Promise<unknown>,
): UseMutationResult<unknown, Error, TArgs> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.audiences });
      void client.invalidateQueries({ queryKey: keys.samples });
      void client.invalidateQueries({ queryKey: ['customers'] });
    },
  });
}

export function useCreateAudience(): UseMutationResult<unknown, Error, SavedAudienceBody> {
  return useAudienceMutation((body: SavedAudienceBody) => api.createAudience(body));
}

export function useUpdateAudience(): UseMutationResult<unknown, Error, { id: string; body: SavedAudienceBody }> {
  return useAudienceMutation(({ id, body }: { id: string; body: SavedAudienceBody }) => api.updateAudience(id, body));
}

export function useDuplicateAudience(): UseMutationResult<unknown, Error, string> {
  return useAudienceMutation((id: string) => api.duplicateAudience(id));
}

export function useDeleteAudience(): UseMutationResult<unknown, Error, string> {
  return useAudienceMutation((id: string) => api.deleteAudience(id));
}

export function useExperimentAudience(id: string | null): UseQueryResult<FrozenAudience> {
  return useQuery({
    queryKey: keys.experimentAudience(id ?? ''),
    queryFn: () => api.getExperimentAudience(id ?? ''),
    enabled: Boolean(id),
    staleTime: STALE_MEDIUM,
  });
}

export function useCompatibleSamples(
  size: number,
  calibration: string,
  angle: string | null,
): UseQueryResult<Sample[]> {
  return useQuery({
    queryKey: keys.compatibleSamples(size, calibration, angle),
    queryFn: () => api.listCompatibleSamples(size, calibration, angle),
    staleTime: STALE_SHORT,
  });
}
