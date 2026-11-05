// The deterministic look of a persona: skin, hair, clothing, style and a prop,
// derived from their id, age, occupation and (when given) gender. Shared by the
// seated figures in the Agora square and the portraits, so a person looks the
// same everywhere.

export const INK = '#2b2620';

const SKIN = ['#f1d3b8', '#e3b48f', '#c98e64', '#a86f48', '#8a5636', '#6b3f26', '#f5dcc4', '#b97f57'];
const HAIR = ['#2a211c', '#3b2a1f', '#5a3b25', '#7a5232', '#1d1d24', '#8c6a3f', '#4a3424'];
// Clothes sit in the app's navy / blue / white / beige family, with a few warm accents.
const CLOTHES = ['#24466b', '#3f6ea5', '#d9c9a8', '#7d9bb8', '#b5634b', '#6f8f72', '#e9e4da', '#c98b3c'];
const TROUSERS = ['#1b2f4b', '#3a4150', '#8c7b62', '#2f3a48', '#4d5a6b'];

export function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function pick<T>(list: T[], seed: number, salt: number): T {
  return list[(seed >>> salt) % list.length];
}

export type Prop = 'laptop' | 'cup' | 'phone' | 'bag' | 'book' | 'tools';

function propFor(occupation: string | null, seed: number): Prop {
  const job = (occupation ?? '').toLowerCase();
  if (/(electric|plumb|mechanic|engineer|builder|technician)/.test(job)) return 'tools';
  if (/(account|analyst|manager|developer|designer|consult|marketing|pr )/.test(job)) return 'laptop';
  if (/(driv|instructor|courier|dispatch|sales)/.test(job)) return 'phone';
  if (/(teacher|student|librar|writer|nurse|research)/.test(job)) return 'book';
  return (['cup', 'bag', 'cup', 'book'] as Prop[])[seed % 4];
}

export interface Look {
  skin: string;
  hair: string;
  clothes: string;
  trousers: string;
  style: 'short' | 'long' | 'bun' | 'curly' | 'bald';
  prop: Prop;
  female: boolean;
  glasses: boolean;
  jacket: boolean;
}

export interface LookSubject {
  id: string;
  age?: number | null;
  occupation?: string | null;
}

/** Gender from a profile's gender or pronouns field, when stated. */
export function genderOf(profile: Record<string, unknown> | undefined): string | undefined {
  const gender = profile?.gender;
  if (typeof gender === 'string' && gender.trim()) return gender;
  const pronouns = profile?.pronouns;
  if (typeof pronouns === 'string') {
    if (/\bshe\b/i.test(pronouns)) return 'female';
    if (/\bhe\b/i.test(pronouns)) return 'male';
  }
  return undefined;
}

export function lookFor(persona: LookSubject, gender: string | undefined): Look {
  const seed = hash(persona.id);
  const age = persona.age ?? 35;
  const female = /^(f|woman|female)/i.test(gender ?? '') || (!gender && seed % 2 === 0);
  const grey = age >= 56 ? '#b9b4ac' : age >= 47 && seed % 3 === 0 ? '#8d877e' : null;
  const styles: Look['style'][] = female ? ['long', 'bun', 'curly', 'long'] : ['short', 'curly', 'short', 'short'];
  let style = pick(styles, seed, 7);
  if (!female && age >= 55 && seed % 2 === 1) style = 'bald';
  return {
    skin: pick(SKIN, seed, 3),
    hair: grey ?? pick(HAIR, seed, 11),
    clothes: pick(CLOTHES, seed, 5),
    trousers: pick(TROUSERS, seed, 13),
    style,
    prop: propFor(persona.occupation ?? null, seed),
    female,
    glasses: seed % 5 === 0 || (age >= 50 && seed % 3 === 1),
    jacket: seed % 3 === 0,
  };
}

export function Hair({ style, colour }: { style: Look['style']; colour: string }) {
  switch (style) {
    case 'long':
      return (
        <>
          <path d="M-14.5 -68 Q-17 -50 -15.5 -38 Q-12 -36 -10 -40 Q-12.5 -54 -11.5 -64 Z" fill={colour} stroke={INK} strokeWidth="0.9" />
          <path d="M14.5 -68 Q17 -50 15.5 -38 Q12 -36 10 -40 Q12.5 -54 11.5 -64 Z" fill={colour} stroke={INK} strokeWidth="0.9" />
        </>
      );
    case 'bun':
      return (
        <>
          <circle cx="0" cy="-84" r="6" fill={colour} stroke={INK} strokeWidth="1" />
          <path d="M-13.5 -66 Q-12 -82 0 -82 Q12 -82 13.5 -66 Q6 -74 0 -74 Q-6 -74 -13.5 -66 Z" fill={colour} stroke={INK} strokeWidth="1" />
        </>
      );
    case 'curly':
      return (
        <g fill={colour} stroke={INK} strokeWidth="0.9">
          {[-11, -5, 1, 7, 12, -13, 13].map((cx, i) => (
            <circle key={i} cx={cx} cy={i > 4 ? -68 : -77 + Math.abs(cx) * 0.25} r="5.2" />
          ))}
        </g>
      );
    case 'bald':
      return <path d="M-13.5 -64 Q-14 -58 -12 -56 M13.5 -64 Q14 -58 12 -56" stroke={colour} strokeWidth="3" fill="none" />;
    default:
      return (
        <path d="M-13.5 -64 Q-14 -80 0 -80 Q14 -80 13.5 -64 Q10 -71 0 -72 Q-9 -71 -13.5 -64 Z" fill={colour} stroke={INK} strokeWidth="1" />
      );
  }
}

