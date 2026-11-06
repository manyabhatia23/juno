// Talking to the team from any room: POST /api/ask with the room whose agent
// should answer, and the one action a room can take on what you said.

import { useMutation, useQueryClient, type UseMutationResult } from '@tanstack/react-query';
import type { SceneKind } from '../world/rooms';

export type AgentAction = { kind: 'rework_personas' | 'edit_content'; angle: string };

export interface AgentAnswer {
  answer: string;
  /** The room where you can go further, if any. */
  room: Exclude<SceneKind, 'atrium'> | null;
  /** Who answered (a room id; 'atrium' is Juno). */
  agent: SceneKind;
  sources: { id: string; title: string; url: string | null }[];
  action: AgentAction | null;
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const data = (await res.json()) as { detail?: unknown };
      if (typeof data.detail === 'string') detail = data.detail;
    } catch {
      // Keep the status line.
    }
    const error = new Error(detail) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }
  return (await res.json()) as T;
}

export function useAskAgent(): UseMutationResult<
  AgentAnswer,
  Error,
  { question: string; room: SceneKind }
> {
  return useMutation({
    mutationFn: ({ question, room }) =>
      postJson<AgentAnswer>('/ask', { question, room: room === 'atrium' ? null : room }),
  });
}

/**
 * Ask the Agora to rework the customers around an angle. Resolves to 'started'
 * when the server took the job, or 'unavailable' when this build has no
 * rework endpoint yet (the caller then sends you to the Customers page).
 */
export function useReworkPersonas(): UseMutationResult<'started' | 'unavailable', Error, string> {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (angle: string) => {
      try {
        await postJson('/personas/rework', { angle });
        return 'started' as const;
      } catch (error) {
        const status = (error as { status?: number }).status;
        if (status === 404 || status === 405) return 'unavailable' as const;
        throw error;
      }
    },
    onSuccess: () => {
      void client.invalidateQueries();
    },
  });
}

// Open the chat from anywhere (the home hero's "Talk to the team").
const OPEN_EVENT = 'juno-open-chat';

export function openTeamChat(): void {
  window.dispatchEvent(new CustomEvent(OPEN_EVENT));
}

export function onOpenTeamChat(handler: () => void): () => void {
  window.addEventListener(OPEN_EVENT, handler);
  return () => window.removeEventListener(OPEN_EVENT, handler);
}
