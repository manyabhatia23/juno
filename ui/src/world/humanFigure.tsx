// Personas drawn as people: an editorial-illustration figure with natural
// proportions (about seven heads tall standing), believable faces, soft flat
// colour with one gentle shadow tone, and a thin warm line only where it
// helps. Everything about a person's look comes from their profile (age,
// gender when stated, occupation, habits) and is fixed by their id, so the
// same person looks the same in the square, on cards and on a call.
//
// Figure space: the seat (where the hips rest) is (0, 0); the head is centred
// at (0, -82); a seated person's feet rest at about y = 52, a standing
// person's at about y = 84.

import { useId, type ReactNode } from 'react';
import { hash } from './personaLook';
import { itemsFor, type Accessory, type BrandItem, type Category, type FloorItem, type HandItem, type Items, type SideItem } from './personaItems';
import { PROPS_BY_KEY } from './propCatalog';
import { PROP_ICONS, PROP_ICON_SIZE } from './propIcons';

const LINE = 'rgba(74, 58, 46, 0.5)';
const EYE = '#2b2420';

// ------------------------------------------------------------------ the look

const SKINS: Array<[string, string, string]> = [
  // base, shadow, lip
  ['#f3d6bf', '#e3bb9f', '#c98478'],
  ['#ecc4a2', '#d8a884', '#bf7a68'],
  ['#d9a37a', '#c2895f', '#a9654f'],
  ['#bf8659', '#a76f45', '#94553f'],
  ['#9a6440', '#82512f', '#7a4232'],
  ['#74462b', '#5f3820', '#5e3225'],
  ['#5b3520', '#4a2a18', '#4a2a1f'],
  ['#e8bd96', '#d4a27a', '#bd7564'],
];
const HAIR = ['#1f1a17', '#2f231c', '#4a3221', '#6b4a2e', '#8b6a45', '#b48a58', '#2a1d18', '#3a2a22'];
const DARK_HAIR = ['#1f1a17', '#2f231c', '#2a1d18', '#3a2a22', '#1a1614'];

const PALETTE = {
  navy: '#24466b',
  blue: '#4f7cae',
  sky: '#a9c1da',
  beige: '#d9c9a8',
  cream: '#efe8da',
  olive: '#7b8a5f',
  rust: '#b0654b',
  burgundy: '#7d3b46',
  charcoal: '#3b4250',
  mustard: '#c9a03f',
  forest: '#3f6250',
  white: '#f5f3ee',
  teal: '#4f8f8a',
  plum: '#5e4766',
};

export type Garment = 'workjacket' | 'blazer' | 'hoodie' | 'blouse' | 'sweater' | 'scrubs' | 'shirt' | 'cardigan';
export type HairStyle =
  | 'crop'
  | 'sidepart'
  | 'coily'
  | 'long'
  | 'wavy'
  | 'bun'
  | 'braids'
  | 'bob'
  | 'bald'
  | 'ponytail';
export type Prop = HandItem;
export type Action = 'scroll' | 'sip' | 'read' | 'type' | 'write' | 'look' | 'hold' | 'eat' | 'play';

export interface HumanLook {
  skin: string;
  skinShade: string;
  lip: string;
  hair: string;
  hairStyle: HairStyle;
  facialHair: 'none' | 'stubble' | 'beard' | 'moustache';
  female: boolean;
  older: boolean;
  age: number;
  build: number; // shoulder half-width
  garment: Garment;
  top: string;
  inner: string;
  trousers: string;
  skirt: boolean;
  shoes: string;
  glasses: boolean;
  earrings: boolean;
  lanyard: boolean;
  prop: Prop;
  action: Action;
  extravert: boolean;
  /** The company's product beside them on the seat, when their hands are busy. */
  side: SideItem;
  /** Someone or something at their feet: a dog, a skateboard, shopping, a pram. */
  floor: FloorItem;
  accessory: Accessory;
  /** What the items say about them, for labels ("football", "their dog"). */
  interests: string[];
  /** A woodcut object from the prop catalogue, when ``prop`` is 'icon'. */
  iconProp?: string;
  /** The company's product in their hands, in its colours. */
  brand?: { item: BrandItem; a: string; b: string };
  /** Their hobby, as a second prop beside them. */
  second?: string;
}

export interface HumanSubject {
  id: string;
  age?: number | null;
  occupation?: string | null;
  profile?: Record<string, unknown>;
  /** The company's category, so people can hold its product. */
  category?: Category;
  /** Items already chosen for the whole square (unique props); else picked alone. */
  items?: Items;
}

function pick<T>(list: T[], seed: number, salt: number): T {
  return list[(seed >>> salt) % list.length];
}

function text(value: unknown): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(text).join(' ');
  if (value && typeof value === 'object') return Object.values(value).map(text).join(' ');
  return '';
}

function occupationOf(subject: HumanSubject): string {
  const occ = subject.profile?.occupation;
  if (occ && typeof occ === 'object' && 'title' in occ) return String((occ as { title: unknown }).title ?? '');
  return subject.occupation ?? (typeof occ === 'string' ? occ : '');
}

/** Gender from a profile's gender or pronouns, when stated; else undefined. */
export function statedGender(profile: Record<string, unknown> | undefined): 'female' | 'male' | undefined {
  const gender = text(profile?.gender).toLowerCase();
  if (/\b(f|female|woman)\b/.test(gender)) return 'female';
  if (/\b(m|male|man)\b/.test(gender)) return 'male';
  const pronouns = text(profile?.pronouns).toLowerCase();
  if (/\bshe\b/.test(pronouns)) return 'female';
  if (/\bhe\b/.test(pronouns)) return 'male';
  return undefined;
}

/** The look of a persona, decided by their profile and fixed by their id. */
export function humanLookFor(subject: HumanSubject): HumanLook {
  const seed = hash(subject.id);
  const profile = subject.profile ?? {};
  const age = subject.age ?? (typeof profile.age === 'number' ? profile.age : 35);
  const stated = statedGender(profile);
  // No stated gender: decided by id, never guessed from a name.
  const female = stated ? stated === 'female' : seed % 2 === 0;
  const job = occupationOf(subject).toLowerCase();
  const habits = text([profile.behavior, profile.behaviors, profile.context, profile.buying_behavior]).toLowerCase();
  const personality = text(profile.personality).toLowerCase();

  const skinRow = pick(SKINS, seed, 3);
  const older = age >= 50;
  const grey = age >= 58 ? '#c9c4bc' : age >= 46 && seed % 3 !== 1 ? '#8f8a83' : null;

  let garment: Garment;
  if (/(dispatch|driver|truck|warehouse|electric|plumb|mechanic|builder|technician|logistic)/.test(job)) garment = 'workjacket';
  else if (/(director|manager|executive|head of|vp|finance|revenue|consult|lawyer|account manager)/.test(job)) garment = 'blazer';
  else if (/(nurs|care|medical|clinic)/.test(job) && !/student/.test(job)) garment = 'scrubs';
  else if (/(student|intern)/.test(job)) garment = 'hoodie';
  else if (/(research|designer|developer|engineer|ux|product)/.test(job)) garment = female ? 'cardigan' : 'sweater';
  else if (/(pr|marketing|account|sales|retail)/.test(job)) garment = female ? 'blouse' : 'shirt';
  else garment = pick<Garment>(female ? ['blouse', 'sweater', 'cardigan'] : ['shirt', 'sweater', 'workjacket'], seed, 9);

  // Their own description of how they dress beats the guess from their job.
  const appearance = text(profile.appearance).toLowerCase();
  const worn: Array<[RegExp, Garment]> = [
    [/hoodie|sweatshirt/, 'hoodie'],
    [/blazer|suit\b|tailored/, 'blazer'],
    [/scrubs|uniform/, garment === 'workjacket' ? 'workjacket' : 'scrubs'],
    [/cardigan/, 'cardigan'],
    [/jumper|sweater|knitwear/, 'sweater'],
    [/hi-?vis|work jacket|overalls|workwear|fleece/, 'workjacket'],
    [/blouse/, 'blouse'],
    [/shirt\b|button-down|polo/, 'shirt'],
  ];
  for (const [pattern, choice] of worn) {
    if (pattern.test(appearance)) {
      garment = choice;
      break;
    }
  }

  const tops: Record<Garment, string[]> = {
    workjacket: [PALETTE.rust, PALETTE.olive, PALETTE.navy, PALETTE.mustard],
    blazer: [PALETTE.navy, PALETTE.charcoal, PALETTE.beige],
    hoodie: [PALETTE.burgundy, PALETTE.forest, PALETTE.sky, PALETTE.mustard, PALETTE.plum],
    blouse: [PALETTE.cream, PALETTE.sky, PALETTE.rust, PALETTE.white],
    sweater: [PALETTE.olive, PALETTE.beige, PALETTE.blue, PALETTE.burgundy],
    scrubs: [PALETTE.teal, PALETTE.sky],
    shirt: [PALETTE.sky, PALETTE.white, PALETTE.blue],
    cardigan: [PALETTE.mustard, PALETTE.forest, PALETTE.beige, PALETTE.plum],
  };
  // People dress like the brand's own crowd: soft tones around a skincare label,
  // clean neutrals around tech, brighter kit around sport.
  const crowd: Partial<Record<string, string[]>> = {
    beauty: ['#e8b9b2', '#c98b8f', '#f3e6da', '#2d2a2c', '#b9c4a8', '#cdbbdc', '#efdca6'],
    tech: [PALETTE.charcoal, '#20242b', PALETTE.white, '#8d97a3', PALETTE.navy],
    sport: ['#2f7d5b', '#d9502e', '#1f4f8f', PALETTE.white, '#1c1e22'],
    retail: [PALETTE.white, '#2d2a2c', '#b98a6a', '#7f8fa6', '#a3485a'],
    coffee: [PALETTE.beige, PALETTE.forest, PALETTE.rust, PALETTE.cream],
  };
  const crowdTops = crowd[subject.category ?? ''];
  if (subject.category === 'beauty' && !/(scrub|nurs|uniform)/.test(job) && garment !== 'blazer') {
    garment = female ? pick<Garment>(['blouse', 'cardigan', 'sweater', 'hoodie'], seed, 9) : pick<Garment>(['sweater', 'shirt', 'hoodie'], seed, 9);
  }
  const inner =
    garment === 'blazer' ? PALETTE.white : garment === 'workjacket' ? pick([PALETTE.charcoal, PALETTE.cream], seed, 6) : garment === 'cardigan' ? PALETTE.cream : PALETTE.white;

  let hairStyle: HairStyle;
  const textured = skinRow === SKINS[4] || skinRow === SKINS[5] || skinRow === SKINS[6];
  if (female) {
    hairStyle = pick<HairStyle>(textured ? ['braids', 'coily', 'bun', 'wavy'] : ['long', 'wavy', 'bob', 'bun', 'ponytail'], seed, 7);
    if (subject.category === 'beauty' && age < 40) {
      hairStyle = pick<HairStyle>(textured ? ['braids', 'bun', 'coily'] : ['long', 'bun', 'wavy', 'long'], seed, 7);
    }
  } else {
    hairStyle = pick<HairStyle>(textured ? ['coily', 'crop', 'crop'] : ['crop', 'sidepart', 'sidepart', 'crop'], seed, 7);
    if (age >= 52 && seed % 3 === 0) hairStyle = 'bald';
  }

  const styled: Array<[RegExp, HairStyle]> = [
    [/braid/, 'braids'],
    [/\bbun\b|top knot/, 'bun'],
    [/ponytail/, 'ponytail'],
    [/\bbob\b/, 'bob'],
    [/curl|afro|coily/, textured ? 'coily' : 'wavy'],
    [/wav/, 'wavy'],
    [/bald|shaved head/, 'bald'],
    [/long hair|long (dark|brown|black|blonde|red|grey)/, 'long'],
    [/side part|swept/, 'sidepart'],
    [/short hair|buzz|crop/, 'crop'],
  ];
  for (const [pattern, style] of styled) {
    if (pattern.test(appearance)) {
      hairStyle = style;
      break;
    }
  }

  let prop: Prop;
  const drinks = /(soda|cola|coke|diet|sparkling)/.test(habits) ? 'can' : /(coffee|latte|tea|espresso)/.test(habits) ? 'cup' : null;
  if (/(student|teacher|librar|writer)/.test(job)) prop = 'book';
  else if (/(research|designer|ux|strateg)/.test(job)) prop = 'notebook';
  else if (/(director|manager|analyst|developer|finance)/.test(job)) prop = 'laptop';
  else if (drinks) prop = drinks;
  else if (/(dispatch|driver|sales|pr |courier)/.test(job)) prop = 'phone';
  else prop = pick<Prop>(['phone', 'cup', 'book'], seed, 5);
  // Their own hobbies and the company's product come first when we know them.
  const items = subject.items ?? itemsFor(profile, subject.category ?? 'other', seed);
  if (items.hand) prop = items.hand;

  const actions: Record<Prop, Action> = {
    phone: 'scroll',
    can: 'sip',
    cup: 'sip',
    book: 'read',
    laptop: 'type',
    notebook: 'write',
    football: 'hold',
    camera: 'hold',
    burger: 'eat',
    controller: 'play',
    compact: 'hold',
    bottle: 'sip',
    icon: 'hold',
    brand: 'hold',
    brandsip: 'sip',
    none: 'look',
  };

  return {
    skin: skinRow[0],
    skinShade: skinRow[1],
    lip: skinRow[2],
    hair: grey ?? pick(SKINS.indexOf(skinRow) >= 3 && SKINS.indexOf(skinRow) <= 6 ? DARK_HAIR : HAIR, seed, 11),
    hairStyle,
    facialHair: female ? 'none' : pick<HumanLook['facialHair']>(['none', 'stubble', 'beard', 'none', 'moustache'], seed, 13),
    female,
    older,
    age,
    build: female ? pick([15, 16, 17], seed, 15) : pick([17, 18, 19.5], seed, 15),
    garment,
    top: pick(crowdTops && garment !== 'scrubs' ? crowdTops : tops[garment], seed, 5),
    inner,
    trousers: pick(['#3f5f86', '#2c3e57', '#c4b08c', '#3a3f49', '#23262c', '#7b6a55'], seed, 17),
    skirt: female && garment !== 'scrubs' && garment !== 'hoodie' && seed % 3 === 0,
    shoes: items.shoes ?? (garment === 'workjacket' ? '#6b4a32' : pick(['#f1efea', '#2a2a2e', '#6b4a32', '#8a6b4c'], seed, 19)),
    glasses: /glasses/.test(text(profile)) || seed % 5 === 0 || (older && seed % 3 === 1),
    earrings: female && seed % 2 === 1,
    lanyard: /(dispatch|warehouse|nurse\b|clinic)/.test(job) && !/student/.test(job),
    prop,
    action: actions[prop],
    extravert: /extraversion"?\s*:?\s*"?high|extravert|outgoing|chatty/.test(personality),
    side: items.side,
    floor: items.floor,
    accessory: items.accessory,
    interests: items.interests,
    iconProp: prop === 'icon' ? items.prop : undefined,
    brand: items.brand,
    second: items.second,
  };
}

/** Mix a #rrggbb colour toward black (amount > 0) or white (amount < 0). */
export function tint(hex: string, amount: number): string {
  const n = hex.replace('#', '');
  const full = n.length === 3 ? n.split('').map((c) => c + c).join('') : n.slice(0, 6);
  const target = amount > 0 ? 0 : 255;
  const t = Math.abs(amount);
  const mix = (i: number) => Math.round(parseInt(full.slice(i, i + 2), 16) * (1 - t) + target * t);
  return `#${[0, 2, 4].map((i) => mix(i).toString(16).padStart(2, '0')).join('')}`;
}

// ------------------------------------------------------------------ the head

function HairBack({ look }: { look: HumanLook }) {
  const h = look.hair;
  const d = tint(h, 0.12);
  switch (look.hairStyle) {
    case 'long':
      return <path d="M-12 -90 Q-15 -70 -14.5 -50 Q-8 -46 0 -47 Q8 -46 14.5 -50 Q15 -70 12 -90 Z" fill={d} />;
    case 'wavy':
      return (
        <path
          d="M-12.5 -90 Q-17 -76 -14 -68 Q-18 -60 -14 -52 Q-7 -47 0 -48 Q7 -47 14 -52 Q18 -60 14 -68 Q17 -76 12.5 -90 Z"
          fill={d}
        />
      );
    case 'braids':
      return (
        <g fill={d}>
          <path d="M-12 -90 Q-15 -70 -13 -48 L-6 -48 Q-7 -70 -6 -88 Z" />
          <path d="M12 -90 Q15 -70 13 -48 L6 -48 Q7 -70 6 -88 Z" />
          {[-11, -8.5, 8.5, 11].map((x) => (
            <path key={x} d={`M${x} -84 L${x * 1.08} -50`} stroke={tint(h, -0.15)} strokeWidth="0.6" strokeDasharray="2 1.6" />
          ))}
        </g>
      );
    case 'bob':
      return <path d="M-12.5 -90 Q-15 -78 -13.5 -68 Q-7 -66 0 -66.5 Q7 -66 13.5 -68 Q15 -78 12.5 -90 Z" fill={d} />;
    case 'bun':
      return <ellipse cx="0" cy="-99" rx="6.5" ry="5.5" fill={h} />;
    case 'ponytail':
      return <path d="M7 -94 Q18 -92 16 -76 Q14 -66 17 -58 Q11 -62 10 -74 Q9 -84 5 -90 Z" fill={d} />;
    default:
      return null;
  }
}

function HairFront({ look, turn }: { look: HumanLook; turn: number }) {
  const h = look.hair;
  const strand = tint(h, -0.18);
  const s = turn * 1.5;
  switch (look.hairStyle) {
    case 'crop':
      return (
        <g>
          <path d={`M-10.8 -85 Q-11.5 -97 0 -98 Q11.5 -97 10.8 -85 Q9 -91 ${2 + s} -92 Q-6 -92 -10.8 -85 Z`} fill={h} />
          <path d="M-10.6 -85 L-10.4 -80 M10.6 -85 L10.4 -80" stroke={h} strokeWidth="1.6" />
        </g>
      );
    case 'sidepart':
      return (
        <g>
          <path d={`M-11 -84 Q-12 -99 1 -99.5 Q13 -98 11 -84 Q10 -92 ${-3 + s} -93.5 Q-8 -92 -11 -84 Z`} fill={h} />
          <path d={`M${-3 + s} -98.5 Q${2 + s} -95 9 -93`} stroke={strand} strokeWidth="0.6" fill="none" />
          <path d="M-10.7 -84 L-10.5 -80 M10.7 -84 L10.5 -80" stroke={h} strokeWidth="1.5" />
        </g>
      );
    case 'coily':
      return (
        <g>
          <path
            d="M-12 -84 Q-14 -92 -10 -97 Q-8 -102 -2 -101.5 Q3 -103 7 -100 Q12 -98 12.5 -92 Q13.5 -88 12 -84 Q10 -90 0 -91 Q-9 -90 -12 -84 Z"
            fill={h}
          />
          {[-8, -4, 0, 4, 8, -6, 2, 6].map((x, i) => (
            <circle key={i} cx={x} cy={i < 5 ? -97 : -93.5} r="0.55" fill={strand} />
          ))}
        </g>
      );
    case 'bald':
      return (
        <g>
          <path d="M-10.9 -86 Q-11.6 -80 -10.6 -77 M10.9 -86 Q11.6 -80 10.6 -77" stroke={h} strokeWidth="2.2" fill="none" />
          <path d="M-5 -95 Q0 -96.5 5 -95" stroke="#ffffff" strokeOpacity="0.35" strokeWidth="1.2" fill="none" />
        </g>
      );
    case 'bob':
    case 'long':
    case 'wavy':
    case 'braids':
      return (
        <g>
          <path
            d={`M-12 -82 Q-13 -98 0 -99 Q13 -98 12 -82 Q10 -88 ${4 + s * 2} -92 Q${-2 + s} -89 -6 -91 Q-10 -88 -12 -82 Z`}
            fill={h}
          />
          <path d={`M${s} -98.5 Q${-3 + s} -94 -8 -90 M${2 + s} -98 Q${5 + s} -94 9.5 -89`} stroke={strand} strokeWidth="0.55" fill="none" />
        </g>
      );
    case 'bun':
    case 'ponytail':
      return (
        <g>
          <path d={`M-11.5 -83 Q-12.5 -99 0 -99 Q12.5 -99 11.5 -83 Q9 -92 0 -93 Q-9 -92 -11.5 -83 Z`} fill={h} />
          <path d="M-4 -98.5 Q-6 -94 -9.5 -88 M3 -98.5 Q6 -94 9 -88" stroke={strand} strokeWidth="0.55" fill="none" />
        </g>
      );
    default:
      return null;
  }
}

/** The head and neck, centred at (0, -82). ``turn`` (-1..1) turns the face. */
export function HumanHead({ look, turn = 0, eyesDown = false }: { look: HumanLook; turn?: number; eyesDown?: boolean }) {
  const fx = turn * 2.4; // features shift with the turn
  const eyeY = -83;
  const lidY = eyesDown ? 0.7 : 0;
  return (
    <g>
      <HairBack look={look} />
      {/* Neck with a soft shadow under the jaw. */}
      <path d="M-4.6 -73 L-4.8 -60 Q0 -57.5 4.8 -60 L4.6 -73 Z" fill={look.skin} />
      <path d="M-4.6 -72 Q0 -67 4.6 -72 L4.6 -68 Q0 -64.5 -4.6 -68 Z" fill={look.skinShade} />
      {/* Ears (the far one hides as the head turns). */}
      {turn < 0.6 ? <ellipse cx={-10.6 + fx * 0.4} cy="-82" rx="1.9" ry="3" fill={look.skinShade} /> : null}
      {turn > -0.6 ? <ellipse cx={10.6 + fx * 0.4} cy="-82" rx="1.9" ry="3" fill={look.skinShade} /> : null}
      {/* Face: a softly tapered oval, shaded on the side away from the light. */}
      <path
        d="M-10.6 -88 Q-11 -76 -6.5 -71 Q0 -67.2 6.5 -71 Q11 -76 10.6 -88 Q10.2 -97.5 0 -97.5 Q-10.2 -97.5 -10.6 -88 Z"
        fill={look.skin}
      />
      <path d={`M${5 + fx * 0.3} -96 Q10.8 -92 10.6 -86 Q10.6 -76 6.5 -71 Q3 -69 0.5 -68.4 Q7 -74 ${6 + fx * 0.3} -86 Z`} fill={look.skinShade} opacity="0.55" />
      {look.facialHair === 'beard' ? (
        <path
          d={`M-10 -80 Q-10 -73 -6.3 -70.5 Q0 -66.8 6.3 -70.5 Q10 -73 10 -80 Q8 -75.5 ${4 + fx} -76 Q${fx} -74 ${-4 + fx} -76 Q-8 -75.5 -10 -80 Z`}
          fill={tint(look.hair, 0.05)}
          opacity="0.92"
        />
      ) : null}
      {look.facialHair === 'stubble' ? (
        <path d="M-9.6 -79 Q-9.5 -73 -6 -70.6 Q0 -67.4 6 -70.6 Q9.5 -73 9.6 -79 Q5 -74 0 -74 Q-5 -74 -9.6 -79 Z" fill={look.hair} opacity="0.28" />
      ) : null}
      <HairFront look={look} turn={turn} />
      {/* Brows. */}
      <path d={`M${-7.2 + fx} -87.2 Q${-4.6 + fx} -88.6 ${-2.2 + fx} -87.4`} stroke={tint(look.hair, 0.1)} strokeWidth="0.9" strokeLinecap="round" fill="none" />
      <path d={`M${2.2 + fx} -87.4 Q${4.6 + fx} -88.6 ${7.2 + fx} -87.2`} stroke={tint(look.hair, 0.1)} strokeWidth="0.9" strokeLinecap="round" fill="none" />
      {/* Eyes: almond whites, a dark iris, a fine upper lid. */}
      {[-4.6, 4.6].map((ex) => (
        <g key={ex}>
          <path d={`M${ex - 2.2 + fx} ${eyeY} Q${ex + fx} ${eyeY - 1.6 + lidY} ${ex + 2.2 + fx} ${eyeY} Q${ex + fx} ${eyeY + 1.1} ${ex - 2.2 + fx} ${eyeY} Z`} fill="#fbf8f3" />
          <circle cx={ex + fx + turn * 0.6} cy={eyeY - 0.1 + lidY * 0.6} r="1.05" fill={EYE} />
          <path d={`M${ex - 2.3 + fx} ${eyeY} Q${ex + fx} ${eyeY - 1.8 + lidY} ${ex + 2.3 + fx} ${eyeY}`} stroke={EYE} strokeWidth="0.55" fill="none" />
          {look.older ? <path d={`M${ex + (ex > 0 ? 2.8 : -2.8) + fx} ${eyeY - 0.4} l${ex > 0 ? 1.2 : -1.2} -0.6 M${ex + (ex > 0 ? 2.8 : -2.8) + fx} ${eyeY + 0.5} l${ex > 0 ? 1.2 : -1.2} 0.5`} stroke={look.skinShade} strokeWidth="0.45" /> : null}
        </g>
      ))}
      {/* Nose: one soft stroke and a nostril shadow. */}
      <path d={`M${0.4 + fx * 1.15} -84 Q${1.6 + fx * 1.2} -79.5 ${0.2 + fx * 1.2} -78.2`} stroke={look.skinShade} strokeWidth="0.75" fill="none" strokeLinecap="round" />
      <path d={`M${-1.6 + fx * 1.2} -78.3 Q${0 + fx * 1.2} -77.4 ${1.6 + fx * 1.2} -78.3`} stroke={tint(look.skinShade, 0.12)} strokeWidth="0.55" fill="none" />
      {look.facialHair === 'moustache' ? (
        <path d={`M${-3.6 + fx} -75.6 Q${fx} -77.4 ${3.6 + fx} -75.6 Q${fx} -76.2 ${-3.6 + fx} -75.6 Z`} fill={look.hair} stroke={look.hair} strokeWidth="0.8" />
      ) : null}
      {/* Mouth: a gentle smile with lip colour. */}
      <g>
        <path d={`M${-2.8 + fx} -74.6 Q${fx} -72.6 ${2.8 + fx} -74.6 Q${fx} -73.6 ${-2.8 + fx} -74.6 Z`} fill={look.lip} />
        <path d={`M${-2.9 + fx} -74.7 Q${fx} -73.4 ${2.9 + fx} -74.7`} stroke={tint(look.lip, 0.3)} strokeWidth="0.45" fill="none" />
      </g>
      {look.glasses ? (
        <g stroke="#3a332c" strokeWidth="0.6" fill="#ffffff" fillOpacity="0.12">
          <rect x={-7.6 + fx} y={-85.6} width="5.8" height="4.6" rx="1.8" />
          <rect x={1.8 + fx} y={-85.6} width="5.8" height="4.6" rx="1.8" />
          <path d={`M${-1.8 + fx} -83.6 Q${fx} -84.6 ${1.8 + fx} -83.6`} fill="none" />
        </g>
      ) : null}
      {look.earrings && turn < 0.6 ? <circle cx={-10.3 + fx * 0.4} cy="-78.4" r="0.9" fill="#d8b46a" /> : null}
      {look.accessory === 'headphones' ? (
        <g>
          <path d="M-11.6 -84 Q-13 -102 0 -103 Q13 -102 11.6 -84" stroke="#2d3036" strokeWidth="2" fill="none" />
          <rect x={-14.4 + fx * 0.4} y="-87" width="4.6" height="8" rx="2" fill="#2d3036" />
          <rect x={9.8 + fx * 0.4} y="-87" width="4.6" height="8" rx="2" fill="#2d3036" />
          <rect x={-13.6 + fx * 0.4} y="-85.6" width="1.6" height="5" rx="0.8" fill="#e9c46a" />
        </g>
      ) : null}
      {look.accessory === 'cap' ? (
        <g>
          <path d="M-11.4 -90 Q-11.6 -102 0 -102.5 Q11.6 -102 11.4 -90 Z" fill={look.top === '#24466b' ? '#b0654b' : '#24466b'} />
          <path d={`M${turn >= 0 ? 4 : -4} -90.5 Q${turn >= 0 ? 16 : -16} -91 ${turn >= 0 ? 17 : -17} -88.4 L${turn >= 0 ? 4 : -4} -88.6 Z`} fill={tint(look.top === '#24466b' ? '#b0654b' : '#24466b', 0.15)} />
          <circle cx="0" cy="-102" r="0.9" fill={tint(look.top === '#24466b' ? '#b0654b' : '#24466b', 0.2)} />
        </g>
      ) : null}
      {look.accessory === 'beanie' ? (
        <g>
          {/* A knitted beanie, ribbed cuff and a little bobble. */}
          <path d="M-12 -89 Q-12.5 -104 0 -105 Q12.5 -104 12 -89 Z" fill={look.top === '#7b3b46' ? '#3f5f86' : '#7b3b46'} />
          <rect x="-12.6" y="-91.5" width="25.2" height="4.4" rx="2" fill={tint(look.top === '#7b3b46' ? '#3f5f86' : '#7b3b46', 0.18)} />
          {[-9, -5, -1, 3, 7].map((rx) => (
            <path key={rx} d={`M${rx} -91 L${rx} -87.6`} stroke="#000" strokeOpacity="0.15" strokeWidth="0.6" />
          ))}
          <circle cx="0" cy="-105.5" r="2.4" fill="#efe6d4" />
        </g>
      ) : null}
    </g>
  );
}

// ------------------------------------------------------------------ the body

/** Upper body: garment, collar, lanyard. Hips at y = -6, shoulders at y = -60. */
function Torso({ look, slump = 0 }: { look: HumanLook; slump?: number }) {
  const sw = look.build;
  const hip = look.female ? sw - 1 : sw - 2.5;
  const top = look.top;
  const shadow = tint(top, 0.16);
  const y0 = -60 + slump;
  const body = `M${-sw} ${y0 + 4} Q${-sw} ${y0} ${-sw + 5} ${y0 - 1.5} L-5 ${y0 - 2.5} Q0 ${y0 + 1} 5 ${y0 - 2.5} L${sw - 5} ${y0 - 1.5} Q${sw} ${y0} ${sw} ${y0 + 4} L${hip} -6 Q0 -2.5 ${-hip} -6 Z`;
  return (
    <g>
      <path d={body} fill={top} />
      {/* Shadow side and a soft fold at the waist. */}
      <path d={`M${sw * 0.3} ${y0 - 2} L${sw - 5} ${y0 - 1.5} Q${sw} ${y0} ${sw} ${y0 + 4} L${hip} -6 Q${hip * 0.6} -4 ${hip * 0.25} -3.6 Z`} fill={shadow} opacity="0.55" />
      <path d={`M${-hip + 2} -14 Q0 -11 ${hip - 2} -14`} stroke={shadow} strokeWidth="0.7" fill="none" opacity="0.6" />
      {look.garment === 'blazer' ? (
        <g>
          <path d={`M-5 ${y0 - 2.5} L0 ${y0 + 16} L5 ${y0 - 2.5} Q0 ${y0 + 1} -5 ${y0 - 2.5} Z`} fill={look.inner} />
          <path d={`M-5.5 ${y0 - 2.5} L-9 ${y0 + 6} L-2 ${y0 + 19} L0 ${y0 + 16} Z`} fill={tint(top, 0.1)} />
          <path d={`M5.5 ${y0 - 2.5} L9 ${y0 + 6} L2 ${y0 + 19} L0 ${y0 + 16} Z`} fill={tint(top, 0.22)} />
          {!look.female ? <path d={`M-1.3 ${y0} L1.3 ${y0} L1.8 ${y0 + 15} L0 ${y0 + 18} L-1.8 ${y0 + 15} Z`} fill={PALETTE.burgundy} /> : null}
          <circle cx="0" cy={y0 + 26} r="0.9" fill={tint(top, 0.35)} />
        </g>
      ) : null}
      {look.garment === 'workjacket' ? (
        <g>
          <path d={`M-5 ${y0 - 2.5} Q0 ${y0 + 4} 5 ${y0 - 2.5} L3 ${y0 + 8} L-3 ${y0 + 8} Z`} fill={look.inner} />
          <path d={`M-6 ${y0 - 3} L-9.5 ${y0 + 3.5} L-3.5 ${y0 + 5} Z M6 ${y0 - 3} L9.5 ${y0 + 3.5} L3.5 ${y0 + 5} Z`} fill={tint(top, 0.14)} />
          <path d={`M0 ${y0 + 4} L0 -7`} stroke={tint(top, 0.25)} strokeWidth="0.8" />
          <rect x={-sw + 3.5} y={y0 + 20} width="7" height="5" rx="1" fill={tint(top, 0.12)} />
        </g>
      ) : null}
      {look.garment === 'hoodie' ? (
        <g>
          <path d={`M-8 ${y0 - 1} Q0 ${y0 + 8} 8 ${y0 - 1} Q6 ${y0 - 5} 0 ${y0 - 4.5} Q-6 ${y0 - 5} -8 ${y0 - 1} Z`} fill={tint(top, 0.12)} />
          <path d={`M-2.4 ${y0 + 4} L-2.8 ${y0 + 13} M2.4 ${y0 + 4} L2.8 ${y0 + 13}`} stroke={PALETTE.white} strokeWidth="0.8" />
          <path d={`M-8 -22 Q0 -19 8 -22 L9 -12 Q0 -9.5 -9 -12 Z`} fill={tint(top, 0.1)} />
        </g>
      ) : null}
      {look.garment === 'cardigan' ? (
        <g>
          <path d={`M-5 ${y0 - 2.5} Q0 ${y0 + 3} 5 ${y0 - 2.5} L2.5 -6 L-2.5 -6 Z`} fill={look.inner} />
          {[y0 + 10, y0 + 20, y0 + 30, y0 + 40].map((by) => (
            <circle key={by} cx="-3.2" cy={by} r="0.8" fill={tint(top, 0.3)} />
          ))}
        </g>
      ) : null}
      {look.garment === 'blouse' ? (
        <path d={`M-5 ${y0 - 2.5} Q-2 ${y0 + 6} 0 ${y0 + 7} Q2 ${y0 + 6} 5 ${y0 - 2.5} Q0 ${y0 + 1.5} -5 ${y0 - 2.5} Z`} fill={look.skin} />
      ) : null}
      {look.garment === 'shirt' ? (
        <g>
          <path d={`M-5 ${y0 - 2.5} L-1 ${y0 + 5} L0 ${y0 + 2} L1 ${y0 + 5} L5 ${y0 - 2.5}`} fill={tint(top, -0.15)} stroke={tint(top, 0.2)} strokeWidth="0.5" />
          <path d={`M0 ${y0 + 4} L0 -7`} stroke={tint(top, 0.18)} strokeWidth="0.6" strokeDasharray="0.1 5" strokeLinecap="round" />
        </g>
      ) : null}
      {look.garment === 'scrubs' ? (
        <path d={`M-5 ${y0 - 2.5} L0 ${y0 + 7} L5 ${y0 - 2.5}`} fill={look.skin} stroke={tint(top, 0.2)} strokeWidth="0.6" />
      ) : null}
      {look.garment === 'sweater' ? (
        <path d={`M-5.5 ${y0 - 2.8} Q0 ${y0 + 2.5} 5.5 ${y0 - 2.8}`} stroke={tint(top, 0.2)} strokeWidth="1.6" fill="none" />
      ) : null}
      {look.accessory === 'scarf' ? (
        <g>
          {/* A scarf looped once, ends hanging on the chest. */}
          <path d={`M-9 ${y0 - 2} Q0 ${y0 + 5} 9 ${y0 - 2} Q9 ${y0 + 3} 0 ${y0 + 6} Q-9 ${y0 + 3} -9 ${y0 - 2} Z`} fill={look.top === '#b0654b' ? '#3f6f5a' : '#b0654b'} />
          <path d={`M2 ${y0 + 4} L7 ${y0 + 4} L8 ${y0 + 22} L3 ${y0 + 21} Z`} fill={tint(look.top === '#b0654b' ? '#3f6f5a' : '#b0654b', 0.12)} />
          <path d={`M3 ${y0 + 19} L8 ${y0 + 20}`} stroke="#000" strokeOpacity="0.2" strokeWidth="0.6" />
        </g>
      ) : null}
      {look.lanyard ? (
        <g>
          <path d={`M-4.5 ${y0 - 1.5} L-1.5 ${y0 + 22} M4.5 ${y0 - 1.5} L1.5 ${y0 + 22}`} stroke={PALETTE.navy} strokeWidth="1" />
          <rect x="-3" y={y0 + 21.5} width="6" height="8" rx="1" fill="#f6f4ef" stroke="#c8c1b3" strokeWidth="0.4" />
          <rect x="-2" y={y0 + 23} width="4" height="2.2" fill={PALETTE.blue} />
        </g>
      ) : null}
      <path d={body} fill="none" stroke={LINE} strokeWidth="0.5" />
    </g>
  );
}

const SLEEVE_W = 7.6;

type Pt = [number, number];

/** A looping SVG animation that holds, moves, holds and returns. */
function cycle(rest: string, alt: string): { values: string; keyTimes: string } {
  return { values: `${rest};${rest};${alt};${alt};${rest};${rest}`, keyTimes: '0;0.62;0.7;0.84;0.92;1' };
}

interface ArmProps {
  look: HumanLook;
  shoulder: Pt;
  elbow: Pt;
  hand: Pt;
  /** Optional second position the arm moves to and back (sipping). */
  alt?: { elbow: Pt; hand: Pt; dur: number; begin: number };
}

/** One arm from shoulder to hand, bending at the elbow. */
function Arm({ look, shoulder, elbow, hand, alt }: ArmProps) {
  const sleeve = look.garment === 'blouse' || look.garment === 'scrubs' ? tint(look.top, 0.04) : look.top;
  const shortSleeve = look.garment === 'scrubs';
  const upper = (e: Pt) => `M${shoulder[0]} ${shoulder[1]} L${e[0]} ${e[1]}`;
  const lower = (e: Pt, h: Pt) => `M${e[0]} ${e[1]} L${h[0]} ${h[1]}`;
  const anim = (rest: string, moved: string) =>
    alt ? <animate attributeName="d" {...cycle(rest, moved)} dur={`${alt.dur}s`} begin={`${alt.begin}s`} repeatCount="indefinite" /> : null;
  return (
    <g strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d={upper(elbow)} stroke={sleeve} strokeWidth={SLEEVE_W}>
        {alt ? anim(upper(elbow), upper(alt.elbow)) : null}
      </path>
      <path d={lower(elbow, hand)} stroke={shortSleeve ? look.skin : sleeve} strokeWidth={shortSleeve ? 5 : 6.8}>
        {alt ? anim(lower(elbow, hand), lower(alt.elbow, alt.hand)) : null}
      </path>
      <ellipse cx={hand[0]} cy={hand[1]} rx="2.9" ry="3.3" fill={look.skin} stroke="none">
        {alt ? (
          <>
            <animate attributeName="cx" {...cycle(String(hand[0]), String(alt.hand[0]))} dur={`${alt.dur}s`} begin={`${alt.begin}s`} repeatCount="indefinite" />
            <animate attributeName="cy" {...cycle(String(hand[1]), String(alt.hand[1]))} dur={`${alt.dur}s`} begin={`${alt.begin}s`} repeatCount="indefinite" />
          </>
        ) : null}
      </ellipse>
    </g>
  );
}

const INK = '#2b2622';

/**
 * The company's product, drawn in its own colours so it reads at a glance:
 * a burger box or fries in McDonald's red and yellow, a red can, a Dyson
 * dryer. Drinks are centred on (0, 0) for sipping; lap items sit on ``at``.
 */
function BrandArt({ item, a, b, at }: { item: BrandItem; a: string; b: string; at: Pt }) {
  const [x, y] = at;
  const edge = tint(a, 0.35);
  switch (item) {
    case 'box':
      return (
        <g transform={`translate(${x} ${y})`}>
          {/* A clamshell burger box, lid open, the burger peeking out. */}
          <path d="M-11 -1 L11 -1 L9.6 6.5 L-9.6 6.5 Z" fill={a} stroke={edge} strokeWidth="0.5" />
          <path d="M-11 -1 L-9.6 -9 L9.6 -9 L11 -1 Z" fill={tint(a, -0.12)} stroke={edge} strokeWidth="0.5" />
          <path d="M-4 -5.5 Q0 -9 4 -5.5" stroke={b} strokeWidth="1.6" fill="none" strokeLinecap="round" />
          <path d="M-7 -1.4 Q0 -7.6 7 -1.4 Z" fill="#d9a35b" />
          <rect x="-7.4" y="-1.8" width="14.8" height="1.4" rx="0.7" fill="#7aa34f" />
          <rect x="-7" y="-0.6" width="14" height="2" rx="1" fill="#6b4029" />
          <path d="M-4 2.6 Q0 5.4 4 2.6" stroke={b} strokeWidth="1.6" fill="none" strokeLinecap="round" />
        </g>
      );
    case 'fries':
      return (
        <g transform={`translate(${x} ${y})`}>
          {/* A carton of fries: golden sticks above a branded red sleeve. */}
          {[-5, -2.6, -0.2, 2.2, 4.6, -3.8, 1, 3.4].map((fx, i) => (
            <rect key={i} x={fx - 0.8} y={-13 + (i % 3) * 1.6} width="1.7" height="10" rx="0.6" fill={i % 2 ? '#f2c14e' : '#e8b23a'} stroke="#c9902a" strokeWidth="0.3" />
          ))}
          <path d="M-7 -4 Q0 -1.5 7 -4 L5.6 7 L-5.6 7 Z" fill={a} stroke={edge} strokeWidth="0.5" />
          <path d="M-3 0.5 Q-1.5 -2.4 0 0.8 Q1.5 -2.4 3 0.5" stroke={b} strokeWidth="1.2" fill="none" strokeLinecap="round" />
        </g>
      );
    case 'sundae':
      return (
        <g transform={`translate(${x} ${y})`}>
          {/* A dessert cup with a swirl and a spoon. */}
          <path d="M-5 -6 L5 -6 L4 5 L-4 5 Z" fill="#fbf8f1" stroke="#cfc6b6" strokeWidth="0.5" />
          <rect x="-5" y="-2" width="10" height="2.6" fill={a} />
          <path d="M-4.6 -6 Q-3 -10 0 -9 Q3 -11 4.6 -6 Z" fill="#fbf4e8" stroke="#d9cfbd" strokeWidth="0.4" />
          <path d="M-2 -8 Q0 -9.4 2 -8" stroke={tint(b, 0.15)} strokeWidth="1" fill="none" />
          <path d="M2 -7 L5 -14" stroke="#e6e1d6" strokeWidth="1.2" strokeLinecap="round" />
        </g>
      );
    case 'bag':
      return (
        <g transform={`translate(${x} ${y})`}>
          {/* A meal bag with a handle and the brand's mark. */}
          <path d="M-8 -6 L8 -6 L9 7 L-9 7 Z" fill={a} stroke={edge} strokeWidth="0.5" />
          <path d="M-4 -6 Q-4 -12 0 -12 Q4 -12 4 -6" stroke={b} strokeWidth="1.6" fill="none" />
          <path d="M-3.4 2.4 Q-1.7 -2.4 0 2.6 Q1.7 -2.4 3.4 2.4" stroke={b} strokeWidth="1.5" fill="none" strokeLinecap="round" />
        </g>
      );
    case 'soda':
      return (
        <g>
          {/* A branded paper cup with a lid and a straw. */}
          <path d="M-3.8 -5 L3.8 -5 L3 6 L-3 6 Z" fill="#fbf8f1" stroke="#d9cfbd" strokeWidth="0.4" />
          <path d="M-3.6 -2.6 L3.6 -2.6 L3.3 2.4 L-3.3 2.4 Z" fill={a} />
          <path d="M-1.6 0.6 Q-0.8 -1.4 0 0.7 Q0.8 -1.4 1.6 0.6" stroke={b} strokeWidth="0.8" fill="none" strokeLinecap="round" />
          <rect x="-4.2" y="-6.6" width="8.4" height="1.8" rx="0.8" fill="#eceae4" stroke="#cfc6b6" strokeWidth="0.3" />
          <path d="M0.6 -6.4 L2 -11.5" stroke={b === '#ffffff' ? a : b} strokeWidth="1.1" strokeLinecap="round" />
        </g>
      );
    case 'can':
      return (
        <g>
          <rect x="-3.1" y="-5.2" width="6.2" height="10.4" rx="1.4" fill={a} stroke={edge} strokeWidth="0.4" />
          <path d="M-3 -0.6 Q0 -2.6 3 0.2" stroke={b} strokeWidth="1" fill="none" />
          <rect x="-2.7" y="-5.7" width="5.4" height="1.2" rx="0.6" fill="#d9dde2" />
          <rect x="-2.2" y="-4.4" width="1" height="7.6" rx="0.5" fill="#ffffff" opacity="0.35" />
        </g>
      );
    case 'glassbottle':
      return (
        <g>
          {/* The contoured glass bottle: dark drink, the brand's label. */}
          <path d="M-1.3 -11 L1.3 -11 L1.6 -6.5 Q3.6 -4 3 -1 Q2.4 1 3 3 Q3.4 5.6 2.4 6.6 L-2.4 6.6 Q-3.4 5.6 -3 3 Q-2.4 1 -3 -1 Q-3.6 -4 -1.6 -6.5 Z" fill="#3b1f17" stroke={INK} strokeWidth="0.4" />
          <rect x="-3.1" y="-1.6" width="6.2" height="3.2" rx="0.6" fill={a} />
          <path d="M-2 0.6 Q0 -0.8 2 0.4" stroke={b} strokeWidth="0.7" fill="none" />
          <rect x="-1.5" y="-12.2" width="3" height="1.4" rx="0.4" fill={a} />
          <rect x="-1.7" y="-5" width="0.8" height="9" rx="0.4" fill="#ffffff" opacity="0.25" />
        </g>
      );
    case 'coffee':
      return (
        <g>
          <path d="M-3.6 -5 L3.6 -5 L2.8 5.6 L-2.8 5.6 Z" fill="#fbf8f1" stroke="#d9cfbd" strokeWidth="0.4" />
          <rect x="-3.4" y="-1.6" width="6.8" height="3.4" fill={a} />
          <circle cx="0" cy="0.1" r="1.3" fill={b} />
          <rect x="-4" y="-6.6" width="8" height="1.8" rx="0.8" fill={tint(a, 0.2)} />
        </g>
      );
    case 'iced':
      return (
        <g>
          <path d="M-3.8 -5 L3.8 -5 L3 6 L-3 6 Z" fill="#e8dcc8" opacity="0.9" stroke="#c9bba2" strokeWidth="0.4" />
          <path d="M-3.4 -1 L3.4 -1 L3 6 L-3 6 Z" fill="#b07a4f" />
          <circle cx="0" cy="1.6" r="1.4" fill={a} />
          <path d="M-4.2 -5.2 Q0 -8.4 4.2 -5.2 Z" fill="#f4f1ea" opacity="0.9" />
          <path d="M1 -7 L2.4 -12" stroke={a} strokeWidth="1.1" strokeLinecap="round" />
        </g>
      );
    case 'vacuum':
      return (
        <g transform={`translate(${x} ${y}) rotate(14) scale(1.35)`}>
          {/* A cordless stick vacuum: grip and motor in the hand, a clear
              cyclone bin, a long wand down to the floor head. */}
          <rect x="-0.9" y="2" width="1.8" height="22" rx="0.9" fill={b} stroke={INK} strokeWidth="0.35" />
          <path d="M-5 24 L5 24 Q6.4 24 6.4 25.6 L6.4 27 L-6.4 27 L-6.4 25.6 Q-6.4 24 -5 24 Z" fill={a} stroke={INK} strokeWidth="0.4" />
          <rect x="-5.6" y="26.6" width="11.2" height="1" rx="0.5" fill={INK} />
          <rect x="-2.6" y="-10" width="5.2" height="11" rx="2.4" fill="#d7e3ea" opacity="0.9" stroke={INK} strokeWidth="0.4" />
          <path d="M-2.2 -7 H2.2 M-2.2 -4.6 H2.2 M-2.2 -2.2 H2.2" stroke="#9fb3bf" strokeWidth="0.5" />
          <circle cx="0" cy="-12" r="3.2" fill={a} stroke={INK} strokeWidth="0.4" />
          <circle cx="0" cy="-12" r="1.2" fill={b} />
          <path d="M2.6 -10 Q6.6 -9 5.6 -3 L3 -2" stroke={a} strokeWidth="1.6" fill="none" strokeLinecap="round" />
        </g>
      );
    case 'phone':
      return (
        <g transform={`translate(${x} ${y}) rotate(-12)`}>
          <rect x="-3.8" y="-7.2" width="7.6" height="12.4" rx="1.8" fill={a} />
          <rect x="-3" y="-6.2" width="6" height="10" rx="1" fill="#cfe0f2" />
          <circle cx="0" cy="-5.6" r="0.5" fill={b} />
        </g>
      );
    case 'compact':
      return (
        <g transform={`translate(${x} ${y}) rotate(-14)`}>
          <ellipse cx="0" cy="-4" rx="5.4" ry="4.6" fill={a} stroke={edge} strokeWidth="0.5" />
          <ellipse cx="0" cy="-4" rx="4" ry="3.3" fill="#e8eef3" />
          <ellipse cx="0" cy="3" rx="5.4" ry="3.2" fill={tint(a, 0.12)} stroke={edge} strokeWidth="0.5" />
        </g>
      );
    case 'lipstick':
      return (
        <g transform={`translate(${x} ${y}) rotate(-20)`}>
          <rect x="-2.2" y="-1" width="4.4" height="8" rx="0.8" fill="#2d3036" />
          <rect x="-2.2" y="-2.4" width="4.4" height="1.6" fill={b} />
          <path d="M-1.6 -2.4 L-1.6 -7 L1.6 -9 L1.6 -2.4 Z" fill={a} />
        </g>
      );
    case 'bottle':
      return (
        <g>
          <rect x="-3.2" y="-7" width="6.4" height="13" rx="2" fill={a} stroke={INK} strokeWidth="0.3" />
          <rect x="-2" y="-9.6" width="4" height="3" rx="0.8" fill={b} />
          <path d="M-2 0 L2 -2" stroke={b} strokeWidth="1.1" strokeLinecap="round" />
        </g>
      );
    case 'shopper':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-8 -6 L8 -6 L9 7 L-9 7 Z" fill={a} stroke={edge} strokeWidth="0.5" />
          <path d="M-4 -6 Q-4 -11.5 0 -11.5 Q4 -11.5 4 -6" stroke={tint(a, 0.4)} strokeWidth="1.3" fill="none" />
          <rect x="-4" y="-1" width="8" height="3" rx="0.6" fill={b} />
        </g>
      );
    default:
      return null;
  }
}

function PropAt({ prop, at, motion, begin, brand }: { prop: Prop; at: Pt; motion: boolean; begin: number; brand?: HumanLook['brand'] }) {
  const [x, y] = at;
  switch (prop) {
    case 'brand':
    case 'brandsip':
      return brand ? <BrandArt item={brand.item} a={brand.a} b={brand.b} at={at} /> : null;
    case 'phone':
      return (
        <g transform={`translate(${x} ${y}) rotate(-12)`}>
          <rect x="-3.6" y="-7" width="7.2" height="12" rx="1.6" fill="#2b2f36" />
          <rect x="-2.8" y="-6" width="5.6" height="9.6" rx="1" fill="#bcd6f2">
            {motion ? <animate attributeName="fill" values="#bcd6f2;#e4f0fc;#bcd6f2;#c9def5;#bcd6f2" dur="4s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </rect>
          {/* Thumb scrolling. */}
          <ellipse cx="1.6" cy="1" rx="1.8" ry="2.2" fill="#d9b394" opacity="0.9">
            {motion ? <animate attributeName="cy" values="2;-2;2" dur="1.6s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </ellipse>
        </g>
      );
    case 'can':
      return (
        <g>
          <rect x="-3" y="-5" width="6" height="10" rx="1.4" fill="#c7cbd1" />
          <rect x="-3" y="-2.6" width="6" height="5" fill="#b8323a" />
          <rect x="-2.6" y="-5.4" width="5.2" height="1.2" rx="0.6" fill="#e3e6ea" />
        </g>
      );
    case 'cup':
      return (
        <g>
          <path d="M-3.4 -5 L3.4 -5 L2.6 5 L-2.6 5 Z" fill="#f4f1ea" />
          <rect x="-3.2" y="-1.4" width="6.4" height="3.2" fill="#8b6a45" />
          <rect x="-3.8" y="-6.6" width="7.6" height="1.8" rx="0.8" fill="#e6e1d6" />
        </g>
      );
    case 'book':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-12 -7 Q-6 -9 0 -6 Q6 -9 12 -7 L12 4 Q6 2 0 5 Q-6 2 -12 4 Z" fill="#f6f1e6" />
          <path d="M-12 4 Q-6 2 0 5 Q6 2 12 4 L12 5.5 Q6 3.5 0 6.5 Q-6 3.5 -12 5.5 Z" fill={PALETTE.navy} />
          {[-9, -6, -3].map((ly) => (
            <path key={ly} d={`M-10 ${ly + 4} Q-6 ${ly + 3} -2 ${ly + 4.4}`} stroke="#d9cfbd" strokeWidth="0.45" fill="none" />
          ))}
          <g>
            <path d="M0 -6 Q5 -8.4 10.5 -6.6 L10.5 3.4 Q5 1.8 0 4.6 Z" fill="#fbf8f1" stroke="#ded5c4" strokeWidth="0.4" />
            {motion ? (
              <animateTransform attributeName="transform" type="scale" values="1 1;1 1;-0.25 1;1 1;1 1" keyTimes="0;0.8;0.87;0.94;1" dur="9s" begin={`${begin}s`} repeatCount="indefinite" />
            ) : null}
          </g>
          <path d="M0 -6 L0 5" stroke="#d7ccb7" strokeWidth="0.6" />
        </g>
      );
    case 'notebook':
      return (
        <g transform={`translate(${x} ${y}) rotate(-6)`}>
          <rect x="-8" y="-6" width="16" height="12" rx="1.2" fill={PALETTE.mustard} />
          <rect x="-7" y="-5" width="14" height="10" rx="0.8" fill="#fbf8f1" />
          {[-2.5, 0, 2.5].map((ly) => (
            <path key={ly} d={`M-5 ${ly} L5 ${ly}`} stroke="#cfc6b6" strokeWidth="0.5" />
          ))}
          <path d="M3 -1 L9 -9" stroke="#2b2f36" strokeWidth="1.1" strokeLinecap="round">
            {motion ? <animateTransform attributeName="transform" type="translate" values="0 0;-3 1;-6 0;-3 1;0 0" dur="2.4s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </path>
        </g>
      );
    case 'football':
      return (
        <g transform={`translate(${x} ${y})`}>
          <circle r="7" fill="#fbfaf6" stroke="#3a3632" strokeWidth="0.7" />
          <path d="M0 -2.6 L2.5 -0.8 L1.6 2.1 L-1.6 2.1 L-2.5 -0.8 Z" fill="#2b2826" />
          <path d="M0 -2.6 L0 -6.9 M2.5 -0.8 L6.6 -2.1 M1.6 2.1 L4.1 5.6 M-1.6 2.1 L-4.1 5.6 M-2.5 -0.8 L-6.6 -2.1" stroke="#3a3632" strokeWidth="0.6" />
          <path d="M-1.6 -6.8 L1.6 -6.8 L0 -5.6 Z M5.8 -3.6 L6.9 0.2 L5.6 -0.4 Z M-5.8 -3.6 L-6.9 0.2 L-5.6 -0.4 Z" fill="#2b2826" />
          {motion ? <animateTransform attributeName="transform" type="rotate" values="0;0;-14;10;0;0" keyTimes="0;0.7;0.76;0.82;0.88;1" dur="8s" begin={`${begin}s`} repeatCount="indefinite" additive="sum" /> : null}
        </g>
      );
    case 'camera':
      return (
        <g transform={`translate(${x} ${y})`}>
          <rect x="-8" y="-5" width="16" height="10" rx="2" fill="#2d3036" />
          <rect x="-6.5" y="-7.2" width="5" height="2.6" rx="0.8" fill="#2d3036" />
          <circle cx="1" cy="0.2" r="4" fill="#4a4f58" stroke="#c9ced6" strokeWidth="0.8" />
          <circle cx="1" cy="0.2" r="2" fill="#7fa3c9">
            {motion ? <animate attributeName="fill" values="#7fa3c9;#b9d3ec;#7fa3c9" dur="6s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </circle>
          <rect x="4.5" y="-3.8" width="2.2" height="1.4" rx="0.4" fill="#e9c46a" />
        </g>
      );
    case 'burger':
      return (
        <g transform={`translate(${x} ${y})`}>
          {/* An open takeaway box with a burger in it. */}
          <path d="M-11 -1 L11 -1 L9.5 6 L-9.5 6 Z" fill="#e7d7b8" stroke="#b8a37f" strokeWidth="0.5" />
          <path d="M-11 -1 L-9 -8 L9 -8 L11 -1 Z" fill="#efe3c9" stroke="#b8a37f" strokeWidth="0.5" opacity="0.8" />
          <path d="M-7 -2 Q0 -9.5 7 -2 Z" fill="#d9a35b" />
          <rect x="-7.6" y="-2.4" width="15.2" height="1.6" rx="0.8" fill="#7aa34f" />
          <rect x="-7.2" y="-1" width="14.4" height="2.4" rx="1" fill="#6b4029" />
          <rect x="-7" y="1.3" width="14" height="1.8" rx="0.9" fill="#d9a35b" />
          {[-3, 0, 3].map((sx) => (
            <ellipse key={sx} cx={sx} cy="-5.6" rx="0.5" ry="0.3" fill="#f6ead2" />
          ))}
        </g>
      );
    case 'controller':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-9 -3 Q-6 -5.5 0 -5 Q6 -5.5 9 -3 Q11.5 2.5 9 5 Q6.5 6 4.5 2.5 L-4.5 2.5 Q-6.5 6 -9 5 Q-11.5 2.5 -9 -3 Z" fill="#33363d" />
          <path d="M-6.4 -1.4 L-6.4 1.6 M-7.9 0.1 L-4.9 0.1" stroke="#c9ced6" strokeWidth="0.9" />
          <circle cx="5.6" cy="-1.1" r="0.9" fill="#e07a6a" />
          <circle cx="7.2" cy="0.6" r="0.9" fill="#7fb07a">
            {motion ? <animate attributeName="r" values="0.9;0.5;0.9" dur="0.9s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </circle>
          <circle cx="4" cy="0.6" r="0.9" fill="#7fa3c9" />
        </g>
      );
    case 'compact':
      return (
        <g transform={`translate(${x} ${y}) rotate(-14)`}>
          <ellipse cx="0" cy="-4" rx="5.4" ry="4.6" fill="#e6b7b0" stroke="#b07f78" strokeWidth="0.5" />
          <ellipse cx="0" cy="-4" rx="4" ry="3.3" fill="#e8eef3" />
          <ellipse cx="0" cy="3" rx="5.4" ry="3.2" fill="#d9a29b" stroke="#b07f78" strokeWidth="0.5" />
          <path d="M-2.2 -5.4 L0.6 -2.4" stroke="#ffffff" strokeWidth="0.7" opacity="0.8" />
        </g>
      );
    case 'bottle':
      return (
        <g>
          <rect x="-3.2" y="-7" width="6.4" height="13" rx="2" fill="#5b8fc7" />
          <rect x="-2" y="-9.6" width="4" height="3" rx="0.8" fill="#2d3036" />
          <rect x="-3.2" y="-2" width="6.4" height="3" fill="#ffffff" opacity="0.5" />
        </g>
      );
    case 'laptop':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-13 -16 L13 -16 L14 -1 L-14 -1 Z" fill="#c9ced6" />
          <path d="M-11 -14 L11 -14 L12 -3 L-12 -3 Z" fill="#cfe0f2">
            {motion ? <animate attributeName="fill" values="#cfe0f2;#e2eefa;#cfe0f2" dur="5s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </path>
          <rect x="-17" y="-1" width="34" height="3.4" rx="1.4" fill="#aeb4be" />
        </g>
      );
    default:
      return null;
  }
}

// Objects too big to hold in a lap stand beside the person instead.
const BIG_PROPS = new Set(['dutch-bike', 'surf-board', 'camping-tent', 'guitar', 'golf-flag', 'fishing-pole', 'rolling-suitcase', 'toolbox']);

/** Whether a catalogue prop stands on the ground beside its owner. */
export function propStands(key: string | undefined): boolean {
  const icon = key ? PROPS_BY_KEY[key]?.icon : undefined;
  return Boolean(icon && BIG_PROPS.has(icon));
}

/**
 * A woodcut object from game-icons.net, centred on ``at``, coloured like the
 * rest of the illustration: its own colour as a soft light-to-shade fill, a
 * darker ink outline, and no paper halo.
 */
export function IconProp({ name, at, size = 20, tilt = 0 }: { name: string; at: Pt; size?: number; tilt?: number }) {
  const uid = useId().replace(/:/g, '');
  const entry = PROPS_BY_KEY[name];
  const body = entry?.icon ? PROP_ICONS[entry.icon] : undefined;
  if (!entry || !body) return null;
  const color = entry.color ?? '#5a6170';
  const painted = body.replace(/fill="currentColor"/g, `fill="url(#pf-${uid})"`);
  return (
    <g transform={`translate(${at[0]} ${at[1]}) rotate(${tilt + (UPRIGHT[entry.icon ?? ''] ?? 0)})`}>
      <svg
        x={-size / 2}
        y={-size / 2}
        width={size}
        height={size}
        viewBox={`0 0 ${PROP_ICON_SIZE} ${PROP_ICON_SIZE}`}
        overflow="visible"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id={`pf-${uid}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor={tint(color, -0.38)} />
            <stop offset="0.55" stopColor={color} />
            <stop offset="1" stopColor={tint(color, 0.25)} />
          </linearGradient>
        </defs>
        <g
          stroke={tint(color, 0.55)}
          strokeWidth="12"
          strokeLinejoin="round"
          paintOrder="stroke"
          dangerouslySetInnerHTML={{ __html: painted }}
        />
      </svg>
    </g>
  );
}

// Turns that stand a long object up straight (the icons are drawn diagonally).
const UPRIGHT: Record<string, number> = {
  'fishing-pole': -45,
  guitar: -45,
  'tennis-racket': -45,
};

/** The company's product set down beside someone; its base sits at (x, y). */
function SideAt({ item, x, y }: { item: SideItem; x: number; y: number }) {
  switch (item) {
    case 'burger':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-7 0 L7 0 L6.4 -5 L-6.4 -5 Z" fill="#e7d7b8" stroke="#b8a37f" strokeWidth="0.5" />
          <path d="M-6.6 -5 Q0 -10.5 6.6 -5 Z" fill="#efe3c9" stroke="#b8a37f" strokeWidth="0.5" />
          <path d="M-2.5 -2.5 L2.5 -2.5" stroke="#c9a46a" strokeWidth="0.8" strokeLinecap="round" />
        </g>
      );
    case 'can':
      return (
        <g transform={`translate(${x} ${y - 5})`}>
          <PropAt prop="can" at={[0, 0]} motion={false} begin={0} />
        </g>
      );
    case 'cup':
      return (
        <g transform={`translate(${x} ${y - 5})`}>
          <PropAt prop="cup" at={[0, 0]} motion={false} begin={0} />
        </g>
      );
    default:
      return null;
  }
}

/** Company at someone's feet, standing on the ground at (x, y), facing ``d``. */
function FloorAt({ item, x, y, d, motion, begin, coat }: { item: FloorItem; x: number; y: number; d: number; motion: boolean; begin: number; coat: string }) {
  switch (item) {
    case 'dog':
      return (
        <g transform={`translate(${x} ${y}) scale(${d} 1)`}>
          <ellipse cx="0" cy="0.5" rx="11" ry="2.2" fill="#3a2c20" opacity="0.12" />
          {/* A sitting dog, looking up toward its person. */}
          <path d="M-8 0 Q-10 -9 -5 -13 Q-1 -15 2 -12 L4 -2 Q4 0 2 0 Z" fill={coat} />
          <path d="M-9 -1 Q-15 -3 -14 -8" stroke={coat} strokeWidth="2.2" fill="none" strokeLinecap="round">
            {motion ? <animateTransform attributeName="transform" type="rotate" values="0 -9 -1;14 -9 -1;0 -9 -1;14 -9 -1;0 -9 -1" dur="1.4s" begin={`${begin}s`} repeatCount="indefinite" /> : null}
          </path>
          <path d="M1 0 L1.5 -6 M4 0 L3.6 -6" stroke={tint(coat, 0.15)} strokeWidth="2" strokeLinecap="round" />
          <g>
            <ellipse cx="4.5" cy="-16" rx="5" ry="4.4" fill={coat} />
            <ellipse cx="9" cy="-14.8" rx="2.6" ry="1.9" fill={tint(coat, -0.2)} />
            <circle cx="10.8" cy="-15.2" r="0.9" fill="#2b2420" />
            <circle cx="6" cy="-17.4" r="0.7" fill="#2b2420" />
            <path d="M1.5 -19.5 Q0 -15 2.4 -13" fill={tint(coat, 0.2)} stroke={tint(coat, 0.2)} strokeWidth="1.6" strokeLinecap="round" />
            <path d="M2 -12.5 L6 -12" stroke="#c0392b" strokeWidth="1" />
          </g>
        </g>
      );
    case 'skateboard':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-14 -2.5 Q-16 -2.5 -16 -1 L16 -1 Q16 -2.5 14 -2.5 Z" fill="#c96f4a" />
          <rect x="-16" y="-1.4" width="32" height="1.4" fill="#2d3036" />
          <circle cx="-10" cy="0.6" r="1.6" fill="#f1e5c8" stroke="#8f8571" strokeWidth="0.4" />
          <circle cx="10" cy="0.6" r="1.6" fill="#f1e5c8" stroke="#8f8571" strokeWidth="0.4" />
        </g>
      );
    case 'shopping':
      return (
        <g transform={`translate(${x} ${y})`}>
          <path d="M-7 0 L-6 -13 L6 -13 L7 0 Z" fill="#d9c9a8" stroke="#a8977a" strokeWidth="0.5" />
          <path d="M-3 -13 Q-3 -18 0 -18 Q3 -18 3 -13" stroke="#6b5a45" strokeWidth="0.9" fill="none" />
          <path d="M2 0 L3 -11 L13 -11 L13.5 0 Z" fill="#24466b" />
          <path d="M5.5 -11 Q5.5 -15 8 -15 Q10.5 -15 10.5 -11" stroke="#1b2f4b" strokeWidth="0.9" fill="none" />
        </g>
      );
    case 'pram':
      return (
        <g transform={`translate(${x} ${y}) scale(${-d} 1)`}>
          <circle cx="-8" cy="-3.5" r="3.5" fill="none" stroke="#3a3f49" strokeWidth="1.2" />
          <circle cx="8" cy="-3.5" r="3.5" fill="none" stroke="#3a3f49" strokeWidth="1.2" />
          <path d="M-12 -10 Q-12 -22 2 -22 L2 -10 Z" fill="#7d9bb8" />
          <path d="M-12 -10 L12 -10 Q12 -4 0 -4 Q-12 -4 -12 -10 Z" fill="#a9c1da" />
          <path d="M12 -10 L18 -24 L21 -24" stroke="#3a3f49" strokeWidth="1.2" fill="none" strokeLinecap="round" />
        </g>
      );
    default:
      return null;
  }
}

export type SeatPose = 'together' | 'crossed' | 'lean';

interface FigureProps {
  look: HumanLook;
  turn?: number;
  /** Where the face points (-1..1), if not the way the body sits. */
  gaze?: number;
  /** Idle animations on (off when the viewer asks for reduced motion). */
  motion?: boolean;
  /** Seconds to offset this person's loops so a group never moves in step. */
  begin?: number;
}

/** Head plus its idle life: a glance toward the neighbour, a laugh for the lively. */
function LivingHead({ look, turn, motion, begin, eyesDown, lift = 0 }: { look: HumanLook; turn: number; motion: boolean; begin: number; eyesDown: boolean; lift?: number }) {
  const glance = turn >= 0 ? 5 : -5;
  return (
    <g transform={lift ? `translate(0 ${lift})` : undefined}>
      <g>
        <HumanHead look={look} turn={turn} eyesDown={eyesDown} />
        {motion ? (
          look.extravert ? (
            <animateTransform
              attributeName="transform"
              type="rotate"
              values="0 0 -62;0 0 -62;-5 0 -62;2 0 -62;-4 0 -62;0 0 -62;0 0 -62"
              keyTimes="0;0.78;0.82;0.85;0.88;0.92;1"
              dur="11s"
              begin={`${begin}s`}
              repeatCount="indefinite"
            />
          ) : (
            <animateTransform
              attributeName="transform"
              type="rotate"
              values={`0 0 -62;0 0 -62;${glance} 0 -62;${glance} 0 -62;0 0 -62;0 0 -62`}
              keyTimes="0;0.6;0.66;0.8;0.86;1"
              dur="12s"
              begin={`${begin}s`}
              repeatCount="indefinite"
            />
          )
        ) : null}
      </g>
    </g>
  );
}

/**
 * A person sitting at (0, 0), seen three-quarter on: their thighs run toward
 * the side they face (``turn`` < 0 faces left), knees bend, feet rest about
 * 50 below the seat.
 */
/** A fishing rod leaning beside its owner: butt on the ground, line and hook from the tip. */
function FishingRod({ x, d }: { x: number; d: number }) {
  const tip: Pt = [x + d * 16, -78];
  return (
    <g>
      <path d={`M${x} 51 L${tip[0]} ${tip[1]}`} stroke="#6b4a32" strokeWidth="1.6" strokeLinecap="round" />
      <path d={`M${x} 51 L${x + d * 2.4} 36`} stroke="#3a2c20" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx={x + d * 3.6} cy="33" r="2.6" fill="#c9ced6" stroke="#5a6170" strokeWidth="0.6" />
      <path d={`M${tip[0]} ${tip[1]} Q${tip[0] + d * 8} ${tip[1] + 20} ${tip[0] + d * 6} ${tip[1] + 42}`} stroke="#8f8571" strokeWidth="0.5" fill="none" />
      <path d={`M${tip[0] + d * 6} ${tip[1] + 42} q${d * 1.6} 2.6 ${d * -0.6} 3.4`} stroke="#5a6170" strokeWidth="0.8" fill="none" strokeLinecap="round" />
      <circle cx={tip[0] + d * 6} cy={tip[1] + 38} r="1.1" fill="#d0533f" />
    </g>
  );
}

/** A long object (guitar, board, bike, suitcase) standing upright on the ground beside the bench. */
function Leaning({ name, x, d }: { name: string; x: number; d: number }) {
  if (name === 'fishing') return <FishingRod x={x} d={d} />;
  const size = 46;
  return <IconProp name={name} at={[x, 53 - size / 2]} size={size} tilt={d * -6} />;
}

/**
 * Their hobby, next to them: a long thing leaning upright right beside them,
 * a small object in the free hand (when the other hand holds a drink) or set
 * on the seat against their hip. Never at their feet pointing at a shoe.
 */
function SecondProp({ name, x, d, motion, begin, freeHand }: { name: string; x: number; d: number; motion: boolean; begin: number; freeHand?: Pt }) {
  const entry = PROPS_BY_KEY[name];
  if (!entry) return null;
  if (propStands(name) || name === 'fishing') return <Leaning name={name} x={x} d={d} />;
  const at: Pt = freeHand ? [freeHand[0], freeHand[1] - 6] : [x, -8];
  if (entry.drawn && entry.drawn !== 'icon') {
    return (
      <g transform={`translate(${at[0]} ${at[1]}) scale(0.75)`}>
        <PropAt prop={entry.drawn} at={[0, 0]} motion={motion && entry.drawn === 'football'} begin={begin} />
      </g>
    );
  }
  return <IconProp name={name} at={at} size={freeHand ? 18 : 17} tilt={d * -6} />;
}

export function HumanSeated({ look, pose = 'together', turn = 0, gaze, motion = false, begin = 0 }: FigureProps & { pose?: SeatPose }) {
  const sw = look.build;
  const d = turn < 0 ? -1 : 1;
  const lean = pose === 'lean';
  const trouser = look.trousers;
  const far = look.skirt ? tint(look.skin, 0.1) : tint(trouser, 0.16);
  const near = look.skirt ? tint(look.skin, 0.03) : trouser;
  const prop = look.prop;
  const raised = prop === 'brand' && ['phone', 'compact', 'lipstick'].includes(look.brand?.item ?? '');
  const eyesDown = ['phone', 'book', 'laptop', 'notebook', 'burger', 'controller', 'compact', 'brand'].includes(prop) && !raised;
  const drink = prop === 'can' || prop === 'cup' || prop === 'bottle' || prop === 'brandsip';
  const lap = (x: number, y: number): Pt => [x * 1 + d * 9, y];
  let leftHand: Pt = lap(-6, -8);
  let rightHand: Pt = lap(6, -8);
  let propAt: Pt = lap(0, -8);
  if (prop === 'phone' || raised) {
    rightHand = [5, -34];
    leftHand = [-4, -28];
    propAt = [4, -38];
  } else if (prop === 'brand') {
    // A box, fries, a dessert or a bag held in the lap with both hands.
    leftHand = lap(-9, -11);
    rightHand = lap(9, -11);
    propAt = lap(0, -13);
  } else if (drink) {
    rightHand = lean ? lap(4, -4) : [6, -38];
    leftHand = lap(-6, -8);
    propAt = rightHand;
  } else if (prop === 'book') {
    leftHand = lap(-10, -16);
    rightHand = lap(10, -16);
    propAt = lap(0, -16);
  } else if (prop === 'notebook') {
    leftHand = lap(-6, -14);
    rightHand = lap(5, -18);
    propAt = lap(-1, -15);
  } else if (prop === 'laptop') {
    leftHand = lap(-8, -10);
    rightHand = lap(8, -10);
    propAt = lap(0, -10);
  } else if (prop === 'football') {
    leftHand = lap(-8, -13);
    rightHand = lap(8, -13);
    propAt = lap(0, -14);
  } else if (prop === 'camera') {
    leftHand = [-7, -40];
    rightHand = [8, -40];
    propAt = [0, -42];
  } else if (prop === 'burger') {
    leftHand = lap(-10, -11);
    rightHand = lap(10, -11);
    propAt = lap(0, -13);
  } else if (prop === 'controller') {
    leftHand = lap(-8, -14);
    rightHand = lap(8, -14);
    propAt = lap(0, -14);
  } else if (prop === 'compact') {
    rightHand = [5, -34];
    leftHand = [-4, -28];
    propAt = [4, -36];
  } else if (prop === 'icon' && !propStands(look.iconProp)) {
    leftHand = lap(-9, -12);
    rightHand = lap(9, -12);
    propAt = lap(0, -18);
  }
  const rightElbow: Pt = [sw + 1, -30];
  const sip = drink && motion && !lean ? { elbow: [sw - 3, -44] as Pt, hand: [3, -71] as Pt, dur: 10, begin } : undefined;
  // Leaning forward: the upper body tips toward the knees.
  const tip = lean ? `rotate(${d * 9} 0 -6)` : undefined;
  return (
    <g>
      <ellipse cx={d * 12} cy="52" rx={sw + 18} ry="4" fill="#3a2c20" opacity="0.13" />
      <SideAt item={look.side} x={-d * (sw + 9)} y={-1} />
      <FloorAt item={look.floor} x={-d * (sw + 20)} y={52} d={d} motion={motion} begin={begin} coat={look.hair === '#c9c4bc' ? '#b98a5a' : '#c79a64'} />
      {/* Legs, drawn facing right and mirrored for people facing left. */}
      <g transform={d < 0 ? 'scale(-1 1)' : undefined}>
        {/* Far leg. */}
        <path d="M-6 -11 L22 -10 Q28 -9 28 -3 L27 2 L-6 2 Z" fill={far} />
        <path d="M20 -3 L28 -3 L27 45 L20.5 45 Z" fill={far} />
        <path d="M19.5 44 L27.5 44 Q34 46 34.5 50 L19.5 50 Z" fill={tint(look.shoes, 0.08)} />
        {pose === 'crossed' ? (
          <>
            {/* Near leg crossed over the far knee, foot dangling. */}
            <path d="M-6 -14 L22 -16 Q29 -15 29.5 -9 L28 -4 L-6 -1 Z" fill={near} />
            <path d="M23 -10 L30.5 -8 L39 26 L32 28.5 Z" fill={near} />
            <path d="M31.5 27 L39 25 Q45 26 46 30 L33 32 Z" fill={look.shoes} />
          </>
        ) : (
          <>
            <path d="M-4 -8 L26 -6 Q32 -5 32 1 L31 6 L-4 6 Z" fill={near} />
            <path d="M24 0 L32.5 0 L31.5 47 L24.5 47 Z" fill={near} />
            <path d="M24 46 L32 46 Q39 48 39.5 52 L24 52 Z" fill={look.shoes} />
          </>
        )}
        {look.skirt ? <path d="M-15 -14 L15 -14 L30 0 L28 8 L-12 7 Z" fill={trouser} /> : null}
        <path d="M-4 -8 L26 -6 Q32 -5 32 1" stroke={LINE} strokeWidth="0.4" fill="none" />
      </g>
      <g transform={tip}>
        {motion ? <animateTransform attributeName="transform" type="translate" values="0 0;0 -0.8;0 0" dur="4.6s" begin={`${begin}s`} repeatCount="indefinite" additive="sum" /> : null}
        <Torso look={look} />
        <LivingHead look={look} turn={gaze ?? turn} motion={motion} begin={begin + 1.3} eyesDown={eyesDown} />
        <Arm look={look} shoulder={[-sw + 2.5, -55]} elbow={[-sw - 1, -30]} hand={leftHand} />
        <Arm look={look} shoulder={[sw - 2.5, -55]} elbow={rightElbow} hand={rightHand} alt={sip} />
        {drink ? (
          <g transform={`translate(${propAt[0]} ${propAt[1] - 4})`}>
            <g>
              {sip ? (
                <animateTransform
                  attributeName="transform"
                  type="translate"
                  {...cycle('0 0', `${sip.hand[0] - propAt[0]} ${sip.hand[1] - propAt[1]}`)}
                  dur={`${sip.dur}s`}
                  begin={`${sip.begin}s`}
                  repeatCount="indefinite"
                />
              ) : null}
              <PropAt prop={prop} at={[0, 0]} motion={motion} begin={begin} brand={look.brand} />
            </g>
          </g>
        ) : prop === 'icon' ? (
          propStands(look.iconProp) ? null : <IconProp name={look.iconProp ?? ''} at={propAt} size={21} tilt={d * -6} />
        ) : (
          <PropAt prop={prop} at={propAt} motion={motion} begin={begin} brand={look.brand} />
        )}
      </g>
      {prop === 'icon' && propStands(look.iconProp) ? <Leaning name={look.iconProp ?? ''} x={d * (sw + 26)} d={d} /> : null}
      {look.second ? (
        <SecondProp
          name={look.second}
          x={
            // The rod and guitar lean by the knee, as if just put down; wide
            // things (bike, board, suitcase) stand behind, clear of the legs.
            look.second === 'fishing' || look.second === 'guitar'
              ? d * (sw + 16)
              : propStands(look.second)
                ? -d * (sw + 24)
                : -d * (sw + 5)
          }
          d={d}
          motion={motion}
          begin={begin}
          freeHand={drink && !lean ? leftHand : undefined}
        />
      ) : null}
    </g>
  );
}

/** A person standing with their feet at y = 84, hips at y = 0. */
export function HumanStanding({ look, turn = 0, gaze, motion = false, begin = 0 }: FigureProps) {
  const trouser = look.trousers;
  const sw = look.build;
  const prop = look.prop;
  const drink = prop === 'can' || prop === 'cup' || prop === 'bottle' || prop === 'brandsip';
  const raised = prop === 'brand' && ['phone', 'compact', 'lipstick'].includes(look.brand?.item ?? '');
  const held = prop === 'camera' || prop === 'burger' || prop === 'controller' || (prop === 'brand' && !raised) || (prop === 'icon' && !propStands(look.iconProp));
  const handheld = prop === 'phone' || prop === 'compact' || raised;
  const rightHand: Pt = handheld ? [5, -34] : drink ? [6, -38] : held ? [7, -38] : prop === 'football' ? [sw + 1, -26] : [sw - 1, -4];
  const leftHand: Pt = handheld ? [-4, -28] : held ? [-7, -38] : [-sw + 1, -4];
  const sip = drink && motion ? { elbow: [sw - 3, -44] as Pt, hand: [3, -71] as Pt, dur: 10, begin } : undefined;
  return (
    <g>
      <ellipse cx="2" cy="86" rx={sw + 6} ry="3.6" fill="#3a2c20" opacity="0.13" />
      <path d="M-11 -8 L-1 -8 L-2.5 80 L-9 80 Z" fill={look.skirt ? tint(look.skin, 0.04) : trouser} />
      <path d="M1 -8 L11 -8 L9.5 80 L3 80 Z" fill={look.skirt ? tint(look.skin, 0.1) : tint(trouser, 0.18)} />
      {look.skirt ? <path d={`M${-sw + 1} -8 Q0 -4 ${sw - 1} -8 L${sw + 2} 24 Q0 27 ${-sw - 2} 24 Z`} fill={trouser} /> : null}
      <path d="M-10 79 L-2 79 L-1.5 85 L-13 85 Q-14 81 -10 79 Z" fill={look.shoes} />
      <path d="M3 79 L10 79 Q14 81 13.5 85 L2.5 85 Z" fill={look.shoes} />
      <Torso look={look} />
      <LivingHead look={look} turn={gaze ?? turn} motion={motion} begin={begin + 1.3} eyesDown={handheld} />
      <Arm look={look} shoulder={[-sw + 2.5, -55]} elbow={[-sw - 2, -30]} hand={leftHand} />
      <Arm look={look} shoulder={[sw - 2.5, -55]} elbow={[sw + 1, -30]} hand={rightHand} alt={sip} />
      {drink ? (
        <g transform={`translate(${rightHand[0]} ${rightHand[1] - 4})`}>
          <g>
            {sip ? (
              <animateTransform
                attributeName="transform"
                type="translate"
                {...cycle('0 0', `${sip.hand[0] - rightHand[0]} ${sip.hand[1] - rightHand[1]}`)}
                dur={`${sip.dur}s`}
                begin={`${sip.begin}s`}
                repeatCount="indefinite"
              />
            ) : null}
            <PropAt prop={prop} at={[0, 0]} motion={motion} begin={begin} brand={look.brand} />
          </g>
        </g>
      ) : handheld ? (
        <PropAt prop={prop} at={[4, -38]} motion={motion} begin={begin} brand={look.brand} />
      ) : held && prop === 'icon' ? (
        <IconProp name={look.iconProp ?? ''} at={[0, -40]} size={21} />
      ) : prop === 'icon' ? (
        <IconProp name={look.iconProp ?? ''} at={[(sw + 22) * (turn < 0 ? -1 : 1), 62]} size={42} />
      ) : held ? (
        <PropAt prop={prop} at={[0, -40]} motion={motion} begin={begin} brand={look.brand} />
      ) : prop === 'football' ? (
        <PropAt prop="football" at={[sw + 4, -22]} motion={motion} begin={begin} />
      ) : null}
      <FloorAt item={look.floor} x={-(sw + 18) * (turn < 0 ? -1 : 1)} y={85} d={turn < 0 ? -1 : 1} motion={motion} begin={begin} coat="#c79a64" />
      {look.side !== 'none' ? <SideAt item={look.side} x={sw + 14} y={85} /> : null}
      {look.second ? (
        propStands(look.second) ? (
          <IconProp name={look.second} at={[sw + 20, 60]} size={50} tilt={-7} />
        ) : (
          <IconProp name={look.second} at={[-sw - 4, -6]} size={17} />
        )
      ) : null}
    </g>
  );
}

/** Head and shoulders, for portraits. Same drawing as the full figure. */
export function HumanBust({ look }: { look: HumanLook }): ReactNode {
  return (
    <g>
      <Torso look={look} />
      <HumanHead look={look} turn={0.15} />
    </g>
  );
}
