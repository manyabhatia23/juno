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
  hobbies: string[];
  media: string[];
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
    likes: keep([...strings(prefs.likes), ...strings(p.likes), ...strings(p.interests)]),
    dislikes: keep([...strings(prefs.dislikes), ...strings(p.dislikes)]),
    pains: keep(strings(p.pains)),
    goals: keep(strings(p.goals)),
    hobbies: keep(strings(p.hobbies)),
    media: keep(strings(p.media_diet)).filter((m) => m.length <= 50),
    quote,
  };
}

function at<T>(items: T[], n: number): T | undefined {
  return items.length ? items[n % items.length] : undefined;
}

type Kind = 'like' | 'pain' | 'dislike' | 'quote' | 'hobby' | 'media' | 'goal';

// Several ways to say each thing, so the same person doesn't sound scripted.
const SAY: Record<Kind, Array<(x: string) => string>> = {
  like: [(x) => `Honestly, nothing beats ${x}.`, (x) => `You know what I love? ${sentence(x)}`, (x) => `Lately it's all ${x} for me.`],
  pain: [(x) => `${sentence(x).slice(0, -1)}. Is it just me?`, (x) => `My gripe this week: ${x}.`, (x) => `${sentence(x)} Drives me mad.`],
  dislike: [(x) => `Can I say something? I can't stand ${x}.`, (x) => `If there's one thing I avoid, it's ${x}.`],
  quote: [(x) => x],
  hobby: [(x) => `This weekend? ${sentence(x)}`, (x) => `I've been getting really into ${x}.`, (x) => `Ask me about ${x}, go on.`],
  media: [(x) => `Did you see the thing on ${x}?`, (x) => `I was just reading ${x} on the way here.`],
  goal: [(x) => `Mostly I just want to ${x}.`, (x) => `The plan this year: ${x}.`],
};
const REPLY: Record<Kind, Array<(x: string) => string>> = {
  like: [(x) => `Ha, I'm more about ${x}.`, (x) => `Give me ${x} and I'm happy.`],
  pain: [(x) => `Tell me about it. ${sentence(x)}`, (x) => `Same boat. ${sentence(x)}`],
  dislike: [(x) => `Same. And don't get me started on ${x}.`],
  quote: [(x) => x],
  hobby: [(x) => `Nice. For me it's ${x}.`, (x) => `I'd rather be at ${x}, to be honest.`],
  media: [(x) => `I only really follow ${x}.`],
  goal: [(x) => `Fair. I'm trying to ${x}.`, (x) => `Big same. I want to ${x}.`],
};

function pool(bank: Bank, kind: Kind): string[] {
  switch (kind) {
    case 'like':
      return bank.likes;
    case 'pain':
      return bank.pains;
    case 'dislike':
      return bank.dislikes;
    case 'quote':
      return bank.quote ? [bank.quote] : [];
    case 'hobby':
      return bank.hobbies;
    case 'media':
      return bank.media;
    case 'goal':
      return bank.goals;
  }
}

const ORDER: Kind[] = ['hobby', 'like', 'pain', 'quote', 'media', 'dislike', 'goal'];

/** A phrase of ``kind`` from ``bank``, different each time this pair comes round. */
function phrase(bank: Bank, kind: Kind, turn: number): string | undefined {
  return at(pool(bank, kind), turn);
}

function pickKind(bank: Bank, start: number, avoid: Kind[]): Kind | undefined {
  const usable = ORDER.filter((k) => pool(bank, k).length && !avoid.includes(k));
  return usable.length ? usable[start % usable.length] : undefined;
}

/**
 * A short exchange between ``a`` and ``b``. Each line is about a different
 * thing (a hobby, a gripe, a goal, what they read), and ``round`` moves both
 * the topics and the phrases on, so the square doesn't repeat itself.
 */
export function exchange(
  a: { id: string; profile?: Record<string, unknown> },
  b: { id: string; profile?: Record<string, unknown> },
  round: number,
): Line[] {
  const A = bankOf(a.profile);
  const B = bankOf(b.profile);
  const n = round + (hash(a.id + b.id) % 7);
  const turn = Math.floor(round / 2) + (hash(a.id) % 5);
  const lines: Line[] = [];
  const say = (bank: Bank, kind: Kind, voice: Record<Kind, Array<(x: string) => string>>, k: number) => {
    const x = phrase(bank, kind, turn + k);
    if (!x) return undefined;
    const forms = voice[kind];
    return forms[(n + k) % forms.length](x);
  };

  const k1 = pickKind(A, n, []);
  if (!k1) return [];
  const open = say(A, k1, SAY, 0);
  if (!open) return [];
  lines.push({ by: a.id, text: open });

  const k2 = pickKind(B, n + 1, [k1]);
  const reply = k2 ? say(B, k2, REPLY, 1) : undefined;
  if (reply) lines.push({ by: b.id, text: reply });

  const k3 = pickKind(A, n + 2, [k1, k2 ?? k1]);
  const third = k3 ? say(A, k3, SAY, 2) : undefined;
  if (third) lines.push({ by: a.id, text: third });

  const k4 = pickKind(B, n + 3, [k1, k2 ?? k1, k3 ?? k1]);
  const fourth = k4 ? say(B, k4, REPLY, 3) : undefined;
  if (fourth) lines.push({ by: b.id, text: fourth });
  return lines;
}
