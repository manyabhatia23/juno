// Nora's finished posts and verified creators: types, endpoints and hooks.
// Photos, references and downloads cost nothing; asking Nora to revise posts
// uses the model (POST /api/posts/revise).

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from '@tanstack/react-query';
import { ApiError, type CollabIdea } from './api';
import { keys } from './queries';

const BASE = '/api';

export interface PostPhoto {
  url: string;
  thumbnail: string | null;
  title: string;
  creator: string | null;
  license: string | null;
  source_url: string;
  provider: string | null;
}

export interface Post {
  id: string;
  persona_id: string;
  persona_name: string | null;
  format: string;
  hook: string;
  caption: string;
  hashtags: string[];
  visual: string;
  phrase_ids: string[];
  image: PostPhoto | null;
  candidates: PostPhoto[];
  chosen: number;
  image_query: string | null;
  searched: boolean;
  references: { title: string; url: string; domain: string; evidence_id: string }[];
  searches: { label: string; url: string }[];
  revisions: number;
  nora_note: string | null;
  created_at: string;
}

export interface Revision {
  reply: string;
  changed: string[];
  posts: Post[];
}

export interface Creator {
  handle: string;
  name: string;
  followers: string | null;
  bio: string | null;
  url: string;
  photo: boolean;
  why: string;
  evidence_id: string | null;
  verified: boolean;
}

/** A collab idea with the real creators Nora suggested and Instagram confirmed. */
export type CollabWithCreators = CollabIdea & { creators?: Creator[] };

export const postUrls = {
  png: (id: string) => `${BASE}/posts/${encodeURIComponent(id)}/download.png`,
  caption: (id: string) => `${BASE}/posts/${encodeURIComponent(id)}/caption.txt`,
  creatorPhoto: (handle: string) => `${BASE}/creators/${encodeURIComponent(handle)}.jpg`,
};

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = (await res.json()) as { detail?: string };
      if (typeof data.detail === 'string') detail = data.detail;
    } catch {
      // Non-JSON error body; keep statusText.
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

const postKeys = {
  all: ['posts'] as const,
  one: (id: string) => ['posts', id] as const,
};

export function usePosts(): UseQueryResult<Post[]> {
  return useQuery({ queryKey: postKeys.all, queryFn: () => call<Post[]>('/posts') });
}

/** One post; the first view searches for its photo, so it may take a moment. */
export function usePost(id: string, enabled = true): UseQueryResult<Post> {
  return useQuery({
    queryKey: postKeys.one(id),
    queryFn: () => call<Post>(`/posts/${encodeURIComponent(id)}`),
    enabled: enabled && Boolean(id),
    staleTime: 5 * 60_000,
  });
}

function useStorePost() {
  const client = useQueryClient();
  return (post: Post) => {
    client.setQueryData(postKeys.one(post.id), post);
    client.setQueryData<Post[]>(postKeys.all, (list) =>
      list?.map((p) => (p.id === post.id ? post : p)),
    );
  };
}

export function useChoosePhoto(id: string): UseMutationResult<Post, Error, number> {
  const store = useStorePost();
  return useMutation({
    mutationFn: (index: number) => call<Post>(`/posts/${encodeURIComponent(id)}/photo`, { index }),
    onSuccess: store,
  });
}

export function useSearchPhoto(id: string): UseMutationResult<Post, Error, string> {
  const store = useStorePost();
  return useMutation({
    mutationFn: (query: string) => call<Post>(`/posts/${encodeURIComponent(id)}/search`, { query }),
    onSuccess: store,
  });
}

/** Tell Nora what to change; she rewrites the posts (uses AI credits). */
export function useRevisePosts(): UseMutationResult<
  Revision,
  Error,
  { feedback: string; ids?: string[] }
> {
  const store = useStorePost();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body) => call<Revision>('/posts/revise', body),
    onSuccess: (data) => {
      data.posts.forEach(store);
      void client.invalidateQueries({ queryKey: postKeys.all });
      void client.invalidateQueries({ queryKey: keys.concepts });
    },
  });
}
