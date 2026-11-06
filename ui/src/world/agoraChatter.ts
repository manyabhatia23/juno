// Small talk in the square: short exchanges between two people, built in code
// from what each profile says (what they like, what annoys them, what they
// want, their own quote). No model calls, nothing invented beyond the
// profile's words: lines are templates around the profile's phrases, turned
// to the first person, and any phrase still about "he" or "she" is skipped.

import { hash } from './personaLook';

export interface Line {
  by: string; // persona id
  text: string;
}

interface Bank {
  likes: string[];
  dislikes: string[];
  pains: string[];
  goals: string[];
  quote: string;
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string' && v.trim().length > 0) : [];
}

const THIRD_PERSON = /\b(he|she|he's|she's|they|they're|them|him|her|hers)\b/i;

/** "meals out with his teammates" → "meals out with my teammates"; null if still third person. */
export function firstPerson(phrase: string): string | null {
  let out = phrase
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/[.;]+$/, '')
    .replace(/\b(his|her)\b(?=\s+\w)/gi, 'my')
    .replace(/\b(himself|herself)\b/gi, 'myself');
  if (THIRD_PERSON.test(out)) return null;
  if (out.length > 90) return null;
  out = out.charAt(0).toLowerCase() + out.slice(1);
  // Keep proper nouns and acronyms at the start as they were.
  if (/^[A-Z]{2}|^[A-Z][a-z]+ [A-Z]/.test(phrase.trim())) out = phrase.trim().replace(/[.;]+$/, '');
  return out;
}

function sentence(phrase: string): string {
  const clean = phrase.charAt(0).toUpperCase() + phrase.slice(1);
  return /[.!?]$/.test(clean) ? clean : `${clean}.`;
}

export function bankOf(profile: Record<string, unknown> | undefined): Bank {
  const p = profile ?? {};
  const prefs = (p.preferences ?? {}) as Record<string, unknown>;
  const keep = (items: string[]) => items.map(firstPerson).filter((v): v is string => Boolean(v));
  const quote = typeof p.quote === 'string' && p.quote.length <= 160 ? p.quote.trim() : '';
  return {
    likes: keep([...strings(prefs.likes), ...strings(p.likes), ...strings(p.hobbies), ...strings(p.interests)]),
    dislikes: keep([...strings(prefs.dislikes), ...strings(p.dislikes)]),
    pains: keep(strings(p.pains)),
    goals: keep(strings(p.goals)),
    quote,
  };
}

function at<T>(items: T[], n: number): T | undefined {
  return items.length ? items[n % items.length] : undefined;
}

/**
 * A four-line exchange between ``a`` and ``b``; ``round`` varies which
 * phrases are used so the square doesn't repeat itself.
 */
export function exchange(
  a: { id: string; profile?: Record<string, unknown> },
  b: { id: string; profile?: Record<string, unknown> },
  round: number,
): Line[] {
  const A = bankOf(a.profile);
  const B = bankOf(b.profile);
  const n = round + (hash(a.id + b.id) % 7);
  const lines: Line[] = [];

  // A opens with something they love, something that annoys them, or their own words.
  const openers: Array<string | undefined> = [
    at(A.likes, n) && `Honestly, nothing beats ${at(A.likes, n)}.`,
    at(A.pains, n) && `${sentence(at(A.pains, n)!).slice(0, -1)}. Is it just me?`,
    at(A.dislikes, n) && `Can I say something? I can't stand ${at(A.dislikes, n)}.`,
    A.quote || undefined,
  ];
  const open = openers[n % openers.length] ?? openers.find(Boolean);
  if (!open) return [];
  lines.push({ by: a.id, text: open });

  // B agrees with their own version, or gently differs.
  const replies: Array<string | undefined> = [
    at(B.pains, n + 1) && `Tell me about it. ${sentence(at(B.pains, n + 1)!)}`,
    at(B.likes, n + 1) && `Ha, I'm more about ${at(B.likes, n + 1)}.`,
    B.quote || undefined,
    at(B.dislikes, n + 1) && `Same. And don't get me started on ${at(B.dislikes, n + 1)}.`,
  ];
  const reply = replies[n % replies.length] ?? replies.find(Boolean);
  if (reply) lines.push({ by: b.id, text: reply });

  const goal = at(A.goals, n);
  if (goal) lines.push({ by: a.id, text: `Fair. Mostly I just want to ${goal}.` });

  const like = at(B.likes, n + 2);
  if (like && lines.length < 4) lines.push({ by: b.id, text: `Same, really. Give me ${like} and I'm happy.` });
  return lines;
}
