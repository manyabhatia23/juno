// The Agora as a place: a warm, sunlit public square where the personas spend
// time like real people do, in small groups: two chatting on the steps, two
// on a bench, one on the fountain's edge, one leaning by the tree. Each is an
// illustrated person whose look comes from their profile, and who has their
// own things with them: the five-a-side player's football, the podcast
// listener's headphones, the dog owner's dog, and the company's product (a
// burger box, a can, a coffee). Companions talk to each other in lines built
// from their profiles. Click someone to walk over: the view moves in to their
// table, and a panel offers a chat, a call, or a conversation with the table.
// Active personas take the front groups; drafts sit further back, faded;
// rejected and retired personas are not in the square.

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent as ReactKeyboardEvent, createContext, useContext } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, MessageCircle, Phone, Users } from 'lucide-react';
import { cn } from '../lib/cn';
import type { Persona, PersonaSummary } from '../lib/api';
import { useBrand, usePersona, useStatus } from '../lib/queries';
import { HumanSeated, HumanStanding, humanLookFor, type HumanLook, type SeatPose } from './humanFigure';
import { hash } from './personaLook';
import { assignItems, categoryOf, withBrand, type Category, type Items } from './personaItems';
import { exchange, type Line } from './agoraChatter';
import { GroupConversation } from './GroupConversation';
import { PersonaPortrait } from './PersonaPortrait';
import { PersonaFacts } from './PersonaFacts';
import { PersonaPoster } from './PersonaPoster';

const W = 1200;
const H = 480;

interface Spot {
  x: number;
  y: number; // seat height, or the feet for someone standing
  turn: number; // which way they face (toward their company)
  kind: 'step' | 'bench' | 'fountain' | 'stand';
  scale: number;
  /** Index of the person they are with, for little exchanges. */
  partner?: number;
}

// Front groups first: a pair on the steps, a pair on the bench, then the
// fountain's edge, someone by the tree, and two places further back.
const SPOTS: Spot[] = [
  { x: 452, y: 392, turn: 0.6, kind: 'step', scale: 1.42, partner: 1 },
  { x: 610, y: 392, turn: -0.6, kind: 'step', scale: 1.42, partner: 0 },
  { x: 812, y: 400, turn: 0.55, kind: 'bench', scale: 1.42, partner: 3 },
  { x: 958, y: 400, turn: -0.55, kind: 'bench', scale: 1.42, partner: 2 },
  { x: 1104, y: 362, turn: -0.5, kind: 'fountain', scale: 1.2 },
  { x: 236, y: 470, turn: 0.45, kind: 'stand', scale: 1.32 },
  { x: 700, y: 330, turn: -0.3, kind: 'step', scale: 1.18, partner: 7 },
  { x: 380, y: 330, turn: 0.3, kind: 'step', scale: 1.18, partner: 6 },
];

// ------------------------------------------------------------------ the scene

// The square takes on the feel of what the brand sells.
const SCENE_TINTS: Partial<Record<Category, [string, number]>> = {
  beauty: ['#f4c6c0', 0.5],
  tech: ['#c7d3e2', 0.6],
  sport: ['#cde3c6', 0.4],
  drinks: ['#f2c6b6', 0.28],
  coffee: ['#d8bfa4', 0.4],
  retail: ['#ddd6e6', 0.42],
};

function sceneTint(category: Category): (hex: string) => string {
  const tint = SCENE_TINTS[category];
  if (!tint) return (hex) => hex;
  const [colour, share] = tint;
  const at = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16);
  return (hex) =>
    `rgb(${[0, 1, 2].map((i) => Math.round(at(hex, i) * (1 - share) + at(colour, i) * share * (at(hex, i) / 235))).join(', ')})`;
}

function Backdrop({ category }: { category: Category }) {
  const c = sceneTint(category);
  const columns = Array.from({ length: 17 }, (_, i) => 92 + i * 64);
  return (
    <g>
      <defs>
        <linearGradient id="ag-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c('#f9f1e3')} />
          <stop offset="1" stopColor={c('#f2e5cf')} />
        </linearGradient>
        <radialGradient id="ag-sun" cx="0.82" cy="0.05" r="0.55">
          <stop offset="0" stopColor={c('#fff7e3')} stopOpacity="0.95" />
          <stop offset="1" stopColor={c('#fff7e3')} stopOpacity="0" />
        </radialGradient>
        <linearGradient id="ag-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={c('#ebe0cc')} />
          <stop offset="1" stopColor={c('#e4d6bf')} />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill="url(#ag-sky)" />
      <rect width={W} height={H} fill="url(#ag-sun)" />
      {/* Distant cypresses and hills behind the colonnade. */}
      <path d="M0 230 Q160 200 330 222 T700 214 T1200 220 V260 H0 Z" fill={c('#dfe2cf')} />
      {[60, 1150, 1010].map((x, i) => (
        <path key={x} d={`M${x} ${236 - i * 4} Q${x - 9} 190 ${x} ${150 + i * 10} Q${x + 9} 190 ${x} ${236 - i * 4} Z`} fill={c('#b8c2a2')} />
      ))}
      {/* Colonnade: pale stone, light from the left. */}
      <rect x="64" y="70" width="1072" height="14" rx="2" fill={c('#efe5d4')} />
      <rect x="56" y="84" width="1088" height="12" fill={c('#e7dbc6')} />
      {columns.map((x) => (
        <g key={x}>
          <rect x={x} y="96" width="20" height="150" fill={c('#f4ece0')} />
          <rect x={x + 13} y="96" width="7" height="150" fill={c('#e3d6c1')} />
          <rect x={x - 4} y="96" width="28" height="5" rx="1.5" fill={c('#ece2d0')} />
          <rect x={x - 4} y="242" width="28" height="7" rx="1.5" fill={c('#e7dbc6')} />
        </g>
      ))}
      <rect x="40" y="248" width="1120" height="8" fill={c('#ddcfb7')} />
      {/* The paved square. */}
      <rect x="0" y="256" width={W} height={H - 256} fill="url(#ag-floor)" />
      {Array.from({ length: 13 }, (_, i) => (
        <line key={i} x1={600 + (i - 6) * 40} y1="256" x2={600 + (i - 6) * 150} y2={H} stroke={c('#d8c9b0')} strokeWidth="0.8" />
      ))}
      {[300, 352, 410, 470].map((y) => (
        <line key={y} x1="0" y1={y} x2={W} y2={y} stroke={c('#d8c9b0')} strokeWidth="0.7" />
      ))}
      {/* A plane tree on the left, its shade on the paving. */}
      <ellipse cx="200" cy="452" rx="150" ry="16" fill={c('#cbbb9c')} opacity="0.35" />
      <path d="M186 452 L192 250 L208 250 L216 452 Z" fill={c('#a08566')} />
      <path d="M200 452 L208 250 L216 452 Z" fill={c('#8b7155')} />
      <g>
        <ellipse cx="200" cy="200" rx="120" ry="78" fill={c('#a9b48f')} />
        <ellipse cx="140" cy="226" rx="70" ry="48" fill={c('#9aa680')} />
        <ellipse cx="262" cy="222" rx="74" ry="50" fill={c('#b3bd99')} />
        <ellipse cx="206" cy="160" rx="80" ry="50" fill={c('#bac39f')} />
        <ellipse cx="236" cy="236" rx="60" ry="30" fill={c('#8f9b76')} opacity="0.6" />
      </g>
      {/* A fountain on the right. */}
      <ellipse cx="1080" cy="420" rx="96" ry="14" fill={c('#cbbb9c')} opacity="0.4" />
      <path d="M984 362 L990 412 Q1080 432 1170 412 L1176 362 Z" fill={c('#e6dac5')} />
      <path d="M1080 366 L1176 362 L1170 412 Q1130 424 1080 424 Z" fill={c('#d9ccb4')} />
      <ellipse cx="1080" cy="362" rx="96" ry="12" fill={c('#efe6d6')} />
      <ellipse cx="1080" cy="362" rx="84" ry="8" fill={c('#b9d2e1')} />
      <rect x="1072" y="296" width="16" height="66" rx="3" fill={c('#ebe1cf')} />
      <ellipse cx="1080" cy="296" rx="30" ry="6" fill={c('#efe6d6')} />
      <path d="M1080 290 Q1066 270 1056 296 M1080 290 Q1094 270 1104 296" stroke={c('#b9d2e1')} strokeWidth="2" fill="none" />
      {/* Steps in the middle of the square. */}
      {[
        { y: 290, h: 40, x0: 330, x1: 770, top: '#efe6d6', face: '#e2d5bf' },
        { y: 330, h: 50, x0: 300, x1: 800, top: '#f1e8d9', face: '#e4d7c1' },
        { y: 380, h: 70, x0: 270, x1: 830, top: '#f3ebdd', face: '#e6dac5' },
      ].map((step) => (
        <g key={step.y}>
          <rect x={step.x0} y={step.y} width={step.x1 - step.x0} height="12" fill={step.top} />
          <rect x={step.x0} y={step.y + 12} width={step.x1 - step.x0} height={step.h - 12} fill={step.face} />
          <rect x={step.x0} y={step.y + 12} width={step.x1 - step.x0} height="3" fill={c('#d6c7ad')} opacity="0.6" />
        </g>
      ))}
      {/* A bench on the right of the steps, with its back. */}
      <g>
        <rect x="760" y="330" width="236" height="8" rx="2" fill={c('#8c6c4e')} />
        <rect x="760" y="344" width="236" height="8" rx="2" fill={c('#9a7a5a')} />
        <rect x="772" y="330" width="7" height="70" fill={c('#6f5640')} />
        <rect x="978" y="330" width="7" height="70" fill={c('#6f5640')} />
        <rect x="752" y="396" width="252" height="10" rx="2.5" fill={c('#a5835f')} />
        <rect x="766" y="406" width="9" height="56" fill={c('#6f5640')} />
        <rect x="982" y="406" width="9" height="56" fill={c('#6f5640')} />
      </g>
      {/* Two potted bay trees framing the steps. */}
      {[296, 1014].map((x) => (
        <g key={x}>
          <path d={`M${x - 14} 330 L${x + 14} 330 L${x + 10} 356 L${x - 10} 356 Z`} fill={c('#c98b5d')} />
          <circle cx={x} cy="316" r="16" fill={c('#9aa680')} />
        </g>
      ))}
    </g>
  );
}

// ------------------------------------------------------------------ people

interface Placed {
  persona: PersonaSummary;
  spot: Spot;
  index: number;
}

function placeAll(personas: PersonaSummary[]): Placed[] {
  const active = personas.filter((p) => p.status === 'active').sort((a, b) => hash(a.id) - hash(b.id));
  const drafts = personas.filter((p) => p.status === 'draft').sort((a, b) => hash(a.id) - hash(b.id));
  return [...active, ...drafts].slice(0, SPOTS.length).map((persona, index) => ({ persona, spot: SPOTS[index], index }));
}

function str(value: unknown): string {
  return typeof value === 'string' ? value : '';
}

function list(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string' && v.trim().length > 0) : [];
}

function short(text: string, max: number): string {
  const clean = text.replace(/\s+/g, ' ').trim();
  if (clean.length <= max) return clean;
  const cut = clean.slice(0, max);
  const at = Math.max(cut.lastIndexOf(', '), cut.lastIndexOf('. '));
  return `${(at > max * 0.5 ? cut.slice(0, at) : cut.slice(0, cut.lastIndexOf(' '))).trimEnd()}…`;
}

/** Something this person would say, in their own words. */
function voiceOf(persona: Persona | undefined, summary: PersonaSummary, max = 110): string {
  const profile = (persona?.profile ?? {}) as Record<string, unknown>;
  const quote = str(profile.quote);
  if (quote) return short(quote, max);
  const goal = list(profile.goals)[0];
  if (goal && !/\b(he|she|his|her|him|they|their)\b/i.test(goal)) return short(`I'm trying to ${goal.charAt(0).toLowerCase()}${goal.slice(1)}`, max);
  return summary.occupation ? `Long day. ${summary.occupation} life.` : 'Happy to chat.';
}

function poseFor(id: string, prop: string): SeatPose {
  if (['laptop', 'book', 'football', 'burger', 'controller'].includes(prop)) return 'together';
  return (['crossed', 'lean', 'together', 'crossed'] as SeatPose[])[hash(id) % 4];
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
  );
  useEffect(() => {
    const media = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    if (!media) return undefined;
    const onChange = () => setReduced(media.matches);
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, []);
  return reduced;
}

const STYLE = `
.ag-person, .ag-person * { cursor: pointer; outline: none !important; }
.ag-person { transition: opacity 350ms ease; }
.ag-away { opacity: 0.4; }
.ag-away:hover { opacity: 0.85; }
.ag-pool { opacity: 0; transition: opacity 350ms ease; }
.ag-person[aria-pressed='true'] .ag-pool { opacity: 1; }
.ag-body { transition: transform 420ms ease; }
.ag-listen .ag-body { transform: rotate(calc(var(--lean) * 0.8)); }
@media (prefers-reduced-motion: no-preference) {
  .ag-camera { transition: transform 900ms cubic-bezier(.65,0,.35,1); }
  .ag-slide { transition: transform 900ms cubic-bezier(.65,0,.35,1); }
  .ag-speak .ag-body { animation: ag-talk 1.5s ease-in-out infinite; }
  .ag-bubble { animation: ag-pop 260ms ease-out both; }
}
@keyframes ag-talk { 0%, 100% { transform: rotate(0deg); } 30% { transform: rotate(var(--lean)); } 60% { transform: rotate(calc(var(--lean) * 0.25)); } 80% { transform: rotate(calc(var(--lean) * 0.8)); } }
@keyframes ag-pop { from { opacity: 0; scale: 0.96; } to { opacity: 1; scale: 1; } }
`;

/** What the camera sees: a window onto the scene, in scene units. */
interface View {
  x: number;
  y: number;
  w: number;
  h: number;
}

const WIDE: View = { x: 0, y: 0, w: W, h: H };

/** Where a scene point lands in the stage, in pixels. */
function onStage(view: View, stage: { w: number; h: number }, x: number, y: number): { x: number; y: number } {
  const scale = Math.max(stage.w / view.w, stage.h / view.h);
  return {
    x: (x - view.x) * scale + (stage.w - view.w * scale) / 2,
    y: (y - view.y) * scale + (stage.h - view.h * scale) / 2,
  };
}

const MOVE_MS = 900;

function hipOf(spot: Spot): number {
  return spot.kind === 'stand' ? spot.y - 84 * spot.scale : spot.y;
}

function headTop(spot: Spot): number {
  return hipOf(spot) - 104 * spot.scale;
}

/** The people sharing a table with ``placed`` (their partner), in seat order. */
function tableOf(placed: Placed, seated: Placed[]): Placed[] {
  const partner = placed.spot.partner !== undefined ? seated.find((p) => p.spot === SPOTS[placed.spot.partner!]) : undefined;
  return partner ? [placed, partner].sort((a, b) => a.spot.x - b.spot.x) : [placed];
}

function feetOf(spot: Spot): number {
  return hipOf(spot) + (spot.kind === 'stand' ? 92 : 62) * spot.scale;
}

/** Frame a table in the stage, with headroom for what they say, wherever they sit. */
function viewFor(table: Placed[], stage: { w: number; h: number }): View {
  const left = Math.min(...table.map((p) => p.spot.x - 74 * p.spot.scale));
  const right = Math.max(...table.map((p) => p.spot.x + 74 * p.spot.scale));
  const top = Math.min(...table.map((p) => headTop(p.spot))) - 86;
  const bottom = Math.max(...table.map((p) => feetOf(p.spot))) + 10;
  const aspect = stage.w && stage.h ? stage.w / stage.h : 1.2;
  const needW = right - left + 50;
  const needH = bottom - top;
  const w = Math.min(W, Math.max(needW, needH * aspect));
  const h = w / aspect;
  const inside = (value: number, room: number) => (room <= 0 ? room / 2 : Math.min(room, Math.max(0, value)));
  return {
    x: inside((left + right) / 2 - w / 2, W - w),
    y: inside((top + bottom) / 2 - h / 2, H - h),
    w,
    h,
  };
}

function Person({
  placed,
  category,
  selected,
  looking,
  speaking,
  listening,
  away,
  motion,
  onOpen,
  onHover,
}: {
  placed: Placed;
  category: Category;
  selected: boolean;
  /** Turned to face you. */
  looking: boolean;
  speaking: boolean;
  listening: boolean;
  away: boolean;
  motion: boolean;
  onOpen: () => void;
  onHover: (on: boolean) => void;
}) {
  const { persona, spot, index } = placed;
  const look = useLook(persona, category);
  const label = [persona.name, persona.age ? String(persona.age) : null, persona.occupation].filter(Boolean).join(', ');
  const standing = spot.kind === 'stand';
  const hipY = hipOf(spot);
  const begin = (hash(persona.id) % 70) / 10 + index * 0.9;
  // Looking sideways at each other; whoever you click turns to look at you.
  const side = spot.turn < 0 ? -0.95 : 0.95;
  const [gaze, setGaze] = useState(side);
  const gazeNow = useRef(side);
  useEffect(() => {
    const goal = looking ? 0 : side;
    if (!motion) {
      gazeNow.current = goal;
      setGaze(goal);
      return undefined;
    }
    const from = gazeNow.current;
    const start = performance.now();
    let frame = 0;
    const tick = (time: number) => {
      const t = Math.min(1, (time - start) / 420);
      gazeNow.current = from + (goal - from) * (t * t * (3 - 2 * t));
      setGaze(gazeNow.current);
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [looking, side, motion]);
  function onKey(event: ReactKeyboardEvent) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onOpen();
    }
  }
  return (
    <g
      transform={`translate(${spot.x} ${hipY}) scale(${spot.scale})`}
      className={cn('ag-person', speaking && 'ag-speak', listening && 'ag-listen', away && 'ag-away')}
      style={{ '--lean': `${spot.turn < 0 ? -1.5 : 1.5}deg` } as CSSProperties}
      role="button"
      tabIndex={0}
      aria-label={`${label}${look.interests.length ? `, into ${look.interests.join(' and ')}` : ''}. Open to talk${persona.status === 'active' ? ' or call' : ''}.`}
      aria-pressed={selected}
      onClick={onOpen}
      onKeyDown={onKey}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onFocus={() => onHover(true)}
      onBlur={() => onHover(false)}
      opacity={persona.status === 'draft' ? 0.6 : 1}
    >
      <ellipse className="ag-pool" cx={standing ? 0 : (spot.turn < 0 ? -12 : 12)} cy={standing ? 88 : 56} rx={standing ? 40 : 56} ry="9" fill="#fff0c4" />
      <rect x={standing ? -34 : spot.turn < 0 ? -56 : -36} y="-106" width={standing ? 68 : 92} height={standing ? 196 : 164} fill="transparent" />
      <g className="ag-body">
        {standing ? (
          <HumanStanding look={look} turn={spot.turn} gaze={gaze} motion={motion} begin={begin} />
        ) : (
          <HumanSeated look={look} pose={poseFor(persona.id, look.prop)} turn={spot.turn} gaze={gaze} motion={motion} begin={begin} />
        )}
      </g>
    </g>
  );
}

// What everyone in the square has with them, decided once for the whole
// square so no two people hold the same thing.
const ItemsContext = createContext<Map<string, Items>>(new Map());

function useLook(persona: PersonaSummary, category: Category): HumanLook {
  const detail = usePersona(persona.id).data;
  const items = useContext(ItemsContext).get(persona.id);
  return useMemo(
    () => humanLookFor({ ...persona, profile: detail?.profile as Record<string, unknown> | undefined, category, items }),
    [persona, detail, category, items],
  );
}

type At = (x: number, y: number) => { x: number; y: number };

/** Hover: a thought in their own words, and who they are. */
function Thought({ placed, at, stageWidth }: { placed: Placed; at: At; stageWidth: number }) {
  const { persona, spot } = placed;
  const detail = usePersona(persona.id).data;
  const point = at(spot.x, headTop(spot) - 16);
  return (
    <div
      className="ag-bubble pointer-events-none absolute z-10 w-[250px] -translate-x-1/2 -translate-y-full rounded-[14px] bg-white px-3.5 py-2.5 text-left shadow-[0_8px_24px_rgba(30,30,30,0.16)] ring-1 ring-black/10"
      style={{ left: Math.min(stageWidth - 133, Math.max(133, point.x)), top: Math.max(96, point.y) }}
    >
      <p className="text-[13px] italic leading-[1.4] text-[#1c2a3f]">“{voiceOf(detail, persona, 120)}”</p>
      <p className="mt-1.5 text-[11.5px] font-medium text-[#5e6878]">
        {[persona.name, persona.age, persona.occupation].filter(Boolean).join(' · ')}
      </p>
    </div>
  );
}

/** A line said aloud to a companion, with a tail pointing at whoever is speaking. */
function Said({ placed, text, at, stageWidth }: { placed: Placed; text: string; at: At; stageWidth: number }) {
  const { spot } = placed;
  const right = spot.turn < 0;
  const point = at(spot.x + (right ? -6 : 6), headTop(spot) - 14);
  const room = 290;
  const left = right ? Math.min(stageWidth - 8, Math.max(room, point.x + 22)) : Math.min(stageWidth - room, Math.max(8, point.x - 22));
  return (
    <div
      key={text}
      className={cn(
        'ag-bubble ag-pin pointer-events-none absolute z-10 w-max max-w-[280px] -translate-y-full rounded-[16px] bg-white px-3.5 py-2 text-[14px] leading-[1.35] text-[#1c2a3f]',
        'shadow-[0_6px_18px_rgba(0,0,0,0.14)] ring-1 ring-black/8',
        right && '-translate-x-full',
      )}
      style={{ left, top: Math.max(74, point.y) }}
    >
      {text}
      <span className={cn('absolute -bottom-1.5 h-3 w-3 rotate-45 bg-white', right ? 'right-5' : 'left-5')} aria-hidden="true" />
    </div>
  );
}

/** The panel beside a table: who's here, the chosen person, and ways to talk. */
function TablePanel({
  placed,
  table,
  onPick,
  onClose,
  onGroup,
}: {
  placed: Placed;
  table: Placed[];
  onPick: (id: string) => void;
  onClose: () => void;
  onGroup: (ids: string[]) => void;
}) {
  const navigate = useNavigate();
  const { persona } = placed;
  const detail = usePersona(persona.id).data;
  const active = persona.status === 'active';
  const together = table.filter((p) => p.persona.status === 'active');
  return (
    <div
      role="dialog"
      aria-label={`${persona.name}'s table`}
      data-agora-card
      className="flex min-w-0 flex-col bg-paper-white p-5"
    >
      <button
        type="button"
        onClick={onClose}
        className="inline-flex w-fit items-center gap-1 text-[12.5px] font-medium text-smoke hover:text-ink-black"
      >
        <ArrowLeft size={13} aria-hidden="true" /> Back to the square
      </button>
      {table.length > 1 ? (
        <div className="mt-3 flex items-center gap-2">
          <span className="text-[11px] font-medium text-smoke">At this table</span>
          {table.map((p) => (
            <button
              key={p.persona.id}
              type="button"
              onClick={() => onPick(p.persona.id)}
              aria-pressed={p.persona.id === persona.id}
              className={cn(
                'flex items-center gap-1.5 rounded-full py-0.5 pr-2.5 pl-0.5 text-[12.5px] ring-1',
                p.persona.id === persona.id ? 'bg-ink-black text-paper-white ring-ink-black' : 'text-graphite ring-black/15 hover:ring-black/30',
              )}
            >
              <PersonaPortrait persona={p.persona} size={22} />
              {p.persona.name.split(' ')[0]}
            </button>
          ))}
        </div>
      ) : null}
      <div className="mt-3">
        <PersonaPoster
          personaId={persona.id}
          compact
          portrait={<PersonaPortrait persona={{ ...persona, profile: detail?.profile as Record<string, unknown> | undefined }} size={64} />}
          summary={
            <div className="flex flex-col gap-1.5">
              <p className="text-[14px] font-medium text-ink-black">
                {[persona.occupation, persona.age].filter(Boolean).join(', ')}
              </p>
              <PersonaFacts profile={detail?.profile as Record<string, unknown> | undefined} />
            </div>
          }
        />
      </div>
      <div className="mt-auto flex flex-col gap-2 pt-5">
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => navigate(`/personas/${persona.id}`)}
          className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-[9px] bg-ink-black px-3 py-2 text-[14px] font-medium text-paper-white hover:opacity-90"
        >
          <MessageCircle size={15} aria-hidden="true" /> Chat
        </button>
        {active ? (
          <button
            type="button"
            onClick={() => navigate(`/personas/${persona.id}?call=1`)}
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-[9px] bg-paper-white px-3 py-2 text-[14px] font-medium text-ink-black ring-1 ring-black/15 hover:ring-black/30"
          >
            <Phone size={15} aria-hidden="true" /> Call
          </button>
        ) : null}
      </div>
      {active ? (
        <button
          type="button"
          onClick={() => onGroup(together.length > 1 ? together.map((p) => p.persona.id) : [persona.id])}
          className="inline-flex items-center justify-center gap-1.5 rounded-[9px] bg-signal-blue/10 px-3 py-2 text-[14px] font-medium text-signal-blue hover:bg-signal-blue/15"
        >
          <Users size={15} aria-hidden="true" />
          {together.length > 1 ? `Join ${together.map((p) => p.persona.name.split(' ')[0]).join(' and ')}` : 'Start a group conversation'}
        </button>
      ) : (
        <p className="text-[12px] text-smoke">Still a draft: not yet checked, so calls and group talks are off.</p>
      )}
      </div>
    </div>
  );
}

/** Pairs of companions talk in turn; anyone alone talks to the nearest free person. */
function useConversations(seated: Placed[], profiles: Record<string, Record<string, unknown> | undefined>, paused: boolean, focusIds: string[]): Line | null {
  const [line, setLine] = useState<Line | null>(null);
  const pairs = useMemo(() => {
    const active = seated.filter((p) => p.persona.status === 'active');
    const out: Array<[Placed, Placed]> = [];
    const used = new Set<string>();
    for (const p of active) {
      if (used.has(p.persona.id)) continue;
      const partner = p.spot.partner !== undefined ? active.find((q) => q.spot === SPOTS[p.spot.partner!]) : undefined;
      const mate = partner && !used.has(partner.persona.id) ? partner : active.find((q) => q !== p && !used.has(q.persona.id));
      if (!mate) continue;
      used.add(p.persona.id);
      used.add(mate.persona.id);
      out.push([p, mate]);
    }
    return out;
  }, [seated]);
  const focusKey = focusIds.join(',');
  const ready = Object.keys(profiles).length;

  useEffect(() => {
    if (paused || !pairs.length) {
      setLine(null);
      return undefined;
    }
    // Zoomed in on a table: only that table talks.
    let talking = focusIds.length
      ? pairs.filter(([a, b]) => focusIds.includes(a.persona.id) || focusIds.includes(b.persona.id))
      : pairs;
    if (!talking.length && focusIds.length) {
      // Someone sitting alone still chats with whoever is nearest.
      const active = seated.filter((p) => p.persona.status === 'active');
      const me = active.find((p) => p.persona.id === focusIds[0]);
      const near = me
        ? active
            .filter((p) => p !== me)
            .sort((x, y) => Math.abs(x.spot.x - me.spot.x) - Math.abs(y.spot.x - me.spot.x))[0]
        : undefined;
      if (me && near) talking = [[me, near]];
    }
    if (!talking.length) {
      setLine(null);
      return undefined;
    }
    let round = 0;
    let cancelled = false;
    const timers: number[] = [];
    const play = () => {
      if (cancelled) return;
      const [a, b] = talking[round % talking.length];
      const script = exchange(
        { id: a.persona.id, profile: profiles[a.persona.id] },
        { id: b.persona.id, profile: profiles[b.persona.id] },
        Math.floor(round / talking.length),
      );
      round += 1;
      script.forEach((said, i) => timers.push(window.setTimeout(() => !cancelled && setLine(said), i * 3300)));
      timers.push(window.setTimeout(() => !cancelled && setLine(null), script.length * 3300));
      timers.push(window.setTimeout(play, script.length * 3300 + 2600));
    };
    timers.push(window.setTimeout(play, 1200));
    return () => {
      cancelled = true;
      timers.forEach((t) => window.clearTimeout(t));
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pairs, paused, focusKey, ready]);

  return line;
}

/** Registers each person's profile once it has loaded. */
function ProfileSource({ id, onProfile }: { id: string; onProfile: (id: string, profile: Record<string, unknown>) => void }) {
  const detail = usePersona(id).data;
  useEffect(() => {
    if (detail?.profile) onProfile(id, detail.profile as Record<string, unknown>);
  }, [id, detail, onProfile]);
  return null;
}

/** The illustrated square of personas, above the full list. */
export function AgoraSquare({ personas }: { personas: PersonaSummary[] }) {
  const seated = useMemo(() => placeAll(personas.filter((p) => p.status === 'active' || p.status === 'draft')), [personas]);
  const company = useStatus().data?.company;
  const [profiles, setProfiles] = useState<Record<string, Record<string, unknown> | undefined>>({});
  const onProfile = useMemo(
    () => (id: string, profile: Record<string, unknown>) => setProfiles((prev) => (prev[id] === profile ? prev : { ...prev, [id]: profile })),
    [],
  );
  const category = useMemo(() => {
    const context = seated
      .map((p) => [p.persona.segment_name, JSON.stringify(profiles[p.persona.id]?.behavior ?? ''), JSON.stringify(profiles[p.persona.id]?.context ?? '')].join(' '))
      .join(' ');
    return categoryOf(company, context);
  }, [company, seated, profiles]);
  const brand = useBrand().data;
  const items = useMemo(
    () =>
      // Everyone's own hobby first, then the company's product in their hands
      // (in its logo colours) with the hobby moved beside them.
      withBrand(
        assignItems(
          seated.map((p) => ({ id: p.persona.id, profile: profiles[p.persona.id], occupation: p.persona.occupation })),
          category,
          hash,
        ),
        seated.map((p) => p.persona.id),
        category,
        company,
        { a: brand?.accent, b: brand?.accent2 },
        new Map(seated.map((p) => [p.persona.id, profiles[p.persona.id]])),
      ),
    [seated, profiles, category, company, brand?.accent, brand?.accent2],
  );
  const [focus, setFocus] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const reduced = useReducedMotion();
  const [group, setGroup] = useState<string[] | null>(null);

  const focusPlaced = seated.find((s) => s.persona.id === focus);
  const table = focusPlaced ? tableOf(focusPlaced, seated) : [];
  // Everything is sized from the frame's width up front. The whole scene then
  // moves as one layer with the panel sliding over it, so the browser's graphics
  // chip does the work and nothing is redrawn while it moves.
  const wrapRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [frameW, setFrameW] = useState(0);
  useLayoutEffect(() => {
    const el = wrapRef.current;
    if (!el) return undefined;
    const measure = () => setFrameW(el.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [seated.length > 0]);
  const sideBySide = frameW >= 768;
  const panelW = Math.round(Math.min(440, frameW * 0.42));
  const fullW = sideBySide || focus ? frameW : 760;
  const sceneH = (fullW * H) / W;
  const stageH = focus && !sideBySide ? fullW * 0.75 : sceneH;
  // What's left of the scene once the panel covers its right side.
  const stage = { w: focus && sideBySide ? fullW - panelW : fullW, h: stageH };
  const target = useMemo(() => (focusPlaced ? viewFor(table, stage) : WIDE), [focus, stage.w, stage.h, seated]);
  const zoom = fullW ? Math.max(stage.w / target.w, stage.h / target.h) / (fullW / W) : 1;
  const shiftX = stage.w / 2 - (target.x + target.w / 2) * (fullW / W) * zoom;
  const shiftY = stage.h / 2 - (target.y + target.h / 2) * (fullW / W) * zoom;
  const at: At = (x, y) => onStage(target, stage, x, y);
  // Words and dimming wait until the camera has stopped; the panel stays while it closes.
  const [moving, setMoving] = useState(false);
  const [shown, setShown] = useState<string | null>(null);
  const [panelH, setPanelH] = useState(0);
  const panelRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (focus) setShown(focus);
    if (reduced) {
      if (!focus) setShown(null);
      return undefined;
    }
    setMoving(true);
    svgRef.current?.pauseAnimations();
    const timer = window.setTimeout(() => {
      setMoving(false);
      svgRef.current?.unpauseAnimations();
      if (!focus) setShown(null);
    }, MOVE_MS);
    return () => window.clearTimeout(timer);
  }, [focus, reduced]);
  useEffect(() => {
    const el = panelRef.current;
    if (!el) {
      setPanelH(0);
      return undefined;
    }
    const observer = new ResizeObserver(() => setPanelH(el.offsetHeight));
    observer.observe(el);
    return () => observer.disconnect();
  }, [shown]);
  const panelPlaced = seated.find((s) => s.persona.id === (focus ?? shown));
  const panelTable = panelPlaced ? tableOf(panelPlaced, seated) : [];
  const line = useConversations(seated, profiles, Boolean(group || (hover && !focus)), table.map((p) => p.persona.id));

  useEffect(() => {
    if (!focus) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setFocus(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [focus]);

  if (!seated.length) return null;
  const active = seated.filter((s) => s.persona.status === 'active').length;
  const hoverPlaced = !focus ? seated.find((s) => s.persona.id === hover) : undefined;
  const speaking = line ? seated.find((s) => s.persona.id === line.by) : undefined;

  return (
    <ItemsContext.Provider value={items}>
    <section className="flex flex-col gap-3" aria-label="The square: personas you can talk to">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[15px] text-graphite">
          <span className="font-semibold text-ink-black">Click someone to walk over to their table.</span>{' '}
          {active} {active === 1 ? 'person is' : 'people are'} in the square
          {seated.length > active ? `, plus ${seated.length - active} still being checked` : ''}.
        </p>
        {active > 1 ? (
          <button
            type="button"
            onClick={() => setGroup([])}
            className="inline-flex items-center gap-2 rounded-[10px] bg-ink-black px-4 py-2 text-[14px] font-medium text-paper-white hover:opacity-90"
          >
            <Users size={15} aria-hidden="true" /> Pick three to talk to
          </button>
        ) : null}
      </div>
      {seated.map((placed) => (
        <ProfileSource key={placed.persona.id} id={placed.persona.id} onProfile={onProfile} />
      ))}
      <div ref={wrapRef} className={cn(!focus && !sideBySide && 'overflow-x-auto')}>
        <style>{STYLE}</style>
        <div
          className={cn('force-light relative overflow-clip rounded-[16px] ring-1 ring-black/10', !focus && !sideBySide && 'w-[760px]')}
          // The paving carries on below the scene when a long profile is open.
          style={{ background: sceneTint(category)('#e4d6bf'), ...(sideBySide && focus ? { minHeight: Math.max(sceneH, panelH) } : {}) }}
          onMouseDown={(event) => {
            const element = event.target as Element;
            if (focus && !element.closest('[data-agora-card]') && !element.closest('.ag-person')) setFocus(null);
          }}
        >
          {/* The scene stays in view beside the panel, however long the profile gets. */}
          <div
            className={cn('relative overflow-hidden', sideBySide && 'sticky top-20')}
            style={frameW ? { height: stageH } : { aspectRatio: `${W} / ${H}` }}
          >
            <div
              className="ag-camera absolute top-0 left-0 origin-top-left"
              style={{
                width: fullW || '100%',
                height: sceneH || '100%',
                transform: `translate(${shiftX}px, ${shiftY}px) scale(${zoom})`,
                willChange: moving ? 'transform' : undefined,
              }}
            >
              <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="h-full w-full" role="group" aria-label="People in the square">
                <Backdrop category={category} />
                {/* Further back first, so nearer people overlap them. */}
                {[...seated]
                  .sort((a, b) => a.spot.y * a.spot.scale - b.spot.y * b.spot.scale)
                  .map((placed) => {
                    const here = table.some((p) => p.persona.id === placed.persona.id);
                    return (
                      <Person
                        key={placed.persona.id}
                        placed={placed}
                        category={category}
                        selected={focus === placed.persona.id}
                        looking={(focus === placed.persona.id && !moving) || (hover === placed.persona.id && !moving)}
                        speaking={!moving && line?.by === placed.persona.id}
                        listening={!moving && Boolean(line) && line?.by !== placed.persona.id && (here || (placed.spot.partner !== undefined && seated.find((p) => p.spot === SPOTS[placed.spot.partner!])?.persona.id === line?.by))}
                        away={Boolean(focus) && !here && !moving}
                        motion={!reduced}
                        onOpen={() => setFocus(focus === placed.persona.id ? null : placed.persona.id)}
                        onHover={(on) => setHover(on ? placed.persona.id : null)}
                      />
                    );
                  })}
              </svg>
            </div>
            {hoverPlaced && !moving ? <Thought placed={hoverPlaced} at={at} stageWidth={stage.w} /> : null}
            {speaking && line && !hoverPlaced && !moving ? <Said placed={speaking} text={line.text} at={at} stageWidth={stage.w} /> : null}
            {active > 1 && !focus ? (
              <button
                type="button"
                onClick={() => setGroup([])}
                className="absolute right-4 bottom-4 z-10 inline-flex items-center gap-2 rounded-full bg-paper-white/95 px-4 py-2 text-[13px] font-medium text-ink-black shadow-[0_6px_18px_rgba(0,0,0,0.15)] ring-1 ring-black/10 hover:bg-paper-white"
              >
                <Users size={14} aria-hidden="true" /> Gather a group and talk with them
              </button>
            ) : null}
          </div>
          {panelPlaced ? (
            <div
              ref={panelRef}
              className={cn('min-w-0 bg-paper-white', sideBySide && 'ag-slide absolute top-0 right-0 z-20 shadow-[-12px_0_30px_-20px_rgba(0,0,0,0.3)]')}
              style={sideBySide ? { width: panelW, minHeight: '100%', transform: focus ? 'none' : 'translateX(105%)' } : undefined}
            >
              <TablePanel
                key={panelPlaced.persona.id}
                placed={panelPlaced}
                table={panelTable}
                onPick={setFocus}
                onClose={() => setFocus(null)}
                onGroup={(ids) => {
                  setGroup(ids);
                  setFocus(null);
                }}
              />
            </div>
          ) : null}
        </div>
      </div>
      {group ? (
        <GroupConversation
          personas={seated.map((s) => s.persona)}
          initial={group}
          onClose={() => setGroup(null)}
        />
      ) : null}
      <p className="text-[11px] text-smoke">
        Objects drawn with icons by{' '}
        <a href="https://game-icons.net" target="_blank" rel="noreferrer" className="underline hover:text-ink-black">
          game-icons.net
        </a>{' '}
        contributors,{' '}
        <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noreferrer" className="underline hover:text-ink-black">
          CC BY 3.0
        </a>
        .
      </p>
    </section>
    </ItemsContext.Provider>
  );
}
