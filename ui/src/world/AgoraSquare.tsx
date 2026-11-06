// The Agora as a place: a warm, sunlit public square where the personas spend
// time like real people do, in small groups: two chatting on the steps, two
// on a bench, one on the fountain's edge, one leaning by the tree. Each is an
// illustrated person whose look, props and habits come from their profile
// (a dispatcher with his diet cola, a student with her textbook). Hover to
// hear a thought; click to open their card and talk to them or call them.
// Active personas take the front groups; drafts sit further back, faded;
// rejected personas are not in the square.

import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { MessageCircle, Phone, Users, X } from 'lucide-react';
import { CalibrationBadges } from '../components/ui';
import { cn } from '../lib/cn';
import type { Persona, PersonaSummary } from '../lib/api';
import { usePersona } from '../lib/queries';
import { HumanSeated, HumanStanding, humanLookFor, type SeatPose } from './humanFigure';
import { hash } from './personaLook';
import { GroupConversation } from './GroupConversation';
import { PersonaPortrait } from './PersonaPortrait';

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

function Backdrop() {
  const columns = Array.from({ length: 17 }, (_, i) => 92 + i * 64);
  return (
    <g>
      <defs>
        <linearGradient id="ag-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f9f1e3" />
          <stop offset="1" stopColor="#f2e5cf" />
        </linearGradient>
        <radialGradient id="ag-sun" cx="0.82" cy="0.05" r="0.55">
          <stop offset="0" stopColor="#fff7e3" stopOpacity="0.95" />
          <stop offset="1" stopColor="#fff7e3" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="ag-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ebe0cc" />
          <stop offset="1" stopColor="#e4d6bf" />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill="url(#ag-sky)" />
      <rect width={W} height={H} fill="url(#ag-sun)" />
      {/* Distant cypresses and hills behind the colonnade. */}
      <path d="M0 230 Q160 200 330 222 T700 214 T1200 220 V260 H0 Z" fill="#dfe2cf" />
      {[60, 1150, 1010].map((x, i) => (
        <path key={x} d={`M${x} ${236 - i * 4} Q${x - 9} 190 ${x} ${150 + i * 10} Q${x + 9} 190 ${x} ${236 - i * 4} Z`} fill="#b8c2a2" />
      ))}
      {/* Colonnade: pale stone, light from the left. */}
      <rect x="64" y="70" width="1072" height="14" rx="2" fill="#efe5d4" />
      <rect x="56" y="84" width="1088" height="12" fill="#e7dbc6" />
      {columns.map((x) => (
        <g key={x}>
          <rect x={x} y="96" width="20" height="150" fill="#f4ece0" />
          <rect x={x + 13} y="96" width="7" height="150" fill="#e3d6c1" />
          <rect x={x - 4} y="96" width="28" height="5" rx="1.5" fill="#ece2d0" />
          <rect x={x - 4} y="242" width="28" height="7" rx="1.5" fill="#e7dbc6" />
        </g>
      ))}
      <rect x="40" y="248" width="1120" height="8" fill="#ddcfb7" />
      {/* The paved square. */}
      <rect x="0" y="256" width={W} height={H - 256} fill="url(#ag-floor)" />
      {Array.from({ length: 13 }, (_, i) => (
        <line key={i} x1={600 + (i - 6) * 40} y1="256" x2={600 + (i - 6) * 150} y2={H} stroke="#d8c9b0" strokeWidth="0.8" />
      ))}
      {[300, 352, 410, 470].map((y) => (
        <line key={y} x1="0" y1={y} x2={W} y2={y} stroke="#d8c9b0" strokeWidth="0.7" />
      ))}
      {/* A plane tree on the left, its shade on the paving. */}
      <ellipse cx="200" cy="452" rx="150" ry="16" fill="#cbbb9c" opacity="0.35" />
      <path d="M186 452 L192 250 L208 250 L216 452 Z" fill="#a08566" />
      <path d="M200 452 L208 250 L216 452 Z" fill="#8b7155" />
      <g>
        <ellipse cx="200" cy="200" rx="120" ry="78" fill="#a9b48f" />
        <ellipse cx="140" cy="226" rx="70" ry="48" fill="#9aa680" />
        <ellipse cx="262" cy="222" rx="74" ry="50" fill="#b3bd99" />
        <ellipse cx="206" cy="160" rx="80" ry="50" fill="#bac39f" />
        <ellipse cx="236" cy="236" rx="60" ry="30" fill="#8f9b76" opacity="0.6" />
      </g>
      {/* A fountain on the right. */}
      <ellipse cx="1080" cy="420" rx="96" ry="14" fill="#cbbb9c" opacity="0.4" />
      <path d="M984 362 L990 412 Q1080 432 1170 412 L1176 362 Z" fill="#e6dac5" />
      <path d="M1080 366 L1176 362 L1170 412 Q1130 424 1080 424 Z" fill="#d9ccb4" />
      <ellipse cx="1080" cy="362" rx="96" ry="12" fill="#efe6d6" />
      <ellipse cx="1080" cy="362" rx="84" ry="8" fill="#b9d2e1" />
      <rect x="1072" y="296" width="16" height="66" rx="3" fill="#ebe1cf" />
      <ellipse cx="1080" cy="296" rx="30" ry="6" fill="#efe6d6" />
      <path d="M1080 290 Q1066 270 1056 296 M1080 290 Q1094 270 1104 296" stroke="#b9d2e1" strokeWidth="2" fill="none" />
      {/* Steps in the middle of the square. */}
      {[
        { y: 290, h: 40, x0: 330, x1: 770, top: '#efe6d6', face: '#e2d5bf' },
        { y: 330, h: 50, x0: 300, x1: 800, top: '#f1e8d9', face: '#e4d7c1' },
        { y: 380, h: 70, x0: 270, x1: 830, top: '#f3ebdd', face: '#e6dac5' },
      ].map((step) => (
        <g key={step.y}>
          <rect x={step.x0} y={step.y} width={step.x1 - step.x0} height="12" fill={step.top} />
          <rect x={step.x0} y={step.y + 12} width={step.x1 - step.x0} height={step.h - 12} fill={step.face} />
          <rect x={step.x0} y={step.y + 12} width={step.x1 - step.x0} height="3" fill="#d6c7ad" opacity="0.6" />
        </g>
      ))}
      {/* A bench on the right of the steps, with its back. */}
      <g>
        <rect x="760" y="330" width="236" height="8" rx="2" fill="#8c6c4e" />
        <rect x="760" y="344" width="236" height="8" rx="2" fill="#9a7a5a" />
        <rect x="772" y="330" width="7" height="70" fill="#6f5640" />
        <rect x="978" y="330" width="7" height="70" fill="#6f5640" />
        <rect x="752" y="396" width="252" height="10" rx="2.5" fill="#a5835f" />
        <rect x="766" y="406" width="9" height="56" fill="#6f5640" />
        <rect x="982" y="406" width="9" height="56" fill="#6f5640" />
      </g>
      {/* Two potted bay trees framing the steps. */}
      {[296, 1014].map((x) => (
        <g key={x}>
          <path d={`M${x - 14} 330 L${x + 14} 330 L${x + 10} 356 L${x - 10} 356 Z`} fill="#c98b5d" />
          <circle cx={x} cy="316" r="16" fill="#9aa680" />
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
  if (prop === 'laptop' || prop === 'book') return 'together';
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
.ag-person { cursor: pointer; outline: none; }
.ag-lift { transition: transform 220ms ease; }
.ag-person:hover .ag-lift, .ag-person:focus-visible .ag-lift { transform: translateY(-3px); }
.ag-halo { opacity: 0; transition: opacity 200ms ease; }
.ag-person:hover .ag-halo, .ag-person:focus-visible .ag-halo, .ag-person[aria-pressed='true'] .ag-halo { opacity: 1; }
@media (prefers-reduced-motion: no-preference) {
  .ag-bubble { animation: ag-pop 260ms ease-out both; }
}
@keyframes ag-pop { from { opacity: 0; transform: translate(-50%, -94%) scale(0.96); } to { opacity: 1; transform: translate(-50%, -100%); } }
`;

function Person({
  placed,
  selected,
  motion,
  onOpen,
  onHover,
}: {
  placed: Placed;
  selected: boolean;
  motion: boolean;
  onOpen: () => void;
  onHover: (on: boolean) => void;
}) {
  const { persona, spot, index } = placed;
  const detail = usePersona(persona.id).data;
  const look = useMemo(
    () => humanLookFor({ ...persona, profile: detail?.profile as Record<string, unknown> | undefined }),
    [persona, detail],
  );
  const label = [persona.name, persona.age ? String(persona.age) : null, persona.occupation].filter(Boolean).join(', ');
  const standing = spot.kind === 'stand';
  const hipY = standing ? spot.y - 84 * spot.scale : spot.y;
  const begin = (hash(persona.id) % 70) / 10 + index * 0.9;
  function onKey(event: ReactKeyboardEvent) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onOpen();
    }
  }
  return (
    <g
      transform={`translate(${spot.x} ${hipY}) scale(${spot.scale})`}
      className="ag-person"
      role="button"
      tabIndex={0}
      aria-label={`${label}. Open to talk${persona.status === 'active' ? ' or call' : ''}.`}
      aria-pressed={selected}
      onClick={onOpen}
      onKeyDown={onKey}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onFocus={() => onHover(true)}
      onBlur={() => onHover(false)}
      opacity={persona.status === 'draft' ? 0.6 : 1}
    >
      <ellipse className="ag-halo" cx={standing ? 0 : (spot.turn < 0 ? -12 : 12)} cy={standing ? 86 : 53} rx={standing ? 26 : 38} ry="6" fill="none" stroke="var(--color-signal-blue)" strokeWidth="1.8" />
      <rect x={standing ? -26 : spot.turn < 0 ? -48 : -28} y="-104" width={standing ? 52 : 76} height={standing ? 194 : 162} fill="transparent" />
      <g className="ag-lift">
        {standing ? (
          <HumanStanding look={look} turn={spot.turn} motion={motion} begin={begin} />
        ) : (
          <HumanSeated look={look} pose={poseFor(persona.id, look.prop)} turn={spot.turn} motion={motion} begin={begin} />
        )}
      </g>
    </g>
  );
}

function headTop(spot: Spot): number {
  const hip = spot.kind === 'stand' ? spot.y - 84 * spot.scale : spot.y;
  return hip - 104 * spot.scale;
}

/** Hover: a thought in their own words, and who they are. */
function Thought({ placed }: { placed: Placed }) {
  const { persona, spot } = placed;
  const detail = usePersona(persona.id).data;
  return (
    <div
      className="ag-bubble pointer-events-none absolute z-10 w-[250px] rounded-[14px] bg-white px-3.5 py-2.5 text-left shadow-[0_8px_24px_rgba(30,30,30,0.16)] ring-1 ring-black/10"
      style={{ left: `${(spot.x / W) * 100}%`, top: `${(headTop(spot) / H) * 100}%`, transform: 'translate(-50%, -100%)' }}
    >
      <p className="text-[13px] italic leading-[1.4] text-[#1c2a3f]">“{voiceOf(detail, persona, 120)}”</p>
      <p className="mt-1.5 text-[11.5px] font-medium text-[#5e6878]">
        {[persona.name, persona.age, persona.occupation].filter(Boolean).join(' · ')}
      </p>
    </div>
  );
}

/** A short line said aloud, for the little exchanges between companions. */
function Said({ placed, text }: { placed: Placed; text: string }) {
  const { spot } = placed;
  const right = spot.turn < 0;
  return (
    <div
      className={cn(
        'ag-bubble pointer-events-none absolute z-10 max-w-[210px] rounded-[14px] bg-white px-3 py-1.5 text-[12px] leading-[1.35] text-[#1c2a3f]',
        'shadow-[0_4px_14px_rgba(0,0,0,0.12)] ring-1 ring-black/10',
        right ? 'rounded-br-[4px]' : 'rounded-bl-[4px]',
      )}
      style={{
        left: `${((spot.x + (right ? -14 : 14)) / W) * 100}%`,
        top: `${((headTop(spot) + 12) / H) * 100}%`,
        transform: `translate(${right ? '-100%' : '0'}, -100%)`,
      }}
    >
      {text}
    </div>
  );
}

function Chips({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="mt-3 flex flex-col gap-1.5">
      <span className="text-[11px] font-medium tracking-[0.04em] text-smoke uppercase">{title}</span>
      <div className="flex flex-wrap gap-1.5">
        {items.map((item) => (
          <span key={item} className="rounded-[8px] bg-black/[0.05] px-2 py-1 text-[12px] leading-[1.3] text-graphite">
            {item}
          </span>
        ))}
      </div>
    </div>
  );
}

function Card({ placed, onClose, onGroup }: { placed: Placed; onClose: () => void; onGroup: () => void }) {
  const navigate = useNavigate();
  const { persona, spot } = placed;
  const detail = usePersona(persona.id).data;
  const profile = (detail?.profile ?? {}) as Record<string, unknown>;
  const cares = list(profile.goals).slice(0, 2).map((g) => short(g, 44));
  const frustrated = list(profile.pains).slice(0, 2).map((p) => short(p, 44));
  const online = list(profile.media_diet).slice(0, 3).map((m) => short(m, 28));
  const onRight = spot.x < W * 0.55;
  const left = ((spot.x + (onRight ? 44 : -44)) / W) * 100;
  const active = persona.status === 'active';
  return (
    <div
      role="dialog"
      aria-label={persona.name}
      data-agora-card
      className={cn(
        'absolute top-1/2 z-20 max-h-[96%] w-[330px] -translate-y-1/2 overflow-y-auto rounded-[16px] bg-paper-white p-4 shadow-[0_16px_40px_rgba(0,0,0,0.2)] ring-1 ring-black/10',
        !onRight && '-translate-x-full',
      )}
      style={{ left: `${left}%` }}
    >
      <button
        type="button"
        onClick={onClose}
        aria-label="Close"
        className="absolute top-2.5 right-2.5 rounded-md p-1 text-smoke hover:bg-black/5 hover:text-ink-black"
      >
        <X size={15} />
      </button>
      <div className="flex items-center gap-3 pr-6">
        <PersonaPortrait persona={{ ...persona, profile: detail?.profile as Record<string, unknown> | undefined }} size={56} />
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="text-[17px] font-semibold text-ink-black">{persona.name}</span>
          <span className="text-[13px] text-smoke">{[persona.age, persona.occupation].filter(Boolean).join(' · ')}</span>
        </div>
      </div>
      {persona.segment_name ? (
        <span className="mt-2 inline-block rounded-md bg-signal-blue/10 px-2 py-0.5 text-[12px] text-signal-blue">{persona.segment_name}</span>
      ) : null}
      <p className="mt-3 text-[14.5px] italic leading-[1.45] text-graphite">“{voiceOf(detail, persona, 200)}”</p>
      <div className="mt-3 flex flex-col gap-2">
        <span className="text-[12px] font-medium tracking-[0.03em] text-smoke uppercase">Talk one-to-one</span>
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
          <>
            <span className="mt-1 text-[12px] font-medium tracking-[0.03em] text-smoke uppercase">Or with others</span>
            <button
              type="button"
              onClick={onGroup}
              className="inline-flex items-center justify-center gap-1.5 rounded-[9px] bg-signal-blue/10 px-3 py-2 text-[14px] font-medium text-signal-blue hover:bg-signal-blue/15"
            >
              <Users size={15} aria-hidden="true" /> Start a group conversation
            </button>
          </>
        ) : null}
      </div>
      <Chips title="Cares about" items={cares} />
      <Chips title="Frustrated by" items={frustrated} />
      <Chips title="Spends time on" items={online} />
      {persona.calibration ? (
        <div className="mt-3">
          <CalibrationBadges calibration={persona.calibration} />
        </div>
      ) : null}
      {!active ? <p className="mt-2 text-[12px] text-smoke">Still a draft: not yet calibrated.</p> : null}
    </div>
  );
}

// Now and then two companions trade a line or two, in their own words.
function useExchange(seated: Placed[], paused: boolean): { by: string; text: string } | null {
  const [said, setSaid] = useState<{ by: string; text: string } | null>(null);
  const pairs = useMemo(() => {
    const byIndex = new Map(seated.map((p) => [SPOTS.indexOf(p.spot), p]));
    const out: Array<[Placed, Placed]> = [];
    seated.forEach((p) => {
      const partner = p.spot.partner !== undefined ? byIndex.get(p.spot.partner) : undefined;
      if (partner && SPOTS.indexOf(p.spot) < p.spot.partner! && p.persona.status === 'active') out.push([p, partner]);
    });
    return out;
  }, [seated]);
  const singles = useMemo(() => seated.filter((p) => p.persona.status === 'active'), [seated]);
  const lines = useRef(new Map<string, string>());
  const key = seated.map((p) => p.persona.id).join(',');

  useEffect(() => {
    if (paused || !singles.length) {
      setSaid(null);
      return undefined;
    }
    let round = 0;
    const timers: number[] = [];
    const speak = (who: Placed) => setSaid({ by: who.persona.id, text: lines.current.get(who.persona.id) ?? '…' });
    const run = () => {
      if (pairs.length) {
        const [a, b] = pairs[round % pairs.length];
        speak(a);
        timers.push(window.setTimeout(() => speak(b), 3200));
        timers.push(window.setTimeout(() => setSaid(null), 6400));
      } else {
        speak(singles[round % singles.length]);
        timers.push(window.setTimeout(() => setSaid(null), 3600));
      }
      round += 1;
    };
    timers.push(window.setTimeout(run, 1400));
    const every = window.setInterval(run, 9000);
    return () => {
      timers.forEach((t) => window.clearTimeout(t));
      window.clearInterval(every);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, paused, pairs.length]);

  return said ? { ...said, text: said.text } : null;
}

/** Registers what each person would say, once their profile has loaded. */
function LineSource({ placed, onLine }: { placed: Placed; onLine: (id: string, text: string) => void }) {
  const detail = usePersona(placed.persona.id).data;
  const text = voiceOf(detail, placed.persona, 78);
  useEffect(() => onLine(placed.persona.id, text), [placed.persona.id, text, onLine]);
  return null;
}

/** The illustrated square of personas, above the full list. */
export function AgoraSquare({ personas }: { personas: PersonaSummary[] }) {
  const seated = useMemo(() => placeAll(personas.filter((p) => p.status === 'active' || p.status === 'draft')), [personas]);
  const [open, setOpen] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const reduced = useReducedMotion();
  const [lines, setLines] = useState<Record<string, string>>({});
  const onLine = useMemo(
    () => (id: string, text: string) => setLines((prev) => (prev[id] === text ? prev : { ...prev, [id]: text })),
    [],
  );
  const [group, setGroup] = useState<string[] | null>(null);
  const exchange = useExchange(seated, Boolean(open || hover || group));

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(null);
    };
    const onDown = (event: MouseEvent) => {
      const target = event.target as Element | null;
      if (target?.closest('[data-agora-card]') || target?.closest('.ag-person')) return;
      setOpen(null);
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('mousedown', onDown);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('mousedown', onDown);
    };
  }, [open]);

  if (!seated.length) return null;
  const active = seated.filter((s) => s.persona.status === 'active').length;
  const openPlaced = seated.find((s) => s.persona.id === open);
  const hoverPlaced = seated.find((s) => s.persona.id === hover && s.persona.id !== open);
  const speaking = exchange ? seated.find((s) => s.persona.id === exchange.by) : undefined;

  return (
    <section className="flex flex-col gap-3" aria-label="The square: personas you can talk to">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[15px] text-graphite">
          <span className="font-semibold text-ink-black">Hover to hear what someone is thinking; click to talk to them.</span>{' '}
          {active} {active === 1 ? 'person is' : 'people are'} in the square
          {seated.length > active ? `, plus ${seated.length - active} still being calibrated` : ''}.
        </p>
        {active > 1 ? (
          <button
            type="button"
            onClick={() => setGroup([])}
            className="inline-flex items-center gap-2 rounded-[10px] bg-ink-black px-4 py-2 text-[14px] font-medium text-paper-white hover:opacity-90"
          >
            <Users size={15} aria-hidden="true" /> Join the conversation
          </button>
        ) : null}
      </div>
      {seated.map((placed) => (
        <LineSource key={placed.persona.id} placed={placed} onLine={onLine} />
      ))}
      <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
        <div
          className="force-light relative min-w-[760px] overflow-hidden rounded-[16px] ring-1 ring-black/10"
          style={{ aspectRatio: `${W} / ${H}` }}
        >
          <style>{STYLE}</style>
          <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full" role="group" aria-label="People in the square">
            <Backdrop />
            {/* Further back first, so nearer people overlap them. */}
            {[...seated]
              .sort((a, b) => a.spot.y * a.spot.scale - b.spot.y * b.spot.scale)
              .map((placed) => (
                <Person
                  key={placed.persona.id}
                  placed={placed}
                  selected={open === placed.persona.id}
                  motion={!reduced}
                  onOpen={() => setOpen(open === placed.persona.id ? null : placed.persona.id)}
                  onHover={(on) => setHover(on ? placed.persona.id : null)}
                />
              ))}
          </svg>
          {hoverPlaced ? <Thought placed={hoverPlaced} /> : null}
          {openPlaced ? (
            <Card
              placed={openPlaced}
              onClose={() => setOpen(null)}
              onGroup={() => {
                setGroup([openPlaced.persona.id]);
                setOpen(null);
              }}
            />
          ) : null}
          {active > 1 && !open ? (
            <button
              type="button"
              onClick={() => setGroup([])}
              className="absolute right-4 bottom-4 z-10 inline-flex items-center gap-2 rounded-full bg-paper-white/95 px-4 py-2 text-[13px] font-medium text-ink-black shadow-[0_6px_18px_rgba(0,0,0,0.15)] ring-1 ring-black/10 hover:bg-paper-white"
            >
              <Users size={14} aria-hidden="true" /> Gather a group and talk with them
            </button>
          ) : null}
          {speaking && exchange && !open && !hover ? <Said placed={speaking} text={lines[speaking.persona.id] ?? exchange.text} /> : null}
        </div>
      </div>
      {group ? (
        <GroupConversation
          personas={seated.map((s) => s.persona)}
          initial={group}
          onClose={() => setGroup(null)}
        />
      ) : null}
    </section>
  );
}
