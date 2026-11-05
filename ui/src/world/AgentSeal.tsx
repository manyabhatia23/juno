// The agents in person: each a goddess or muse from a public-domain painting
// (credits in ui/public/agents/CREDITS.md).
// The Agora is a place, not an agent, so its mark is a quiet group of three
// figures in silhouette on the same navy disc.

import { useId } from 'react';
import { cn } from '../lib/cn';
import type { Room } from './rooms';

// Portrait crops served from ui/public/agents.
export const PORTRAITS: Readonly<Record<string, string>> = {
  atrium: '/agents/juno.jpg',
  library: '/agents/athena.jpg',
  scriptorium: '/agents/nora.jpg',
  observatory: '/agents/vera.jpg',
  archive: '/agents/cleo.jpg',
  // The Agora is your customers: a gathering, after Raphael.
  agora: '/agents/agora.jpg',
};

/** Three figures, head and shoulders, the middle one in front. */
function Gathering({ size }: { size: number }) {
  const uid = useId().replace(/:/g, '');
  const figure = (x: number, y: number, s: number, fill: string) => (
    <g transform={`translate(${x} ${y}) scale(${s})`} fill={fill}>
      <circle cx="0" cy="-18" r="11" />
      <path d="M-24 22 C-22 2 -12 -4 0 -4 C12 -4 22 2 24 22 Z" />
    </g>
  );
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} aria-hidden="true" focusable="false">
      <defs>
        <radialGradient id={`ag-${uid}`} cx="0.5" cy="0.35" r="0.75">
          <stop offset="0" stopColor="#1f3d6a" />
          <stop offset="0.6" stopColor="#13284a" />
          <stop offset="1" stopColor="#0d1d36" />
        </radialGradient>
        <clipPath id={`agc-${uid}`}>
          <circle cx="50" cy="50" r="49.5" />
        </clipPath>
      </defs>
      <g clipPath={`url(#agc-${uid})`}>
        <rect width="100" height="100" fill={`url(#ag-${uid})`} />
        {figure(28, 66, 0.82, '#9fb0c7')}
        {figure(72, 66, 0.82, '#9fb0c7')}
        {figure(50, 74, 1, '#efe9de')}
      </g>
      <circle cx="50" cy="50" r="49" fill="none" stroke="#e6d9bf" strokeWidth={size >= 48 ? 1.25 : 2.5} />
    </svg>
  );
}

interface AgentSealProps {
  room: Room;
  size?: number;
  className?: string;
  /** Light ring for dark backgrounds (banners, the home hero). */
  inverse?: boolean;
}

/** The agent's portrait (or, for the Agora, a gathering of figures). */
export function AgentSeal({ room, size = 56, className, inverse = false }: AgentSealProps) {
  return (
    <span
      className={cn(
        'relative inline-flex shrink-0 rounded-full',
        inverse
          ? 'shadow-[0_0_0_1.5px_rgba(255,255,255,0.55)]'
          : 'shadow-[0_1px_3px_rgba(13,29,54,0.25)]',
        !room.awake && 'opacity-60',
        className,
      )}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      {PORTRAITS[room.id] ? (
        <img
          src={PORTRAITS[room.id]}
          alt=""
          width={size}
          height={size}
          loading="lazy"
          className="h-full w-full rounded-full object-cover ring-1 ring-[#e6d9bf]/70"
        />
      ) : (
        <Gathering size={size} />
      )}
    </span>
  );
}
