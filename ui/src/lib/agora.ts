// The Agora's own endpoints: where a persona came from, and reworking the
// square (rebuilding the customers, optionally around an angle the user gives).

import { useMutation, useQuery, useQueryClient, type UseMutationResult, type UseQueryResult } from '@tanstack/react-query';
import { useEffect } from 'react';
import { ApiError } from './api';
import { useJob } from './queries';

export interface PersonaSource {
  id: string;
  title: string;
  domain: string | null;
  url: string | null;
  source_type: string;
  tier: string;
  /** A short, paper-style label: "Form 8-K, McDonald's Corp, 2026 (sec.gov)". */
  citation?: string;
}

export interface ReworkResult {
  job_id: string;
  already_running: boolean;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      // keep statusText
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export function usePersonaSources(id: string | undefined): UseQueryResult<PersonaSource[]> {
  return useQuery({
    queryKey: ['persona-sources', id],
    queryFn: () => call<PersonaSource[]>(`/personas/${encodeURIComponent(id ?? '')}/sources`),
    enabled: Boolean(id),
    staleTime: 60_000,
  });
}

// A persona laid out as a poster (GET /api/personas/{id}/poster); sections the
// profile has nothing for are empty or null.
export interface PersonaPosterData {
  name: string;
  nickname: string | null;
  bio: string;
  demographics: { label: string; value: string }[];
  quote: string | null;
  motivations: { bold: string; rest: string }[];
  frustrations: { bold: string; rest: string }[];
  opinion: { title: string; text: string } | null;
  decision: { label: string; value: string }[];
  platforms: string[];
  follows: string[];
  media: string[];
  brands: string[];
  hobbies: string[];
}

export function usePersonaPoster(id: string | undefined): UseQueryResult<PersonaPosterData> {
  return useQuery({
    queryKey: ['persona-poster', id],
    queryFn: () => call<PersonaPosterData>(`/personas/${encodeURIComponent(id ?? '')}/poster`),
    enabled: Boolean(id),
    staleTime: 60_000,
  });
}

/** Rebuild the customers in the background; with an angle, around that angle. */
export function useReworkPersonas(): UseMutationResult<ReworkResult, Error, { angle?: string; n?: number }> {
  return useMutation({
    mutationFn: (body) => call<ReworkResult>('/personas/rework', { method: 'POST', body: JSON.stringify(body) }),
  });
}

/** Follow a rework job; refresh the personas when it ends. */
export function useReworkJob(jobId: string): { running: boolean; failed: boolean; done: boolean; error?: string } {
  const client = useQueryClient();
  const job = useJob(jobId);
  const status = job.data?.status;
  const done = status === 'completed';
  const failed = status === 'failed';
  useEffect(() => {
    if (done || failed) void client.invalidateQueries();
  }, [done, failed, client]);
  const tail = job.data?.output_tail?.trim().split('\n').pop();
  return { running: Boolean(jobId) && !done && !failed, failed, done, error: failed ? tail : undefined };
}
