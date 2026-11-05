// The Agora as a place: an engraved public square where each persona sits on
// the steps as a small illustrated figure. Hover to see who they are, click to
// open their card and talk to them or call them. Active personas sit up front;
// drafts sit a little faded; rejected personas are not in the square.

import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { MessageCircle, Phone, X } from 'lucide-react';
import { CalibrationBadges } from '../components/ui';
import { cn } from '../lib/cn';
import type { Persona, PersonaSummary } from '../lib/api';
import { usePersona } from '../lib/queries';
import { genderOf, Hair, hash, INK, lookFor, type Look, type Prop } from './personaLook';

const W = 1200;
const H = 480;
const PAPER = '#efebe3';

// Where people can sit: three tiers of steps and two benches, front to back.
// Where people can sit: on the step edges (legs over the riser below) and on
// two benches, front rows first. y is the seat (hip) height.
const SEATS: Array<{ x: number; y: number }> = [
  { x: 330, y: 404 },
  { x: 560, y: 404 },
  { x: 790, y: 404 },
  { x: 1000, y: 404 },
  { x: 440, y: 352 },
  { x: 680, y: 352 },
  { x: 900, y: 352 },
  { x: 150, y: 390 },
  { x: 1070, y: 390 },
  { x: 560, y: 302 },
  { x: 780, y: 302 },
  { x: 330, y: 302 },
];
const SCALE = 1.3;

function PropShape({ prop }: { prop: Prop }) {
  switch (prop) {
    case 'laptop':
      return (
        <g>
          <rect x="-16" y="-14" width="32" height="20" rx="2" fill="#d9d5cc" stroke={INK} strokeWidth="1" transform="skewX(-8)" />
          <rect x="-19" y="5" width="38" height="4" rx="1.5" fill="#c4bfb4" stroke={INK} strokeWidth="1" />
          <circle cx="0" cy="-4" r="2" fill="#fff" opacity="0.7" />
        </g>
      );
    case 'cup':
      return (
        <g transform="translate(13 -4)">
          <path d="M-5 -8 L5 -8 L4 4 L-4 4 Z" fill="#f4f1ea" stroke={INK} strokeWidth="1" />
          <rect x="-5.5" y="-9.5" width="11" height="3" rx="1" fill="#7a5a44" stroke={INK} strokeWidth="0.8" />
        </g>
      );
    case 'phone':
      return <rect x="6" y="-14" width="8" height="13" rx="1.6" fill="#33363d" stroke={INK} strokeWidth="1" />;
    case 'book':
      return (
        <g>
          <path d="M-14 -6 L0 -2 L14 -6 L14 4 L0 8 L-14 4 Z" fill="#f4efe4" stroke={INK} strokeWidth="1" />
          <line x1="0" y1="-2" x2="0" y2="8" stroke={INK} strokeWidth="0.8" />
        </g>
      );
    case 'tools':
      return (
        <g transform="translate(34 30)">
          <rect x="-12" y="-10" width="24" height="14" rx="2" fill="#a0583a" stroke={INK} strokeWidth="1" />
          <path d="M-6 -10 Q0 -17 6 -10" fill="none" stroke={INK} strokeWidth="1.4" />
        </g>
      );
    default:
      return (
        <g transform="translate(-34 30)">
          <path d="M-11 -8 L11 -8 L13 6 L-13 6 Z" fill="#c9b48a" stroke={INK} strokeWidth="1" />
          <path d="M-5 -8 Q0 -16 5 -8" fill="none" stroke={INK} strokeWidth="1.2" />
        </g>
      );
  }
}

/** One seated figure, drawn around its seat point (0,0 = where they sit). */
function Figure({ look, index, ledge }: { look: Look; index: number; ledge: boolean }) {
  const handsOnLap = look.prop === 'laptop' || look.prop === 'book';
  return (
    <g className="agora-figure" style={{ animationDelay: `${(index * 0.7) % 4}s` }}>
      <ellipse cx="0" cy="44" rx="30" ry="5" fill={INK} opacity="0.12" />
      {/* The ledge they sit on: its top edge at hip height, its face behind the shins. */}
      {ledge ? (
        <>
          <rect x="-34" y="-2" width="68" height="44" fill="#e6e0d4" stroke={INK} strokeWidth="0.9" />
          <rect x="-34" y="4" width="68" height="38" fill="url(#ag-hl)" opacity="0.55" />
          <line x1="-34" y1="4" x2="34" y2="4" stroke={INK} strokeWidth="0.6" opacity="0.5" />
        </>
      ) : null}
      {/* Lower legs and shoes hang from the step edge. */}
      <g stroke={INK} strokeWidth="1">
        <rect x="-15" y="4" width="12" height="36" rx="5" fill={look.trousers} />
        <rect x="3" y="4" width="12" height="36" rx="5" fill={look.trousers} />
        <path d="M-17 40 Q-9 34 -2 40 L-2 44 L-17 44 Z" fill="#2b2a2a" />
        <path d="M2 40 Q9 34 17 40 L17 44 L2 44 Z" fill="#2b2a2a" />
        {/* Thighs, seen from the front. */}
        <rect x="-18" y="-8" width="36" height="14" rx="6" fill={look.trousers} />
        <path d="M-16 5 Q-9 10 -2 5 M2 5 Q9 10 16 5" fill="none" opacity="0.5" />
      </g>
      <g className="agora-breathe" style={{ animationDelay: `${(index * 0.9) % 4}s` }}>
        {/* Torso and arms. */}
        <path
          d="M-17 -6 Q-19 -40 -9 -48 L9 -48 Q19 -40 17 -6 Z"
          fill={look.clothes}
          stroke={INK}
          strokeWidth="1.1"
        />
        <path d="M-6 -48 L0 -40 L6 -48" fill="none" stroke={INK} strokeWidth="0.9" opacity="0.6" />
        <path
          d={handsOnLap ? 'M-16 -40 Q-24 -18 -8 -6' : 'M-16 -40 Q-24 -16 -14 -4'}
          fill="none"
          stroke={look.clothes}
          strokeWidth="9"
          strokeLinecap="round"
        />
        <path
          d={handsOnLap ? 'M16 -40 Q24 -18 8 -6' : 'M16 -40 Q24 -18 12 -8'}
          fill="none"
          stroke={look.clothes}
          strokeWidth="9"
          strokeLinecap="round"
        />
        <path
          d={handsOnLap ? 'M-16 -40 Q-24 -18 -8 -6' : 'M-16 -40 Q-24 -16 -14 -4'}
          fill="none"
          stroke={INK}
          strokeWidth="0.8"
          opacity="0.35"
        />
        <circle cx={handsOnLap ? -8 : -14} cy={handsOnLap ? -6 : -4} r="4" fill={look.skin} stroke={INK} strokeWidth="0.9" />
        <circle cx={handsOnLap ? 8 : 12} cy={handsOnLap ? -6 : -8} r="4" fill={look.skin} stroke={INK} strokeWidth="0.9" />
        <PropShape prop={look.prop} />
        {/* Neck and head. */}
        <rect x="-4" y="-55" width="8" height="9" fill={look.skin} stroke={INK} strokeWidth="0.9" />
        <g className="agora-head" style={{ animationDelay: `${(index * 2.3) % 9}s` }}>
          {look.style === 'long' ? <Hair style="long" colour={look.hair} /> : null}
          <ellipse cx="0" cy="-66" rx="13" ry="14" fill={look.skin} stroke={INK} strokeWidth="1.1" />
          {look.style !== 'long' ? <Hair style={look.style} colour={look.hair} /> : (
            <path d="M-14 -68 Q0 -86 14 -68 Q8 -76 0 -75 Q-8 -76 -14 -68 Z" fill={look.hair} stroke={INK} strokeWidth="1" />
          )}
          <circle cx="-4.5" cy="-65" r="1.3" fill={INK} />
          <circle cx="4.5" cy="-65" r="1.3" fill={INK} />
          <path d="M-3.5 -58.5 Q0 -56 3.5 -58.5" fill="none" stroke={INK} strokeWidth="1" strokeLinecap="round" />
          <circle cx="-8" cy="-60" r="2.4" fill="#d9846b" opacity="0.18" />
          <circle cx="8" cy="-60" r="2.4" fill="#d9846b" opacity="0.18" />
        </g>
      </g>
    </g>
  );
}

// ------------------------------------------------------------------ the square

function Backdrop() {
  return (
    <g>
      <defs>
        <pattern id="ag-hl" width="6" height="6" patternUnits="userSpaceOnUse">
          <line x1="0" y1="3" x2="6" y2="3" stroke={INK} strokeWidth="0.5" />
        </pattern>
        <pattern id="ag-dm" width="3.4" height="3.4" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
          <line x1="0" y1="1.7" x2="3.4" y2="1.7" stroke={INK} strokeWidth="0.6" />
        </pattern>
        <pattern id="ag-vm" width="3.6" height="3.6" patternUnits="userSpaceOnUse" patternTransform="rotate(90)">
          <line x1="0" y1="1.8" x2="3.6" y2="1.8" stroke={INK} strokeWidth="0.6" />
        </pattern>
        <pattern id="ag-sl" width="7" height="7" patternUnits="userSpaceOnUse">
          <circle cx="1.5" cy="1.5" r="0.6" fill={INK} />
          <circle cx="5" cy="4.8" r="0.5" fill={INK} />
        </pattern>
      </defs>
      <rect width={W} height={H} fill={PAPER} />
      <rect width={W} height="220" fill="url(#ag-hl)" opacity="0.18" />
      {/* Colonnade across the back of the square. */}
      <g stroke={INK} strokeWidth="1" opacity="0.55">
        <rect x="60" y="96" width="1080" height="16" fill={PAPER} />
        <rect x="60" y="86" width="1080" height="10" fill="url(#ag-hl)" />
        {Array.from({ length: 19 }, (_, i) => {
          const x = 78 + i * 58;
          return (
            <g key={i}>
              <rect x={x} y="112" width="18" height="128" fill={PAPER} />
              <rect x={x + 11} y="112" width="7" height="128" fill="url(#ag-vm)" stroke="none" />
              <rect x={x - 3} y="236" width="24" height="6" fill={PAPER} />
            </g>
          );
        })}
        <rect x="60" y="112" width="1080" height="128" fill="url(#ag-dm)" stroke="none" opacity="0.35" />
        <rect x="40" y="242" width="1120" height="10" fill={PAPER} />
      </g>
      {/* A plane tree on the left. */}
      <g stroke={INK} strokeWidth="1">
        <path d="M118 330 L124 222 L134 222 L140 330 Z" fill="url(#ag-vm)" />
        <path
          d="M60 210 Q50 160 92 150 Q100 110 146 120 Q190 104 206 148 Q240 158 226 200 Q236 236 192 238 Q160 256 128 240 Q84 250 70 230 Q48 228 60 210 Z"
          fill={PAPER}
        />
        <path
          d="M60 210 Q50 160 92 150 Q100 110 146 120 Q190 104 206 148 Q240 158 226 200 Q236 236 192 238 Q160 256 128 240 Q84 250 70 230 Q48 228 60 210 Z"
          fill="url(#ag-dm)"
          stroke="none"
          opacity="0.55"
        />
      </g>
      {/* A fountain behind the steps. */}
      <g stroke={INK} strokeWidth="1">
        <ellipse cx="1040" cy="282" rx="70" ry="14" fill={PAPER} />
        <path d="M970 282 L974 300 Q1040 316 1106 300 L1110 282" fill="url(#ag-hl)" />
        <rect x="1034" y="236" width="12" height="46" fill={PAPER} />
        <ellipse cx="1040" cy="236" rx="24" ry="6" fill={PAPER} />
        <path d="M1040 230 Q1030 214 1022 232 M1040 230 Q1050 214 1058 232" fill="none" opacity="0.6" />
      </g>
      {/* The paved square and three long steps. */}
      <rect x="0" y="252" width={W} height="58" fill="url(#ag-sl)" opacity="0.5" />
      {[
        { y: 310, h: 26 },
        { y: 360, h: 26 },
        { y: 412, h: 30 },
      ].map((step) => (
        <g key={step.y} stroke={INK} strokeWidth="1">
          <rect x="0" y={step.y} width={W} height={step.h} fill={PAPER} />
          <rect x="0" y={step.y + step.h} width={W} height="8" fill="url(#ag-hl)" />
          {Array.from({ length: 12 }, (_, i) => (
            <line key={i} x1={i * 104 + 30} y1={step.y} x2={i * 104 + 30} y2={step.y + step.h} opacity="0.25" />
          ))}
        </g>
      ))}
      <rect x="0" y="450" width={W} height="30" fill="url(#ag-dm)" opacity="0.3" />
      {/* Two benches at the sides. */}
      {[150, 1070].map((x) => (
        <g key={x} stroke={INK} strokeWidth="1">
          <rect x={x - 46} y="392" width="92" height="9" rx="2" fill="#d6cdbb" />
          <rect x={x - 40} y="401" width="7" height="24" fill="#bdb29c" />
          <rect x={x + 33} y="401" width="7" height="24" fill="#bdb29c" />
        </g>
      ))}
    </g>
  );
}

interface Placed {
  persona: PersonaSummary;
  seat: { x: number; y: number };
}

function placeAll(personas: PersonaSummary[]): Placed[] {
  const taken = new Set<number>();
  const ordered = [...personas].sort((a, b) => (a.status === b.status ? 0 : a.status === 'active' ? -1 : 1));
  return ordered.slice(0, SEATS.length).map((persona) => {
    // Active personas take front seats (0-6); drafts sit further back.
    const pool = persona.status === 'active' ? 7 : SEATS.length;
    let slot = hash(persona.id) % pool;
    while (taken.has(slot)) slot = (slot + 1) % SEATS.length;
    taken.add(slot);
    return { persona, seat: SEATS[slot] };
  });
}

function lineFor(persona: Persona | undefined, summary: PersonaSummary): string {
  const profile = (persona?.profile ?? {}) as Record<string, unknown>;
  const quote = typeof profile.quote === 'string' ? profile.quote : '';
  if (quote) return quote.length > 110 ? `${quote.slice(0, 107).trimEnd()}…` : quote;
  const pains = profile.pains;
  const first = Array.isArray(pains) && typeof pains[0] === 'string' ? (pains[0] as string) : '';
  if (first) return first.length > 110 ? `${first.slice(0, 107).trimEnd()}…` : first;
  return summary.occupation ? `Busy day. ${summary.occupation} life.` : 'Happy to chat.';
}

const STYLE = `
.agora-figure { transition: transform 220ms ease; transform-box: fill-box; }
.agora-person:hover .agora-figure, .agora-person:focus-visible .agora-figure { transform: translateY(-5px); }
.agora-person { cursor: pointer; outline: none; }
.agora-person:focus-visible .agora-ring { opacity: 1; }
@media (prefers-reduced-motion: no-preference) {
  .agora-breathe { animation: agora-breathe 4.2s ease-in-out infinite; transform-box: fill-box; transform-origin: center bottom; }
  .agora-head { animation: agora-look 9s ease-in-out infinite; transform-box: fill-box; transform-origin: center bottom; }
  .agora-bubble { animation: agora-pop 260ms ease-out both; }
}
@keyframes agora-breathe { 0%,100% { transform: translateY(0) scaleY(1); } 50% { transform: translateY(-0.8px) scaleY(1.012); } }
@keyframes agora-look { 0%,62%,100% { transform: rotate(0); } 68%,78% { transform: rotate(-7deg); } 84%,92% { transform: rotate(5deg); } }
@keyframes agora-pop { from { opacity: 0; transform: translateY(6px) scale(0.96); } to { opacity: 1; transform: none; } }
`;

function Person({
  placed,
  index,
  selected,
  onOpen,
  onHover,
}: {
  placed: Placed;
  index: number;
  selected: boolean;
  onOpen: () => void;
  onHover: (on: boolean) => void;
}) {
  const { persona, seat } = placed;
  const detail = usePersona(persona.id).data;
  const gender = genderOf(detail?.profile as Record<string, unknown> | undefined);
  const look = useMemo(() => lookFor(persona, gender), [persona, gender]);
  const label = [persona.name, persona.age ? String(persona.age) : null, persona.occupation]
    .filter(Boolean)
    .join(', ');
  function onKey(event: ReactKeyboardEvent) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onOpen();
    }
  }
  return (
    <g
      transform={`translate(${seat.x} ${seat.y}) scale(${SCALE})`}
      className="agora-person"
      role="button"
      tabIndex={0}
      aria-label={`${label}. Open to talk or call.`}
      aria-pressed={selected}
      onClick={onOpen}
      onKeyDown={onKey}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onFocus={() => onHover(true)}
      onBlur={() => onHover(false)}
      opacity={persona.status === 'draft' ? 0.55 : 1}
    >
      <ellipse
        className="agora-ring"
        cx="0"
        cy="44"
        rx="38"
        ry="8"
        fill="none"
        stroke="var(--color-signal-blue)"
        strokeWidth="2"
        opacity={selected ? 1 : 0}
      />
      <rect x="-34" y="-96" width="68" height="146" fill="transparent" />
      {/* Bench seats (at the sides) need no stone ledge under them. */}
      <Figure look={look} index={index} ledge={seat.x !== 150 && seat.x !== 1070} />
    </g>
  );
}

function Card({ placed, onClose }: { placed: Placed; onClose: () => void }) {
  const navigate = useNavigate();
  const { persona, seat } = placed;
  const detail = usePersona(persona.id).data;
  const quote = lineFor(detail, persona);
  // Beside the person (right of them, or left when they sit on the right),
  // vertically centred on them and kept inside the frame.
  const onRight = seat.x < W * 0.6;
  const left = ((seat.x + (onRight ? 48 : -48)) / W) * 100;
  const top = Math.min(Math.max(((seat.y - 40) / H) * 100, 40), 60);
  const active = persona.status === 'active';
  return (
    <div
      role="dialog"
      aria-label={persona.name}
      data-agora-card
      className={cn(
        'absolute z-20 w-[300px] -translate-y-1/2 rounded-[14px] bg-paper-white p-4 shadow-[0_12px_32px_rgba(0,0,0,0.18)] ring-1 ring-black/10',
        !onRight && '-translate-x-full',
      )}
      style={{ left: `${left}%`, top: `${top}%` }}
    >
      <button
        type="button"
        onClick={onClose}
        aria-label="Close"
        className="absolute top-2.5 right-2.5 rounded-md p-1 text-smoke hover:bg-black/5 hover:text-ink-black"
      >
        <X size={15} />
      </button>
      <div className="flex flex-col gap-1.5 pr-6">
        <span className="text-[17px] font-semibold text-ink-black">{persona.name}</span>
        <span className="text-[13px] text-smoke">
          {[persona.age, persona.occupation].filter(Boolean).join(' · ')}
        </span>
        {persona.segment_name ? (
          <span className="w-fit rounded-md bg-black/5 px-2 py-0.5 text-[12px] text-graphite">
            {persona.segment_name}
          </span>
        ) : null}
      </div>
      <p className="mt-3 text-[15px] italic leading-[1.4] text-graphite">“{quote}”</p>
      {persona.calibration ? (
        <div className="mt-3">
          <CalibrationBadges calibration={persona.calibration} />
        </div>
      ) : null}
      <div className="mt-4 flex gap-2">
        <button
          type="button"
          onClick={() => navigate(`/personas/${persona.id}`)}
          className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-[9px] bg-ink-black px-3 py-2 text-[14px] font-medium text-paper-white hover:bg-signal-blue"
        >
          <MessageCircle size={15} aria-hidden="true" /> Talk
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
      {!active ? (
        <p className="mt-2 text-[12px] text-smoke">Still a draft: not yet calibrated.</p>
      ) : null}
    </div>
  );
}

function NameTag({ placed }: { placed: Placed }) {
  const { persona, seat } = placed;
  return (
    <div
      className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-[10px] bg-ink-black px-3 py-1.5 text-center shadow-lg"
      style={{ left: `${(seat.x / W) * 100}%`, top: `${((seat.y - 94 * SCALE) / H) * 100}%` }}
    >
      <div className="text-[13px] font-semibold whitespace-nowrap text-paper-white">
        {persona.name}
        {persona.age ? `, ${persona.age}` : ''}
      </div>
      <div className="max-w-[240px] truncate text-[11px] text-paper-white/75">
        {[persona.occupation, persona.segment_name].filter(Boolean).join(' · ')}
      </div>
    </div>
  );
}

// Every few seconds one person in the square says something.
function useBubbles(ids: string[]): string | null {
  const [speaker, setSpeaker] = useState<string | null>(null);
  const key = ids.join(',');
  useEffect(() => {
    if (!ids.length) return undefined;
    let n = 0;
    const show = () => {
      setSpeaker(ids[(hash(key) + n) % ids.length]);
      n += 1;
    };
    const first = window.setTimeout(show, 1200);
    const every = window.setInterval(() => {
      setSpeaker(null);
      window.setTimeout(show, 900);
    }, 6000);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(every);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return speaker;
}

function Speech({ persona }: { persona: PersonaSummary }) {
  const detail = usePersona(persona.id).data;
  return <>{lineFor(detail, persona)}</>;
}

/** The illustrated square of personas, above the full list. */
export function AgoraSquare({ personas }: { personas: PersonaSummary[] }) {
  const seated = useMemo(
    () => placeAll(personas.filter((p) => p.status === 'active' || p.status === 'draft')),
    [personas],
  );
  const [open, setOpen] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const speaker = useBubbles(seated.filter((s) => s.persona.status === 'active').map((s) => s.persona.id));
  const frame = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(null);
    };
    const onDown = (event: MouseEvent) => {
      const target = event.target as Element | null;
      if (target?.closest('[data-agora-card]') || target?.closest('.agora-person')) return;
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

  return (
    <section className="flex flex-col gap-3" aria-label="The square: personas you can talk to">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-[15px] text-graphite">
          <span className="font-semibold text-ink-black">Click someone to talk to them.</span>{' '}
          {active} {active === 1 ? 'person is' : 'people are'} in the square
          {seated.length > active ? `, plus ${seated.length - active} still being calibrated` : ''}.
        </p>
      </div>
      <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
        <div
          ref={frame}
          className="relative min-w-[760px] overflow-hidden rounded-[16px] ring-1 ring-black/10"
          style={{ aspectRatio: `${W} / ${H}` }}
        >
          <style>{STYLE}</style>
          <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full" role="group">
            <Backdrop />
            {/* Back rows first so nearer people overlap them. */}
            {[...seated]
              .sort((a, b) => a.seat.y - b.seat.y)
              .map((placed, index) => (
                <Person
                  key={placed.persona.id}
                  placed={placed}
                  index={index}
                  selected={open === placed.persona.id}
                  onOpen={() => setOpen(open === placed.persona.id ? null : placed.persona.id)}
                  onHover={(on) => setHover(on ? placed.persona.id : null)}
                />
              ))}
          </svg>
          {hoverPlaced ? <NameTag placed={hoverPlaced} /> : null}
          {openPlaced ? <Card placed={openPlaced} onClose={() => setOpen(null)} /> : null}
          {speaker && !open && speaker !== hover ? (
            <SpeechBubble placed={seated.find((s) => s.persona.id === speaker)} />
          ) : null}
        </div>
      </div>
    </section>
  );
}

function SpeechBubble({ placed }: { placed?: Placed }) {
  if (!placed) return null;
  const { seat, persona } = placed;
  return (
    <div
      className={cn(
        'agora-bubble pointer-events-none absolute z-10 max-w-[240px] -translate-x-1/2 -translate-y-full rounded-[12px] bg-white px-3 py-2 text-center text-[12.5px] leading-[1.35] text-ink-black',
        'shadow-[0_4px_14px_rgba(0,0,0,0.12)] ring-1 ring-black/10',
      )}
      style={{ left: `${(seat.x / W) * 100}%`, top: `${((seat.y - 92 * SCALE) / H) * 100}%` }}
    >
      <Speech persona={persona} />
    </div>
  );
}
