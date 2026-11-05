// The agents as people: the head and shoulders of each agent's toy figure,
// with a prop that says what they do (Juno's headset, Athena's book, Nora's
// notebook and pen, Vera's chart, Cleo's laptop), plus a small navy chip with
// the room's icon. The Agora is a place, not an agent, so its mark is a small
// crowd of three.

import { useId, type ReactNode } from 'react';
import { cn } from '../lib/cn';
import type { Room, SceneKind } from './rooms';
import { shade, ToyBust, type ToyLook } from './toyFigure';

const NAVY = '#1b2f4b';
const DARK_BLUE = '#24466b';
const BEIGE = '#e8dcc6';
const WHITE = '#fbfaf7';

// Props sit in the portrait's own 100x100 space, held at chest height.
const PROPS: Record<string, () => ReactNode> = {
  headset: () => (
    <g>
      <path d="M28 44 Q28 10 50 10 Q72 10 72 44" fill="none" stroke={NAVY} strokeWidth="3.2" strokeLinecap="round" />
      <rect x="24" y="38" width="8" height="13" rx="4" fill={NAVY} />
      <rect x="68" y="38" width="8" height="13" rx="4" fill={NAVY} />
      <path d="M28 49 Q31 62 42 63" fill="none" stroke={NAVY} strokeWidth="2" strokeLinecap="round" />
      <circle cx="43" cy="63" r="2.6" fill={NAVY} />
    </g>
  ),
  book: () => (
    <g>
      <path d="M24 84 Q37 80 50 86 Q63 80 76 84 L76 104 L24 104 Z" fill={WHITE} />
      <path d="M50 86 L50 104" stroke="#d9cdb4" strokeWidth="2" />
      <path d="M28 89 Q38 86 46 90 M28 94 Q38 91 46 95 M54 90 Q62 86 72 89 M54 95 Q62 91 72 94" fill="none" stroke="#c9ced6" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M22 86 L24 84 L24 104 L22 104 Z M76 84 L78 86 L78 104 L76 104 Z" fill={DARK_BLUE} />
    </g>
  ),
  notebook: () => (
    <g>
      <rect x="28" y="80" width="32" height="26" rx="4" fill={BEIGE} transform="rotate(-8 44 93)" />
      <rect x="28" y="80" width="5" height="26" rx="2" fill="#c98b3c" transform="rotate(-8 44 93)" />
      <path d="M38 87 L55 84.6 M38.5 92 L55.5 89.6 M39 97 L50 95.4" stroke="#b9ab90" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M60 99 L75 75" stroke={DARK_BLUE} strokeWidth="5" strokeLinecap="round" />
      <path d="M74.5 76 L77 72" stroke={WHITE} strokeWidth="5" strokeLinecap="round" />
    </g>
  ),
  chart: () => (
    <g>
      <rect x="30" y="77" width="40" height="28" rx="5" fill={WHITE} />
      <rect x="36" y="92" width="7" height="9" rx="1.5" fill={BEIGE} />
      <rect x="46.5" y="86" width="7" height="15" rx="1.5" fill="#3f6ea5" />
      <rect x="57" y="81" width="7" height="20" rx="1.5" fill={NAVY} />
    </g>
  ),
  laptop: () => (
    <g>
      <path d="M27 81 L73 81 Q75 81 74.7 83 L72 100 L28 100 L25.3 83 Q25 81 27 81 Z" fill="#c9ced6" />
      <rect x="31" y="84.5" width="38" height="12.5" rx="2" fill={NAVY} />
      <path d="M37 89 L52 89 M37 93 L60 93" stroke={WHITE} strokeWidth="1.6" strokeLinecap="round" opacity="0.8" />
      <rect x="20" y="99" width="60" height="6" rx="3" fill="#aeb4be" />
    </g>
  ),
};

interface Agent {
  look: ToyLook;
  backdrop: string;
  prop: keyof typeof PROPS;
}

const AGENTS: Partial<Record<SceneKind, Agent>> = {
  atrium: {
    look: { skin: '#c98e64', hair: '#1d1d24', style: 'bun', clothes: NAVY, jacket: true, shirt: WHITE },
    backdrop: '#dfe6ef',
    prop: 'headset',
  },
  library: {
    look: { skin: '#f1d3b8', hair: '#6b4428', style: 'long', clothes: DARK_BLUE, glasses: true },
    backdrop: '#ece5d8',
    prop: 'book',
  },
  scriptorium: {
    look: { skin: '#8a5636', hair: '#2a211c', style: 'curly', clothes: '#c98b3c' },
    backdrop: '#e3e9f0',
    prop: 'notebook',
  },
  observatory: {
    look: { skin: '#e3b48f', hair: '#b88a52', style: 'long', clothes: '#7d9bb8' },
    backdrop: '#e9e3d6',
    prop: 'chart',
  },
  archive: {
    look: { skin: '#6b3f26', hair: '#1d1d24', style: 'short', clothes: DARK_BLUE, jacket: true, glasses: true, shirt: BEIGE },
    backdrop: '#e6ebf1',
    prop: 'laptop',
  },
};

// The Agora's mark: three small people, the middle one in front.
const CROWD: { x: number; y: number; look: ToyLook }[] = [
  { x: 26, y: 50, look: { skin: '#e3b48f', hair: '#6b4428', style: 'long', clothes: '#6f8f72' } },
  { x: 74, y: 50, look: { skin: '#8a5636', hair: '#2a211c', style: 'curly', clothes: '#b5634b' } },
  { x: 50, y: 58, look: { skin: '#f1d3b8', hair: '#3b2a1f', style: 'short', clothes: DARK_BLUE } },
];

interface AgentSealProps {
  room: Room;
  size?: number;
  className?: string;
  /** Light ring for dark backgrounds (banners, the atrium hero). */
  inverse?: boolean;
}

/** The agent in person: a toy-figure portrait with a chip naming their work. */
export function AgentSeal({ room, size = 56, className, inverse = false }: AgentSealProps) {
  const uid = useId().replace(/:/g, '');
  const agent = AGENTS[room.id];
  const Emblem = room.emblem;
  const chip = Math.max(14, Math.round(size * 0.34));
  return (
    <span
      className={cn('relative inline-flex shrink-0', !room.awake && 'opacity-60', className)}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 100 100"
        width={size}
        height={size}
        className={cn(
          'rounded-full',
          inverse
            ? 'shadow-[0_0_0_1.5px_rgba(255,255,255,0.85)]'
            : 'shadow-[0_0_0_1px_rgba(27,47,75,0.22),0_1px_3px_rgba(27,47,75,0.12)]',
        )}
      >
        <defs>
          <clipPath id={`agent-${uid}`}>
            <circle cx="50" cy="50" r="50" />
          </clipPath>
        </defs>
        <g clipPath={`url(#agent-${uid})`}>
          <rect width="100" height="100" fill={agent?.backdrop ?? '#e3e9f0'} />
          <circle cx="50" cy="112" r="46" fill="#ffffff" opacity="0.35" />
          {agent ? (
            <>
              <g transform="translate(50 42) scale(1.32) translate(0 66)">
                <ToyBust look={{ ...agent.look, clothes: agent.look.clothes }} />
              </g>
              {PROPS[agent.prop]()}
            </>
          ) : (
            CROWD.map((p) => (
              <g key={p.x} transform={`translate(${p.x} ${p.y}) scale(0.74) translate(0 66)`}>
                <ToyBust look={{ ...p.look, clothes: p.look.clothes }} />
              </g>
            ))
          )}
        </g>
        <circle cx="50" cy="50" r="49.5" fill="none" stroke={shade('#1b2f4b', -0.2)} strokeOpacity="0.12" />
      </svg>
      {size >= 32 ? (
        <span
          className="absolute -right-0.5 -bottom-0.5 flex items-center justify-center rounded-[50%] text-white shadow-[0_0_0_2px_white]"
          style={{ width: chip, height: chip, background: NAVY }}
        >
          <Emblem size={Math.round(chip * 0.58)} strokeWidth={2} />
        </span>
      ) : null}
    </span>
  );
}
