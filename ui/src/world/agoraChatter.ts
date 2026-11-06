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

type Kind = 'like' | 'pain' | 'dislike' | 'quote' | 'hobby' | 'media' | 'goal';
type Say = (x: string) => string;

// How people open: a statement about one thing in their life.
const OPEN: Record<Kind, Say[]> = {
  hobby: [
    (x) => `Spent most of the weekend on ${x}.`,
    (x) => `I've been really into ${x} lately.`,
    (x) => `Honestly, ${x} is what keeps me sane.`,
  ],
  like: [(x) => `You know what I love? ${sentence(x)}`, (x) => `Nothing beats ${x}, honestly.`, (x) => `Lately it's all ${x} for me.`],
  pain: [(x) => `Can I vent for a sec? ${sentence(x)}`, (x) => `Okay, small rant: ${x}.`, (x) => `${sentence(x).slice(0, -1)}. It's getting ridiculous.`],
  dislike: [(x) => `I really can't stand ${x}.`, (x) => `Not a fan of ${x}, if I'm honest.`],
  goal: [(x) => `My big thing this year? I want to ${x}.`, (x) => `I'm trying to ${x}, slowly.`],
  media: [(x) => `Did you catch the latest on ${x}?`, (x) => `I fell down a rabbit hole on ${x} earlier.`],
  quote: [(x) => x],
};

// Agreeing and adding their own version of the same kind of thing.
const AGREE: Say[] = [
  (y) => `Yeah, same. ${sentence(y)}`,
  (y) => `Honestly, true. For me it's ${y}.`,
  (y) => `Oh, a hundred percent. ${sentence(y)}`,
  (y) => `Right? And ${y}, too.`,
];
// Pushing back with their own taste.
const DIFFER: Say[] = [
  (y) => `Really? I'm the opposite. ${sentence(y)}`,
  (y) => `Nah, not for me. Give me ${y} any day.`,
  (y) => `Huh. I'm more about ${y}.`,
];
// Asking about what was just said, each with an answer that fits it.
const ASK: Record<Kind, Array<[string, string]>> = {
  hobby: [
    ['Wait, how did you get into that?', 'A friend dragged me along once.'],
    ['Is that every weekend?', 'Most weekends, yeah.'],
    ['Do you do that with friends?', 'Sometimes. Mostly on my own.'],
  ],
  like: [
    ['Where do you even go for that?', "There's a place near work."],
    ['How often do you treat yourself?', 'More than I should.'],
  ],
  pain: [
    ['Wait, seriously? Since when?', 'A while now, honestly.'],
    ['So what do you do instead?', 'Cut back, mostly.'],
    ['Has it always been like that?', 'Not this bad.'],
  ],
  dislike: [
    ['Ha, bad experience?', 'More than one.'],
    ['What happened?', 'Long story.'],
  ],
  goal: [
    ["How's that going so far?", 'Slowly.'],
    ["What's stopping you?", 'Time and money, the usual.'],
  ],
  media: [
    ['Is it worth following?', 'If you like that stuff, yeah.'],
    ['Wait, what did they say?', 'Nothing new, honestly.'],
  ],
  quote: [
    ['Okay, say more.', 'I just mean it has to be worth it.'],
    ['Wait, what do you mean?', 'Just that it has to be worth it.'],
  ],
};
// A quick reaction to the other person's point before adding your own.
const REACT_AGREE = ['Nice.', 'Oh, nice.', 'Ha, love that.'];
const REACT_SHARED_GRIPE = ['Right?', 'Exactly.', 'Glad it’s not just me.'];
const REACT_DIFFER = ['Ha, fair.', 'Each to their own.', 'Okay, okay.'];
const ADD: Record<Kind, Say[]> = {
  pain: [(z) => `The worst part is ${z}.`, (z) => `Plus, ${z}.`],
  goal: [(z) => `I'm trying to ${z}, though.`, (z) => `Mostly I just want to ${z}.`],
  like: [(z) => `I just really like ${z}.`],
  hobby: [(z) => `${sentence(z).slice(0, -1)} helps.`],
  dislike: [(z) => `And I can't do ${z}.`],
  media: [(z) => `I mostly follow ${z}.`],
  quote: [(z) => z],
};
// Closing the exchange.
const CLOSE: string[] = ['Fair enough.', "Ha, can't argue with that.", "Okay, that's actually smart.", "Same, honestly.", 'Makes sense.', 'Huh, never thought of it like that.'];

// Kinds that agree with each other ("same") and kinds that differ ("opposite").
const SIMILAR: Partial<Record<Kind, Kind[]>> = {
  hobby: ['hobby', 'like'],
  like: ['like', 'hobby'],
  pain: ['pain', 'dislike'],
  dislike: ['dislike', 'pain'],
  goal: ['goal'],
  media: ['media'],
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

const ORDER: Kind[] = ['hobby', 'pain', 'like', 'goal', 'quote', 'media', 'dislike'];

// Lines already said this session, so no opener or reply comes round twice.
const said = new Set<string>();

/** The first of ``options`` (starting at ``n``) not yet said this session. */
function fresh(options: string[], n: number): string | undefined {
  for (let i = 0; i < options.length; i += 1) {
    const line = options[(n + i) % options.length];
    if (!said.has(line)) return line;
  }
  return undefined;
}

function say(line: string | undefined): string | undefined {
  if (line) said.add(line);
  return line;
}

/**
 * A short exchange between ``a`` and ``b`` that sounds like two people: a
 * opens about one thing in their life; b answers that, by agreeing and adding
 * their own, pushing back with their own taste, or asking a follow-up; a
 * answers or adds; b closes. Lines come from each profile's own words, and
 * nothing is said twice in a session.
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

  // 1. A opens.
  const kinds = ORDER.filter((k) => pool(A, k).length);
  if (!kinds.length) return [];
  let opened: { kind: Kind; text: string } | undefined;
  for (let i = 0; i < kinds.length && !opened; i += 1) {
    const kind = kinds[(n + i) % kinds.length];
    const items = pool(A, kind);
    const options = items.flatMap((x) => OPEN[kind].map((f) => f(x)));
    const text = fresh(options, n);
    if (text) opened = { kind, text };
  }
  if (!opened) {
    said.clear(); // Everything has been said once: start the cycle again.
    return exchange(a, b, round + 1);
  }
  lines.push({ by: a.id, text: say(opened.text)! });

  // 2. B responds to that topic.
  const near = (SIMILAR[opened.kind] ?? []).flatMap((k) => pool(B, k));
  const move = n % 3; // 0 agree, 1 differ, 2 ask
  let reply: string | undefined;
  let asked = false;
  if (move === 0 && near.length) {
    reply = fresh(near.flatMap((y) => AGREE.map((f) => f(y))), n);
  } else if (move === 1 && opened.kind !== 'pain' && pool(B, 'like').concat(pool(B, 'hobby')).length) {
    reply = fresh(pool(B, 'like').concat(pool(B, 'hobby')).flatMap((y) => DIFFER.map((f) => f(y))), n);
  }
  let answer = '';
  if (!reply) {
    const pairs = ASK[opened.kind];
    const question = fresh(pairs.map(([q]) => q), n);
    answer = pairs.find(([q]) => q === question)?.[1] ?? '';
    reply = question;
    asked = Boolean(reply);
  }
  if (!reply) return lines;
  lines.push({ by: b.id, text: say(reply)! });

  // 3. A answers the question, or adds one more thing of their own.
  const addKinds = (['pain', 'goal', 'like', 'hobby'] as Kind[]).filter((k) => k !== opened!.kind && pool(A, k).length);
  const addKind = addKinds[n % Math.max(1, addKinds.length)];
  const extra = addKind ? fresh(pool(A, addKind).flatMap((z) => ADD[addKind].map((f) => f(z))), n) : undefined;
  const gripe = opened.kind === 'pain' || opened.kind === 'dislike';
  const agreeing = move === 0 ? (gripe ? REACT_SHARED_GRIPE : REACT_AGREE) : REACT_DIFFER;
  const react = agreeing[n % agreeing.length];
  const third = [asked ? answer : react, extra].filter(Boolean).join(' ');
  if (!third) return lines;
  lines.push({ by: a.id, text: say(third)! });

  // 4. B closes.
  // Short closers may come round again, just never twice in a row.
  lines.push({ by: b.id, text: CLOSE[(n + round) % CLOSE.length] });
  return lines;
}
