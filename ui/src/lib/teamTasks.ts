// The team takes jobs from the group chat. "@Nora write 3 post ideas" is turned
// into a task here, by plain rules; nothing runs until the user says yes, since
// every task uses AI credits. Long tasks are background jobs and survive moving
// between pages. When one finishes, the agent says so and the app goes "ting".

import { api } from './api';
import type { SceneKind } from '../world/rooms';

export type Task =
  | { kind: 'research'; horizon: 'immediate' | 'overarching' | null }
  | { kind: 'rework'; angle: string }
  | { kind: 'posts' }
  | { kind: 'creators' }
  | { kind: 'revise'; feedback: string }
  | { kind: 'abtest'; variants: string[] }
  | { kind: 'report' }
  | { kind: 'lookup'; question: string };

export const AGENT_NAMES: { name: string; room: SceneKind; does: string }[] = [
  { name: 'Athena', room: 'library', does: 'Research and the presentation' },
  { name: 'Agora', room: 'agora', does: 'Your customers' },
  { name: 'Nora', room: 'scriptorium', does: 'Posts and creators' },
  { name: 'Vera', room: 'observatory', does: 'A/B tests' },
  { name: 'Cleo', room: 'archive', does: 'Reports' },
  { name: 'Juno', room: 'atrium', does: 'Anything else' },
];

export interface Message {
  room: SceneKind | null;
  text: string;
}

/** A message cut at each @mention, so one line can give several agents a job. */
export function splitMentions(text: string): Message[] {
  const names = AGENT_NAMES.map((a) => a.name).join('|');
  const parts = text.split(new RegExp(`@(${names})\\b[:,]?`, 'i'));
  if (parts.length === 1) return [{ room: null, text: text.trim() }];
  const out: Message[] = [];
  const lead = parts[0].trim();
  for (let i = 1; i < parts.length; i += 2) {
    const agent = AGENT_NAMES.find((a) => a.name.toLowerCase() === parts[i].toLowerCase());
    const said = parts[i + 1].trim().replace(/^(and|then)\s+/i, '');
    out.push({ room: agent?.room ?? null, text: [lead, said].filter(Boolean).join(' ') });
  }
  return out;
}

/** The job a message asks for, or null when it's a question to answer. */
export function parseTask(room: SceneKind, text: string): Task | null {
  const said = text.trim();
  // Every agent can go and check something for herself.
  if (room !== 'atrium' && /^(please\s+)?(check|confirm|verify|fact.?check|look up|look into|find out|research)\b/i.test(said)) {
    return { kind: 'lookup', question: said };
  }
  // A plain question gets an answer; "can you write…?" is still a request.
  if (said.endsWith('?') && !/^(can|could|would|will) you\b/i.test(said)) return null;
  if (room === 'library' && /\b(update|redo|refresh|re-?run|rewrite|rebuild|research)\b/i.test(said)) {
    const horizon = /\b(90|immediate|holiday|next few months|short.?term)\b/i.test(said)
      ? 'immediate'
      : /\b(overarching|long.?term|year)\b/i.test(said)
        ? 'overarching'
        : null;
    return { kind: 'research', horizon };
  }
  if (room === 'agora' && /\b(rework|rebuild|redo|refocus|new customers|make .*customers)\b/i.test(said)) {
    const angle = /\b(?:around|towards?|on|for)\s+(.+?)[.!?]*$/i.exec(said)?.[1] ?? '';
    return { kind: 'rework', angle };
  }
  if (room === 'scriptorium') {
    if (/\b(creators?|influencers?)\b/i.test(said) && /\b(suggest|find|pick|rethink|new|redo|choose)\b/i.test(said)) {
      return { kind: 'creators' };
    }
    if (/\b(write|draft|new|more|give me|come up with)\b.*\b(posts?|ideas?|concepts?)\b/i.test(said)) return { kind: 'posts' };
    if (/\b(change|rewrite|make|shorten|edit|fix|revise)\b/i.test(said)) return { kind: 'revise', feedback: said };
  }
  if (room === 'observatory' && /\b(test|compare)\b/i.test(said)) {
    const quoted = [...said.matchAll(/["“]([^"”]+)["”]/g)].map((m) => m[1]);
    return { kind: 'abtest', variants: quoted };
  }
  if (room === 'archive' && /\b(write|draft|make|create|prepare)\b.*\breport\b/i.test(said)) return { kind: 'report' };
  return null;
}

export function askLine(task: Task): string {
  switch (task.kind) {
    case 'lookup':
      return 'I’ll search the web for that, add what I find to the sources, and tell you.';
    case 'research':
      return task.horizon === 'immediate'
        ? 'I’ll research this again and rewrite the presentation as a plan for the next 90 days.'
        : 'I’ll research this again and rewrite the presentation and frameworks.';
    case 'rework':
      return task.angle ? `I’ll rebuild the customers around ${task.angle}.` : 'I’ll rebuild the customers.';
    case 'posts':
      return 'I’ll write 3 new post ideas.';
    case 'creators':
      return 'I’ll rethink the creators, starting with who people are talking about now.';
    case 'revise':
      return 'I’ll rewrite the posts with that in mind.';
    case 'abtest':
      return task.variants.length >= 2
        ? `I’ll put those ${task.variants.length} lines in front of your customers.`
        : 'I’ll put your latest post hooks in front of your customers.';
    case 'report':
      return 'I’ll write up what your customers have told you so far.';
  }
}

export function doneLine(task: Task): string {
  switch (task.kind) {
    case 'lookup':
      return 'Done. I added what I found to the sources.';
    case 'research':
      return 'Done. The presentation is updated.';
    case 'rework':
      return 'Done. Your new customers are in the square.';
    case 'posts':
      return 'Done. New post ideas are on my page.';
    case 'creators':
      return 'Done. The creators are updated on my page.';
    case 'revise':
      return 'Done. The posts are rewritten.';
    case 'abtest':
      return 'Done. The results are on my page.';
    case 'report':
      return 'Done. The report is ready.';
  }
}

/** What the agent found on the last look-up, said back when it finishes. */
export let lastAnswer: string | null = null;

const DONE = new Set(['done', 'finished', 'succeeded', 'success', 'completed']);
const FAILED = new Set(['failed', 'error', 'cancelled', 'canceled']);

/** Wait for a background job to end; rejects if it failed. */
export async function waitForJob(id: string): Promise<void> {
  for (;;) {
    const job = await api.getJob(id);
    const status = String(job.status).toLowerCase();
    if (DONE.has(status)) return;
    if (FAILED.has(status)) throw new Error('the job stopped before it finished');
    await new Promise((resolve) => window.setTimeout(resolve, 4000));
  }
}

/** Start a task. Returns a job id for long ones; short ones finish before returning. */
export async function startTask(task: Task, say: string, room?: SceneKind): Promise<string | null> {
  switch (task.kind) {
    case 'lookup': {
      const res = await fetch('/api/research/look-up', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: task.question, room: room === 'atrium' ? null : room }),
      });
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      lastAnswer = ((await res.json()) as { answer: string }).answer;
      return null;
    }
    case 'research': {
      const project = await api.updateResearch(task.horizon);
      return project.job_id ?? null;
    }
    case 'rework': {
      const res = await fetch('/api/personas/rework', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ angle: task.angle || undefined }),
      });
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      return ((await res.json()) as { job_id: string }).job_id;
    }
    case 'posts': {
      const people = await api.listPersonas('active');
      const named = people.find((p) => say.toLowerCase().includes(p.name.split(' ')[0].toLowerCase()));
      const persona = named ?? people[0];
      if (!persona) throw new Error('there are no customers to write for yet');
      return (await api.createJob(['concepts', 'generate', '--persona', persona.id, '-n', '3'])).id;
    }
    case 'creators':
      await post('/collabs', {});
      return null;
    case 'revise':
      await post('/posts/revise', { feedback: task.feedback });
      return null;
    case 'abtest': {
      let variants = task.variants;
      if (variants.length < 2) {
        const concepts = await api.listConcepts();
        variants = concepts.slice(0, 3).map((c) => c.hook);
      }
      if (variants.length < 2) throw new Error('there aren’t two lines to compare yet; put them in quotes');
      await post('/abtest', { variants: variants.slice(0, 5) });
      return null;
    }
    case 'report':
      await post('/persona-report', {});
      return null;
  }
}

async function post(path: string, body: unknown): Promise<void> {
  const res = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
    throw new Error(typeof data.detail === 'string' ? data.detail : `${res.status} ${res.statusText}`);
  }
}

/** A soft two-note "ting" when an agent finishes. */
export function ting(): void {
  try {
    const context = new AudioContext();
    [880, 1318.5].forEach((pitch, i) => {
      const note = context.createOscillator();
      const gain = context.createGain();
      const start = context.currentTime + i * 0.13;
      note.type = 'sine';
      note.frequency.value = pitch;
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(0.18, start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.55);
      note.connect(gain).connect(context.destination);
      note.start(start);
      note.stop(start + 0.6);
    });
  } catch {
    // No sound available: the message and the badge still show.
  }
}
