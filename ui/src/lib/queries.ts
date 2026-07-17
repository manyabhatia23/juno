// TanStack Query hooks and mutations wrapping the typed API client. Query keys
// are namespaced per resource so caches invalidate cleanly.

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query';
import {
  api,
  type Brief,
  type BriefSummary,
  type ChatRequest,
  type ChatResponse,
  type CreateJobResponse,
  type Deliverable,
  type DeliverableSummary,
  type Job,
  type Persona,
  type PersonaStatus,
  type PersonaSummary,
  type Pulse,
  type PulseSummary,
  type Report,
  type Status,
  type StudyDetail,
  type StudySummary,
  type Theme,
} from './api';

// Cache windows tuned per resource volatility.
const STALE_SHORT = 15_000;
const STALE_MEDIUM = 60_000;
const JOB_POLL_MS = 2_000;

export const keys = {
  status: ['status'] as const,
  briefs: ['briefs'] as const,
  briefLatest: ['briefs', 'latest'] as const,
  personas: (status?: PersonaStatus) => ['personas', status ?? 'all'] as const,
  persona: (id: string) => ['personas', id] as const,
  studies: ['studies'] as const,
  study: (id: string) => ['studies', id] as const,
  studyThemes: (id: string) => ['studies', id, 'themes'] as const,
  studyReport: (id: string) => ['studies', id, 'report'] as const,
  deliverables: ['deliverables'] as const,
  deliverable: (id: string) => ['deliverables', id] as const,
  pulses: ['pulses'] as const,
  pulse: (id: string) => ['pulses', id] as const,
  jobs: ['jobs'] as const,
  job: (id: string) => ['jobs', id] as const,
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

export function useCreateJob(): UseMutationResult<CreateJobResponse, Error, string[]> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (argv: string[]) => api.createJob(argv),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.jobs });
    },
  });
}
