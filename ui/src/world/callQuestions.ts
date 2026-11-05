// Questions worth asking a persona on a call, built in code from their profile
// and the brand being studied, following plain customer-interview technique:
// open questions, the last real occasion, what nearly stopped them, what would
// make them switch, price, trust and where they hear about things. After each
// answer, follow-ups pick up whatever topic they just raised.

import type { Persona } from '../lib/api';

function list(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : [];
}

function text(value: unknown): string {
  return typeof value === 'string' ? value : '';
}

function lowerFirst(value: string): string {
  return value ? value[0].toLowerCase() + value.slice(1) : value;
}

/** The brand's short name from the project's company field ("Dyson: hair tools" → "Dyson"). */
export function brandName(company: string | null | undefined): string {
  const name = (company ?? '').split(':')[0].trim();
  return name || 'the brand';
}

/** Opening questions for this persona, most specific first. */
export function openingQuestions(persona: Persona, brand: string): string[] {
  const profile = persona.profile;
  const out: string[] = [];
  const goal = list(profile.goals)[0];
  // Profiles are often written about the persona ("bring his A1C down"); a
  // goal in the third person would read wrongly as "you", so skip it.
  const thirdPerson = /\b(he|she|his|her|him|hers|they|their|them)\b/i;
  if (goal && goal.length < 90 && !thirdPerson.test(goal)) {
    out.push(`You want to ${lowerFirst(goal.replace(/\.$/, ''))}. What's getting in the way?`);
  } else if (goal) {
    out.push("What are you working toward right now, and what's getting in the way?");
  }
  out.push(`Tell me about the last time you thought about buying ${brand}.`);
  out.push('What almost stopped you from buying something like this?');
  const media = [...list(profile.media_diet), text(profile.buying_behavior)].join(' ').toLowerCase();
  if (/instagram|tiktok|reels/.test(media)) {
    out.push(`What kind of ${brand} post would make you stop scrolling?`);
  } else {
    out.push('Where do you usually hear about products like this?');
  }
  out.push('How much would feel fair to pay, honestly?');
  out.push(`What would make you trust ${brand} more?`);
  const context = `${text(profile.context)} ${text(profile.behavior)}`.toLowerCase();
  out.push(
    /morning/.test(context)
      ? 'Walk me through a normal weekday morning.'
      : 'Walk me through a typical week for you.',
  );
  out.push('What would make you switch to something cheaper?');
  out.push(`If you could change one thing about ${brand}, what would it be?`);
  out.push('Who else has a say when you buy something like this?');
  return out;
}

const FOLLOW_UPS: [RegExp, string[]][] = [
  [
    /£|\$|price|cost|expensive|afford|budget|saving|money|pay|worth/i,
    ['What price would make it a no-brainer?', 'How would you justify spending that?'],
  ],
  [
    /break|broke|broken|fail|died|stopped working|repair|warranty|faulty|last/i,
    ['What happened after it broke?', 'Would a longer warranty change your mind?'],
  ],
  [
    /review|trustpilot|trust|scam|fake|honest|believe/i,
    ['Which reviews do you actually believe?', 'What would a brand have to show you to earn that?'],
  ],
  [
    /instagram|tiktok|youtube|reel|creator|influencer|post|scroll/i,
    ['Which creators do you actually trust?', 'What makes you save a post instead of scrolling past?'],
  ],
  [
    /cheap|dupe|alternative|shark|competitor|amazon|rival/i,
    ['What made you look at the cheaper option?', 'What would the cheaper one have to do to win you over?'],
  ],
  [/gift|present|birthday|christmas/i, ['Who were you buying it for?', 'How do you decide what is worth giving?']],
  [/time|morning|quick|busy|rush|minutes/i, ['What would saving that time actually mean for you?']],
  [/friend|family|partner|colleague|mum|mom|sister/i, ['How much does what they think sway you?']],
];

const GENERIC = ['Can you give me an example?', 'Why does that matter to you?', 'How did that make you feel?'];

/** Follow-ups to whatever they just talked about, keyword-matched. */
export function followUps(reply: string): string[] {
  const out: string[] = [];
  for (const [pattern, questions] of FOLLOW_UPS) {
    if (pattern.test(reply)) out.push(...questions);
  }
  return out;
}

/**
 * Four suggestions for this point in the call: up to two follow-ups to the
 * last answer, then fresh opening questions in turn. Never repeats one already
 * asked.
 */
export function nextSuggestions(
  persona: Persona,
  brand: string,
  lastReply: string,
  asked: Set<string>,
  count = 3,
): string[] {
  const fresh = (q: string) => !asked.has(q.toLowerCase());
  const picks: string[] = [];
  const add = (q: string) => {
    if (fresh(q) && !picks.includes(q) && picks.length < count) picks.push(q);
  };
  if (lastReply) {
    followUps(lastReply).slice(0, 4).forEach((q) => picks.length < 1 && add(q));
    if (picks.length === 0) add(GENERIC[asked.size % GENERIC.length]);
  }
  openingQuestions(persona, brand).forEach(add);
  GENERIC.forEach(add);
  return picks;
}
