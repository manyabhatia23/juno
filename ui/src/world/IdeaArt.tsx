// A sketch of the post itself: what the photo would show, drawn in clean modern
// line art on a soft tint of the brand, with the brand's colours on the things
// that matter. The drawing follows the idea's own words. A carousel or reel is
// told in frames, one picture per beat ("Packed lunch Monday." is a lunchbox);
// a single post is one scene: teammates at a table, a phone showing a deal, a
// vacuum in a hallway.

import type { ReactNode } from 'react';

const INK = '#231f1c';
const SKIN = '#f3d9c3';

interface Plate {
  brand: string;
  second: string;
  tint: string;
}

/** Mix a #rrggbb colour towards white. */
function soften(hex: string, keep: number): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return '#f4f1ea';
  const n = parseInt(m[1], 16);
  const mix = (v: number) => Math.round(v * keep + 255 * (1 - keep));
  return `rgb(${mix(n >> 16)}, ${mix((n >> 8) & 255)}, ${mix(n & 255)})`;
}

/** Everything inside draws as ink outlines unless it sets its own fill. */
function Ink({ children, width = 2.6 }: { children: ReactNode; width?: number }) {
  return (
    <g fill="none" stroke={INK} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round">
      {children}
    </g>
  );
}

// ------------------------------------------------------------------ objects

function Burger({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-52 -6 Q-50 -44 0 -44 Q50 -44 52 -6 Z" fill="#eebc72" />
        <path d="M-26 -30 l5 -2 M-4 -36 l5 -1 M18 -28 l5 2" />
        <path d="M-56 -4 Q-40 8 -26 -2 Q-12 8 2 -2 Q16 8 30 -2 Q44 8 56 -4" fill="#8fb85a" />
        <rect x="-52" y="6" width="104" height="13" rx="6.5" fill="#6d4128" />
        <path d="M-46 6 L46 6 L30 16 L10 7 Z" fill={p.second} />
        <path d="M-50 22 L50 22 Q50 40 30 40 L-30 40 Q-50 40 -50 22 Z" fill="#eebc72" />
      </Ink>
    </g>
  );
}

function Fries({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        {[-22, -12, -2, 8, 18].map((fx, i) => (
          <rect key={fx} x={fx} y={-46 + (i % 2) * 8} width="8" height="46" rx="2" fill="#f2c452" />
        ))}
        <path d="M-30 -12 Q0 2 30 -12 L22 44 L-22 44 Z" fill={p.brand} />
      </Ink>
    </g>
  );
}

function Cup({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M6 -40 L14 -72" />
        <path d="M-24 -36 L24 -36 L18 40 L-18 40 Z" fill="#fffdf8" />
        <path d="M-22.5 -14 L22.5 -14 L20 16 L-20 16 Z" fill={p.brand} />
        <rect x="-28" y="-44" width="56" height="9" rx="4" fill="#fffdf8" />
      </Ink>
    </g>
  );
}

function Can({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-26 -52 L26 -52 L30 -42 L30 46 L26 54 L-26 54 L-30 46 L-30 -42 Z" fill={p.brand} />
        <path d="M-30 -8 Q0 -30 30 -6 L30 14 Q0 -8 -30 14 Z" fill="#fffdf8" />
        <path d="M-18 -60 L18 -60 L26 -52 L-26 -52 Z" fill="#dfe3e6" />
      </Ink>
    </g>
  );
}

function CoffeeCup({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-30 -36 L30 -36 L22 50 L-22 50 Z" fill="#fffdf8" />
        <circle cx="0" cy="6" r="15" fill={p.brand} />
        <rect x="-35" y="-48" width="70" height="13" rx="5" fill={p.second} />
        <path d="M-12 -62 q-6 -8 0 -14 q6 -6 0 -14 M12 -62 q-6 -8 0 -14 q6 -6 0 -14" />
      </Ink>
    </g>
  );
}

/** A cordless stick vacuum on its dock against the wall. */
function StickVacuum({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-2 -60 L-2 112" strokeWidth="7" stroke={INK} />
        <path d="M-2 -60 L-2 112" strokeWidth="3.4" stroke="#c7ccd2" />
        <path d="M-40 112 L34 112 Q44 112 44 124 L44 132 L-52 132 L-52 124 Q-52 112 -40 112 Z" fill={p.brand} />
        <circle cx="-34" cy="134" r="6" fill={INK} />
        <circle cx="28" cy="134" r="6" fill={INK} />
        <rect x="-22" y="-142" width="40" height="84" rx="16" fill="#d8e5ec" />
        <path d="M-20 -122 H16 M-20 -104 H16 M-20 -86 H16" />
        <circle cx="-2" cy="-156" r="24" fill={p.brand} />
        <circle cx="-2" cy="-156" r="10" fill="#fffdf8" />
        <path d="M20 -148 Q50 -142 46 -100 L18 -92" strokeWidth="7" stroke={INK} />
        <path d="M20 -148 Q50 -142 46 -100 L18 -92" strokeWidth="3.4" stroke={p.second} />
      </Ink>
    </g>
  );
}

/** A hair dryer with a slim handle and a round barrel, side on. */
function HairDryer({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-58 -62 L58 -62 Q72 -62 72 -46 Q72 -30 58 -30 L-58 -30 Q-72 -30 -72 -46 Q-72 -62 -58 -62 Z" fill={p.brand} />
        <path d="M58 -62 Q72 -62 72 -46 Q72 -30 58 -30 Q46 -46 58 -62 Z" fill="#fffdf8" />
        <path d="M-40 -30 L-24 86 Q-20 96 -8 94 Q2 92 0 80 L-12 -30 Z" fill={p.second} />
        <path d="M-6 94 q8 30 44 34" />
        <path d="M86 -60 h26 M90 -46 h34 M86 -32 h26" />
      </Ink>
    </g>
  );
}

/** A tall air purifier with a loop on top. */
function Purifier({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-36 -40 Q-44 -130 0 -136 Q44 -130 36 -40 L24 -40 Q32 -118 0 -122 Q-32 -118 -24 -40 Z" fill={p.brand} />
        <rect x="-40" y="-40" width="80" height="150" rx="14" fill="#fffdf8" />
        {[-20, -6, 8, 22, 36, 50, 64, 78].map((ly) => (
          <path key={ly} d={`M-28 ${ly} H28`} />
        ))}
        <path d="M-66 -96 q-14 8 -6 22 M72 -96 q14 8 6 22 M-56 -120 q-12 6 -6 16 M62 -120 q12 6 6 16" stroke={p.second} />
      </Ink>
    </g>
  );
}

function BeautyBottle({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <rect x="-36" y="-30" width="72" height="120" rx="14" fill={p.second} />
        <rect x="-24" y="4" width="48" height="52" rx="4" fill="#fffdf8" />
        <path d="M-14 22 H14 M-14 36 H14" />
        <rect x="-16" y="-54" width="32" height="24" fill={p.brand} />
        <rect x="-8" y="-94" width="16" height="40" rx="8" fill="#fffdf8" />
      </Ink>
    </g>
  );
}

function ShoppingBag({ p, x, y, s = 1 }: { p: Plate; x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Ink>
        <path d="M-58 -44 L58 -44 L70 96 L-70 96 Z" fill={p.brand} />
        <path d="M-26 -44 Q-26 -96 0 -96 Q26 -96 26 -44" strokeWidth="4" />
        <rect x="-32" y="4" width="64" height="38" rx="4" fill="#fffdf8" />
      </Ink>
    </g>
  );
}

/** The brand's own product, by what it sells and what the idea talks about. */
function HeroProduct({ p, category, text, x, y, s = 1 }: { p: Plate; category: string; text: string; x: number; y: number; s?: number }) {
  if (category === 'tech') {
    if (/purifier|air quality|filter|cadr|pollen|allerg/i.test(text)) return <Purifier p={p} x={x} y={y} s={s} />;
    if (/hair|airwrap|dryer|styl|supersonic|blow/i.test(text)) return <HairDryer p={p} x={x} y={y} s={s} />;
    return <StickVacuum p={p} x={x} y={y} s={s} />;
  }
  if (category === 'drinks') return <Can p={p} x={x} y={y} s={s} />;
  if (category === 'coffee') return <CoffeeCup p={p} x={x} y={y} s={s} />;
  if (category === 'beauty') return <BeautyBottle p={p} x={x} y={y} s={s} />;
  if (category === 'food') return <Burger p={p} x={x} y={y} s={s} />;
  return <ShoppingBag p={p} x={x} y={y} s={s} />;
}

function Head({ x, y, r = 30, hair, tone = SKIN }: { x: number; y: number; r?: number; hair: string; tone?: string }) {
  return (
    <Ink>
      <circle cx={x} cy={y} r={r} fill={tone} />
      <path d={`M${x - r} ${y - 2} Q${x - r} ${y - r - 8} ${x} ${y - r - 6} Q${x + r} ${y - r - 8} ${x + r} ${y - 2} Q${x + r * 0.5} ${y - r * 0.55} ${x - r} ${y - 2} Z`} fill={hair} />
      <path d={`M${x - r * 0.3} ${y + r * 0.42} Q${x} ${y + r * 0.62} ${x + r * 0.3} ${y + r * 0.42}`} />
    </Ink>
  );
}

// ------------------------------------------------------------- story frames
// Small drawings, centred on (0, 0) and about 100 wide, one per beat of a post.

function Lunchbox({ p }: { p: Plate }) {
  return (
    <Ink>
      <path d="M-20 -46 Q-20 -64 0 -64 Q20 -64 20 -46" />
      <rect x="-50" y="-46" width="100" height="84" rx="10" fill={p.second} />
      <rect x="-40" y="-34" width="48" height="60" rx="5" fill="#fffdf8" />
      <path d="M-34 -8 Q-16 -26 2 -8 L2 2 L-34 2 Z" fill="#eebc72" />
      <path d="M-34 8 H2" />
      <circle cx="28" cy="-12" r="12" fill="#c8483a" />
      <path d="M28 -24 q2 -7 8 -8" />
      <rect x="16" y="8" width="24" height="16" rx="4" fill="#8fb85a" />
    </Ink>
  );
}

function ClockFace({ p, minutes }: { p: Plate; minutes: number | null }) {
  return (
    <g>
      <Ink>
        <circle cx="0" cy="-16" r="50" fill="#fffdf8" />
        <circle cx="0" cy="-16" r="50" stroke={p.brand} strokeWidth="6" />
        {[0, 90, 180, 270].map((deg) => (
          <path key={deg} d="M0 -56 V-48" transform={`rotate(${deg} 0 -16)`} />
        ))}
        <path d="M0 -16 V-48" strokeWidth="3.5" />
        <path d="M0 -16 L0 22" strokeWidth="3.5" stroke={p.brand} />
        <circle cx="0" cy="-16" r="3.5" fill={INK} />
      </Ink>
      {minutes ? (
        <text x="0" y="62" textAnchor="middle" fontSize="24" fontWeight="700" fill={INK} fontFamily="inherit">
          {minutes} min
        </text>
      ) : null}
    </g>
  );
}

function PricePhone({ p }: { p: Plate }) {
  return (
    <Ink>
      <rect x="-36" y="-70" width="72" height="136" rx="11" fill="#2b2622" />
      <rect x="-30" y="-60" width="60" height="116" rx="5" fill="#fffdf8" />
      <path d="M-22 -46 H22 M-22 -32 H12" stroke="#b9b0a4" />
      <path d="M-22 -14 H22" />
      <rect x="-22" y="-6" width="44" height="36" rx="6" fill={p.brand} />
      <path d="M0 2 V22 M7 6 Q0 1 -6 6 Q-8 11 0 12 Q8 13 6 18 Q0 23 -7 18" stroke="#fffdf8" strokeWidth="2.4" />
      <path d="M-16 42 l6 6 l10 -11" stroke={p.brand} strokeWidth="3.5" />
    </Ink>
  );
}

function QueueLine({ p }: { p: Plate }) {
  return (
    <g>
      <Ink>
        <rect x="-52" y="-74" width="104" height="30" rx="4" fill={p.brand} />
        <path d="M-42 -59 H-16 M-8 -59 H16 M24 -59 H42" stroke="#fffdf8" />
        <path d="M-56 -30 H56 V-14 H-56 Z" fill="#fffdf8" />
        <path d="M-40 66 Q-40 34 -22 32 Q-4 34 -4 66 Z" fill={soften(p.brand, 0.55)} />
        <path d="M-4 66 Q-4 16 14 14 Q32 16 32 66 Z" fill={p.second} />
        <path d="M18 66 Q18 40 34 38 Q50 40 50 66 Z" fill={p.brand} />
      </Ink>
      <Head x={-22} y={14} r={15} hair="#5a3b22" />
      <Head x={14} y={-4} r={15} hair="#1c1512" tone="#a56f47" />
      <Head x={34} y={22} r={14} hair="#2c2019" tone="#d9a77e" />
    </g>
  );
}

function TeamMeal({ p }: { p: Plate }) {
  return (
    <g>
      <Ink>
        <path d="M-58 22 Q-58 -8 -36 -10 Q-14 -8 -14 22 Z" fill={p.brand} />
        <path d="M-22 22 Q-22 -16 0 -18 Q22 -16 22 22 Z" fill={p.second} />
        <path d="M14 22 Q14 -8 36 -10 Q58 -8 58 22 Z" fill={p.brand} />
      </Ink>
      <Head x={-36} y={-28} r={16} hair="#5a3b22" />
      <Head x={0} y={-36} r={16} hair="#1c1512" tone="#a56f47" />
      <Head x={36} y={-28} r={16} hair="#2c2019" tone="#d9a77e" />
      <Ink>
        <rect x="-62" y="22" width="124" height="44" rx="5" fill="#fffdf8" />
      </Ink>
      <Burger p={p} x={-32} y={32} s={0.34} />
      <Fries p={p} x={2} y={36} s={0.32} />
      <Burger p={p} x={36} y={32} s={0.34} />
    </g>
  );
}

function BalancePhone({ p }: { p: Plate }) {
  return (
    <Ink>
      <rect x="-36" y="-70" width="72" height="136" rx="11" fill="#2b2622" />
      <rect x="-30" y="-60" width="60" height="116" rx="5" fill="#fffdf8" />
      <circle cx="0" cy="-24" r="20" fill={soften(p.brand, 0.14)} />
      <path d="M-9 -24 l7 7 l12 -14" stroke={p.brand} strokeWidth="4" />
      <path d="M-20 12 H20" strokeWidth="5" />
      <path d="M-20 28 H4 M-20 40 H12" stroke="#b9b0a4" />
      <path d="M44 -28 q8 10 0 20 M52 -36 q14 18 0 36" stroke={p.brand} />
    </Ink>
  );
}

function ProductShelf({ p }: { p: Plate }) {
  return (
    <g>
      <Ink>
        <rect x="-62" y="-70" width="124" height="134" rx="6" fill="#fffdf8" />
        <path d="M-62 -14 H62 M-62 42 H62" strokeWidth="4" />
        {[-44, -14, 16, 40].map((x, i) => (
          <rect key={x} x={x} y={-52 + (i % 2) * 6} width="18" height={38 - (i % 2) * 6} rx="4" fill={i % 2 ? p.second : p.brand} />
        ))}
        {[-40, -8, 26].map((x, i) => (
          <rect key={x} x={x} y={2 + (i % 2) * 8} width="22" height={40 - (i % 2) * 8} rx="5" fill={i % 2 ? p.brand : soften(p.brand, 0.5)} />
        ))}
      </Ink>
    </g>
  );
}

function ShoppingList({ p }: { p: Plate }) {
  return (
    <Ink>
      <path d="M-44 -68 H44 V60 L28 50 L12 60 L-4 50 L-20 60 L-44 50 Z" fill="#fffdf8" />
      {[-46, -18, 10].map((y, i) => (
        <g key={y}>
          <rect x="-32" y={y} width="16" height="16" rx="3" fill={i < 2 ? p.brand : '#fffdf8'} />
          {i < 2 ? <path d={`M-28 ${y + 8} l3 4 l6 -8`} stroke="#fffdf8" /> : null}
          <path d={`M-8 ${y + 8} H32`} />
        </g>
      ))}
    </Ink>
  );
}

function StarReviews({ p }: { p: Plate }) {
  const star = 'M0 -9 L2.6 -3 L9 -2.6 L4 1.6 L5.6 8 L0 4.5 L-5.6 8 L-4 1.6 L-9 -2.6 L-2.6 -3 Z';
  return (
    <Ink>
      <rect x="-40" y="-72" width="80" height="140" rx="11" fill="#2b2622" />
      <rect x="-34" y="-62" width="68" height="120" rx="5" fill="#fffdf8" />
      {[0, 1, 2, 3, 4].map((i) => (
        <path key={i} d={star} transform={`translate(${-26 + i * 13} -42) scale(0.62)`} fill={i === 0 ? p.brand : '#fffdf8'} strokeWidth="2.4" />
      ))}
      <path d="M-24 -20 H24 M-24 -6 H24 M-24 8 H8" />
      <path d="M-24 30 H24 M-24 42 H4" stroke="#b9b0a4" />
    </Ink>
  );
}

const WEEKDAY_RE = /\b(mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?\b/i;

function frameObject(words: string, p: Plate, category: string, text: string): ReactNode {
  if (/\b(packed|lunch ?box|sandwich)\b/i.test(words)) return <Lunchbox p={p} />;
  if (/\b(reviews?|ratings?|stars?|one-star)\b/i.test(words)) return <StarReviews p={p} />;
  if (/\b(shelf|shelves|routine|products|lineup|collection)\b/i.test(words)) return <ProductShelf p={p} />;
  if (/\b(list|trip|errand|stocking|gift list)\b/i.test(words)) return <ShoppingList p={p} />;
  if (/\b(balance|bank|contactless|pay(?:ment)?)\b/i.test(words)) return <BalancePhone p={p} />;
  if (/\b(team|mates|friends|colleagues|together|lads|family)\b/i.test(words)) return <TeamMeal p={p} />;
  if (/\b(minutes?|hours?|clock|break|time)\b/i.test(words)) return <ClockFace p={p} minutes={minutesIn(words)} />;
  if (/\b(price|prices|check|cost|total|deal|app|phone)\b/i.test(words)) return <PricePhone p={p} />;
  if (/\b(queue|line|wait|counter)\b/i.test(words)) return <QueueLine p={p} />;
  return <HeroProduct p={p} category={category} text={text} x={0} y={0} s={category === 'tech' ? 0.3 : 0.8} />;
}

const NUMBER_WORDS: Record<string, number> = { five: 5, ten: 10, fifteen: 15, twenty: 20, thirty: 30, forty: 40, sixty: 60 };

function minutesIn(words: string): number | null {
  const match = /(\d+|five|ten|fifteen|twenty|thirty|forty|sixty)[ -]minutes?/i.exec(words);
  if (!match) return null;
  return Number(match[1]) || NUMBER_WORDS[match[1].toLowerCase()] || null;
}

export interface Beat {
  label: string;
  words: string;
}

function sentencesOf(text: string): string[] {
  return text.split(/(?<=[.!?])\s+/).map((t) => t.trim()).filter(Boolean);
}

/** A hook's beats: one per day it names, else one per short sentence. */
export function beatsOf(hook: string, caption: string): Beat[] {
  const days = [...sentencesOf(hook), ...sentencesOf(caption)]
    .map((words) => ({ words, day: WEEKDAY_RE.exec(words)?.[1] }))
    .filter((row): row is { words: string; day: string } => Boolean(row.day))
    .map((row) => ({ label: row.day.slice(0, 3).toUpperCase(), words: row.words }));
  if (days.length >= 2) return days.slice(0, 5);
  const said = sentencesOf(hook);
  if (said.length >= 2 && said.length <= 5 && said.every((t) => t.split(/\s+/).length <= 8)) {
    return said.map((words, i) => ({ label: String(i + 1), words }));
  }
  return [];
}

/** The frames of a carousel or reel; a single post has none. */
export function framesOf(post: { format?: string | null; hook: string; caption: string; visual: string }): Beat[] {
  if (post.format !== 'carousel' && post.format !== 'reel') return [];
  const fromHook = beatsOf(post.hook, post.caption);
  if (fromHook.length) return fromHook;
  const shots = sentencesOf(post.visual).filter((t) => t.split(/\s+/).length <= 24).slice(0, 5);
  return (shots.length >= 2 ? shots : [post.hook, post.caption].filter(Boolean)).map((words, i) => ({ label: String(i + 1), words }));
}

/** One frame, filling the picture: its label and the thing that beat is about. */
function FullFrame({ p, category, text, beat }: SceneProps & { beat: Beat }) {
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <rect x="0" y="312" width="400" height="188" fill={soften(p.brand, 0.14)} />
      <g transform="translate(200 178) scale(2.05)">{frameObject(beat.words, p, category, text)}</g>
      <rect x={400 - 18 - (beat.label.length > 1 ? 70 : 42)} y="18" width={beat.label.length > 1 ? 70 : 42} height="36" rx="18" fill={p.brand} />
      <text x={400 - 18 - (beat.label.length > 1 ? 35 : 21)} y="43" textAnchor="middle" fontSize="20" fontWeight="700" fill={readableOn(p.brand)} fontFamily="inherit">
        {beat.label}
      </text>
    </g>
  );
}

function readableOn(hex: string): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return '#fffdf8';
  const n = parseInt(m[1], 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255 > 0.6 ? INK : '#fffdf8';
}

/** A whole team in kit at one table, trays down, the price board in plain view. */
function TeamTable({ p, category, text }: SceneProps) {
  const food = category === 'food';
  const players = [
    { x: 58, y: 212, hair: '#5a3b22', tone: SKIN, n: 7 },
    { x: 130, y: 192, hair: '#1c1512', tone: '#a56f47', n: 4 },
    { x: 200, y: 182, hair: '#2c2019', tone: '#d9a77e', n: 9 },
    { x: 270, y: 192, hair: '#7a4a24', tone: SKIN, n: 11 },
    { x: 342, y: 212, hair: '#1c1512', tone: '#8a5a3a', n: 2 },
  ];
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <Ink>
        <rect x="40" y="22" width="320" height="104" rx="6" fill={p.brand} />
        {[62, 166, 270].map((x) => (
          <g key={x}>
            <rect x={x} y="38" width="68" height="40" rx="4" fill="#fffdf8" />
            <path d={`M${x + 8} 92 H${x + 44}`} stroke="#fffdf8" />
            <path d={`M${x + 8} 106 H${x + 30}`} stroke={p.second} strokeWidth="4" />
          </g>
        ))}
      </Ink>
      {players.map((player) => (
        <g key={player.n}>
          <Ink>
            <path d={`M${player.x - 38} 320 Q${player.x - 38} ${player.y + 32} ${player.x} ${player.y + 28} Q${player.x + 38} ${player.y + 32} ${player.x + 38} 320 Z`} fill={p.second} />
          </Ink>
          <text x={player.x} y={player.y + 76} textAnchor="middle" fontSize="24" fontWeight="700" fill={INK} fontFamily="inherit">
            {player.n}
          </text>
          <Head x={player.x} y={player.y} r={27} hair={player.hair} tone={player.tone} />
        </g>
      ))}
      <Ink>
        <rect x="-10" y="300" width="420" height="44" rx="4" fill="#fffdf8" />
        <path d="M-10 344 H410 V500 H-10 Z" fill="#e6dccb" />
        {[50, 150, 250, 350].map((x) => (
          <rect key={x} x={x - 38} y="290" width="76" height="20" rx="4" fill={soften(p.brand, 0.3)} />
        ))}
      </Ink>
      {food ? (
        <>
          <Burger p={p} x={50} y={280} s={0.42} />
          <Fries p={p} x={150} y={272} s={0.38} />
          <Burger p={p} x={250} y={280} s={0.42} />
          <Cup p={p} x={350} y={272} s={0.42} />
        </>
      ) : (
        <HeroProduct p={p} category={category} text={text} x={200} y={272} s={0.3} />
      )}
    </g>
  );
}

// ------------------------------------------------------------------ scenes

/** Food in hand at the wheel: a windscreen, a steering wheel, a hand with lunch. */
function InCar({ p, category, text }: SceneProps) {
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill="#fffdf8" />
      <Ink>
        <path d="M-10 60 Q200 10 410 60 L410 250 L-10 250 Z" fill={p.tint} />
        <path d="M30 190 Q70 150 120 190 Q170 160 210 195 Q270 150 330 195 L330 250 L30 250 Z" fill={soften(p.brand, 0.14)} />
        <path d="M-10 250 L410 250 L410 500 L-10 500 Z" fill="#efe9dd" />
        <circle cx="110" cy="400" r="104" strokeWidth="11" />
        <circle cx="110" cy="400" r="26" fill={p.brand} />
        <path d="M84 400 L12 400 M136 400 L208 400 M110 426 L110 500" strokeWidth="9" />
      </Ink>
      <HeroProduct p={p} category={category} text={text} x={272} y={268} s={category === 'food' ? 1.08 : 0.68} />
      <Ink>
        {/* The hand holding it from below. */}
        <path d="M216 500 L232 372 Q236 340 268 336 L306 334 Q330 334 338 354 L350 400 L358 500 Z" fill={SKIN} />
        <path d="M250 340 Q252 322 268 320 M286 336 Q288 318 304 318 M318 340 Q324 324 338 326" />
      </Ink>
    </g>
  );
}

/** A hand holding a phone with the offer on its screen. */
function PhoneDeal({ p, category, text }: SceneProps) {
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <Ink>
        <circle cx="72" cy="86" r="30" fill={soften(p.second, 0.45)} stroke="none" />
        <circle cx="336" cy="170" r="20" fill={soften(p.brand, 0.3)} stroke="none" />
        <rect x="112" y="40" width="176" height="348" rx="28" fill={INK} />
        <rect x="124" y="56" width="152" height="316" rx="18" fill="#fffdf8" />
        <rect x="124" y="56" width="152" height="56" rx="16" fill={p.brand} />
        <path d="M144 84 H210" stroke="#fffdf8" strokeWidth="5" />
        <rect x="170" y="48" width="60" height="7" rx="3.5" fill={INK} stroke="none" />
      </Ink>
      <HeroProduct p={p} category={category} text={text} x={200} y={category === 'tech' ? 222 : 190} s={category === 'food' ? 0.78 : 0.34} />
      <Ink>
        <path d="M144 262 H256 M144 282 H226" />
        <rect x="144" y="306" width="112" height="40" rx="20" fill={p.second} />
        <path d="M176 326 H224" strokeWidth="4" />
        {/* Fingers round the phone's edge, palm below. */}
        <path d="M60 500 Q58 410 92 362 L112 330 Q122 316 132 328 Q138 340 128 356 L116 376 M288 300 Q306 296 310 312 Q312 326 296 332 M288 340 Q308 338 312 354 Q314 368 296 372 M288 380 Q306 380 308 396 Q308 410 292 410 L290 450 L300 500 Z" fill={SKIN} />
      </Ink>
    </g>
  );
}

/** Friends round a table, sharing food or talking over the product. */
function Friends({ p, category, text }: SceneProps) {
  const food = category === 'food' || category === 'drinks' || category === 'coffee';
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <Ink>
        <rect x="40" y="48" width="120" height="86" rx="4" fill="#fffdf8" />
        <path d="M100 48 V134 M40 90 H160" />
        <path d="M250 130 q0 -30 30 -48 q30 18 30 48 Z" fill="#a9c28a" />
        <path d="M280 130 V150 M262 150 H298" />
      </Ink>
      <Ink>
        <path d="M18 400 Q24 268 96 262 Q168 268 174 400 Z" fill={p.brand} />
        <path d="M144 400 Q150 240 208 236 Q266 240 272 400 Z" fill={p.second} />
        <path d="M232 400 Q238 268 308 262 Q378 268 384 400 Z" fill={soften(p.brand, 0.45)} />
      </Ink>
      <Head x={96} y={214} hair="#2c2019" />
      <Head x={208} y={186} hair="#5a3b22" tone="#d9a77e" />
      <Head x={308} y={214} hair="#1c1512" tone="#a56f47" />
      <Ink>
        <path d="M-10 372 L410 372 L410 500 L-10 500 Z" fill="#d9b98e" />
        <path d="M-10 396 H410" />
      </Ink>
      {food ? (
        <>
          <Burger p={p} x={120} y={352} s={0.62} />
          <Fries p={p} x={222} y={344} s={0.72} />
          <Cup p={p} x={312} y={342} s={0.68} />
        </>
      ) : (
        <>
          <HeroProduct p={p} category={category} text={text} x={200} y={category === 'tech' ? 320 : 340} s={0.34} />
          <Ink>
            <rect x="60" y="346" width="70" height="20" rx="3" fill="#fffdf8" />
            <rect x="282" y="340" width="28" height="44" rx="6" fill={INK} />
          </Ink>
        </>
      )}
    </g>
  );
}

/** A drive-thru window: the bag handed over from the hatch. */
function DriveThru({ p, category, text }: SceneProps) {
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <Ink>
        <rect x="-10" y="40" width="420" height="52" fill={p.brand} />
        <path d="M-10 92 L410 92 L410 360 L-10 360 Z" fill="#fffdf8" />
        <rect x="46" y="124" width="210" height="150" rx="6" fill={soften(p.second, 0.25)} />
        <path d="M46 274 H256" strokeWidth="9" />
        <rect x="290" y="130" width="74" height="110" rx="4" fill={p.tint} />
        <path d="M304 156 H350 M304 180 H350 M304 204 H336" />
        <path d="M-10 360 H410 V500 H-10 Z" fill="#c8c2b6" />
        <path d="M0 430 H70 M120 430 H190 M240 430 H310 M360 430 H410" strokeWidth="5" stroke="#fffdf8" />
        <path d="M126 274 L126 234 Q128 212 150 212 L174 214 Q182 218 180 228 L180 274 Z" fill={SKIN} />
      </Ink>
      <Head x={150} y={174} r={27} hair="#2c2019" />
      <Ink>
        <path d="M124 208 Q150 222 176 208 L186 262 L114 262 Z" fill={p.brand} />
      </Ink>
      {category === 'food' || category === 'drinks' || category === 'coffee' ? (
        <g>
          <Ink>
            <path d="M172 276 L240 276 L250 360 L164 360 Z" fill="#c79a66" />
            <path d="M172 276 L240 276 L236 296 L176 296 Z" fill="#b3844f" />
          </Ink>
          <Fries p={p} x={206} y={262} s={0.5} />
        </g>
      ) : (
        <HeroProduct p={p} category={category} text={text} x={210} y={330} s={0.4} />
      )}
    </g>
  );
}

/** A desk: laptop open, lunch or the product beside it. */
function Desk({ p, category, text }: SceneProps) {
  const food = category === 'food' || category === 'drinks' || category === 'coffee';
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <Ink>
        <circle cx="320" cy="92" r="42" fill="#fffdf8" />
        <path d="M320 60 V92 L344 104" />
        <rect x="40" y="56" width="108" height="78" rx="3" fill="#fffdf8" />
        <path d="M58 82 H128 M58 104 H110" />
        <path d="M-10 356 H410 V500 H-10 Z" fill="#dfc7a2" />
        <path d="M-10 380 H410" />
        <rect x="72" y="176" width="224" height="150" rx="10" fill={INK} />
        <rect x="84" y="188" width="200" height="126" rx="4" fill="#fffdf8" />
        <path d="M104 216 H220 M104 240 H262 M104 264 H200" />
        <rect x="104" y="280" width="60" height="16" rx="4" fill={p.brand} />
        <path d="M46 326 H322 L344 358 H24 Z" fill="#d7dade" />
      </Ink>
      {food ? (
        <>
          <Burger p={p} x={292} y={396} s={0.72} />
          <Cup p={p} x={70} y={400} s={0.62} />
        </>
      ) : (
        <HeroProduct p={p} category={category} text={text} x={330} y={category === 'tech' ? 300 : 380} s={0.4} />
      )}
    </g>
  );
}

/** At the counter: the menu board above, people waiting in line. */
function Counter({ p, category, text }: SceneProps) {
  const food = category === 'food' || category === 'drinks' || category === 'coffee';
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <Ink>
        <rect x="46" y="36" width="308" height="104" rx="6" fill={p.brand} />
        <rect x="66" y="56" width="78" height="42" rx="4" fill="#fffdf8" />
        <rect x="160" y="56" width="78" height="42" rx="4" fill="#fffdf8" />
        <rect x="254" y="56" width="78" height="42" rx="4" fill="#fffdf8" />
        <path d="M72 114 H134 M168 114 H230 M262 114 H324" stroke="#fffdf8" />
        <path d="M-10 262 H410 V340 H-10 Z" fill="#fffdf8" />
        <path d="M-10 340 H410 V500 H-10 Z" fill="#e6dccb" />
      </Ink>
      <Head x={212} y={196} r={26} hair="#2c2019" tone="#d9a77e" />
      <Ink>
        <path d="M172 262 Q176 226 212 224 Q248 226 252 262 Z" fill={p.second} />
      </Ink>
      {food ? <Fries p={p} x={306} y={224} s={0.72} /> : <HeroProduct p={p} category={category} text={text} x={306} y={category === 'tech' ? 228 : 216} s={0.28} />}
      <Ink>
        <path d="M30 500 Q34 392 92 386 Q150 392 154 500 Z" fill={soften(p.brand, 0.55)} />
        <path d="M190 500 Q194 410 246 404 Q298 410 302 500 Z" fill={p.brand} />
      </Ink>
      <Head x={92} y={350} r={36} hair="#5a3b22" />
      <Head x={246} y={372} r={32} hair="#1c1512" tone="#a56f47" />
    </g>
  );
}

/** The product alone, large, on a simple surface. */
function Still({ p, category, text, drink, ball, bag }: SceneProps & { drink: boolean; ball: boolean; bag: boolean }) {
  const food = category === 'food';
  return (
    <g>
      <rect x="0" y="0" width="400" height="500" fill={p.tint} />
      <circle cx="200" cy="220" r="150" fill={soften(p.second, 0.32)} />
      <path d="M-10 384 H410 V500 H-10 Z" fill={soften(p.brand, 0.16)} />
      <path d="M-10 384 H410" stroke={INK} strokeWidth="2.6" />
      {food ? (
        <>
          <Burger p={p} x={176} y={320} s={1.56} />
          {drink ? <Cup p={p} x={330} y={330} s={1.05} /> : <Fries p={p} x={332} y={332} s={1.05} />}
        </>
      ) : (
        <HeroProduct p={p} category={category} text={text} x={200} y={category === 'tech' ? 244 : 290} s={category === 'tech' ? 0.9 : 1.2} />
      )}
      {ball ? (
        <Ink>
          <circle cx="60" cy="390" r="36" fill="#fffdf8" />
          <path d="M60 372 L76 384 L70 402 L50 402 L44 384 Z" fill={INK} />
        </Ink>
      ) : null}
      {bag && food ? <ShoppingBag p={p} x={56} y={330} s={0.5} /> : null}
    </g>
  );
}

interface SceneProps {
  p: Plate;
  category: string;
  text: string;
}

type Hero = 'team' | 'phone' | 'car' | 'table' | 'queue' | 'desk' | 'window' | 'still';

const HEROES: [RegExp, Hero][] = [
  [/five-a-side|teammates|\bsquad\b|training kit|\bon the team\b/i, 'team'],
  [/drive[- ]?thr|window|pull(s|ed)? up/i, 'window'],
  [/\b(in|on|through|open|from) the app\b|\bapp deal|phone|order ahead|notification|screen|scan\b/i, 'phone'],
  [/\bcar\b|commute|truck|parking|\bvan\b|steering|road|front seat/i, 'car'],
  [/family|kids|table|dinner|friends|together|group|team|colleagues/i, 'table'],
  [/queue|\bline\b|counter|cashier|menu board|\bmenu\b/i, 'queue'],
  [/desk|office|laptop|meeting|shift|\bwork\b/i, 'desk'],
];

/** The scene for an idea, from its words and what the brand sells. */
export function sceneFor(text: string): Hero {
  return HEROES.find(([re]) => re.test(text))?.[1] ?? 'still';
}

export interface IdeaArtProps {
  text: string;
  /** What the brand sells (food, drinks, tech, beauty…); food is the default. */
  category?: string;
  brand?: string | null;
  second?: string | null;
  className?: string;
  title?: string;
  /** One frame of a carousel or reel; without it, a single scene. */
  frame?: Beat | null;
}

/** A sketch of the post's picture, 4:5, in the brand's colours. */
export function IdeaArt({ text, category = 'food', brand, second, className, title, frame = null }: IdeaArtProps) {
  const main = brand || '#1d3f6e';
  const p: Plate = { brand: main, second: second || soften(main, 0.45), tint: soften(main, 0.08) };
  const props: SceneProps = { p, category, text };
  const hero = frame ? null : sceneFor(text);
  return (
    <svg viewBox="0 0 400 500" className={className} role="img" aria-label={title ?? 'Sketch of the post'} xmlns="http://www.w3.org/2000/svg">
      {frame ? <FullFrame {...props} beat={frame} /> : null}
      {hero === 'team' ? <TeamTable {...props} /> : null}
      {hero === 'phone' ? <PhoneDeal {...props} /> : null}
      {hero === 'car' ? <InCar {...props} /> : null}
      {hero === 'table' ? <Friends {...props} /> : null}
      {hero === 'queue' ? <Counter {...props} /> : null}
      {hero === 'desk' ? <Desk {...props} /> : null}
      {hero === 'window' ? <DriveThru {...props} /> : null}
      {hero === 'still' ? (
        <Still
          {...props}
          drink={/coffee|drink|cup|soda|shake|coke|latte/i.test(text)}
          ball={/football|match|five-a-side|sport|soccer/i.test(text)}
          bag={/\bbag\b|delivery|takeaway|takeout|to go/i.test(text)}
        />
      ) : null}
    </svg>
  );
}
