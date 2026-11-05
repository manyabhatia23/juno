// The toy-figure style shared by every character: chunky, rounded little
// collectible figures with flat colour fills, one soft shadow tone and a small
// plastic highlight. No ink outlines, no noses; dot eyes and a small smile.
// Coordinates follow the figure space in personaLook (head centred near
// y = -68, shoulders at -46, hips at 0, feet at about 44), so seats and
// portrait crops line up.

import type { ReactNode } from 'react';
import type { Look } from './personaLook';

const FACE = '#2a2622';

/** Mix a #rrggbb colour toward black (amount > 0) or white (amount < 0). */
export function shade(hex: string, amount: number): string {
  const n = hex.replace('#', '');
  const full = n.length === 3 ? n.split('').map((c) => c + c).join('') : n.slice(0, 6);
  const target = amount > 0 ? 0 : 255;
  const t = Math.abs(amount);
  const mix = (i: number) => Math.round(parseInt(full.slice(i, i + 2), 16) * (1 - t) + target * t);
  return `#${[0, 2, 4].map((i) => mix(i).toString(16).padStart(2, '0')).join('')}`;
}

export interface ToyLook {
  skin: string;
  hair: string;
  style: Look['style'];
  clothes: string;
  trousers?: string;
  glasses?: boolean;
  jacket?: boolean;
  /** Inner shirt colour when wearing a jacket. */
  shirt?: string;
  /** A small age cue: a little grey moustache or laugh lines. */
  older?: boolean;
}

function HairBack({ look }: { look: ToyLook }) {
  if (look.style === 'long') {
    // Long hair falls to the jaw at the sides; the face stays clear.
    return (
      <>
        <rect x="-20" y="-86" width="12" height="36" rx="6" fill={shade(look.hair, 0.12)} />
        <rect x="8" y="-86" width="12" height="36" rx="6" fill={shade(look.hair, 0.12)} />
      </>
    );
  }
  if (look.style === 'bun') return <circle cx="0" cy="-90" r="7.5" fill={look.hair} />;
  return null;
}

function HairCap({ look }: { look: ToyLook }) {
  const hair = look.hair;
  switch (look.style) {
    case 'bald':
      return (
        <>
          <rect x="-17" y="-72" width="5" height="10" rx="2.5" fill={hair} />
          <rect x="12" y="-72" width="5" height="10" rx="2.5" fill={hair} />
        </>
      );
    case 'curly':
      return (
        <g fill={hair}>
          {[-12, -6, 0, 6, 12].map((cx) => (
            <circle key={cx} cx={cx} cy={-83 + Math.abs(cx) * 0.18} r="6.6" />
          ))}
          <circle cx="-15" cy="-74" r="5" />
          <circle cx="15" cy="-74" r="5" />
        </g>
      );
    case 'long':
    case 'bun':
      return (
        <path
          d="M-16.5 -70 Q-17 -87 0 -87 Q17 -87 16.5 -70 Q12 -78 3 -77 Q-1 -73 -8 -75 Q-13 -75 -16.5 -70 Z"
          fill={hair}
        />
      );
    default:
      return (
        <path
          d="M-16.5 -71 Q-17 -88 0 -88 Q17 -88 16.5 -71 Q15 -76 9 -78 Q2 -75 -6 -78 Q-13 -77 -16.5 -71 Z"
          fill={hair}
        />
      );
  }
}

/** The head: a soft-square toy head with hair, dot eyes and a small smile. */
export function ToyHead({ look }: { look: ToyLook }) {
  return (
    <g>
      <HairBack look={look} />
      <rect x="-16" y="-85" width="32" height="32" rx="13" fill={look.skin} />
      {/* One shadow tone on the right, and a plastic highlight top left. */}
      <path d="M8 -84.6 Q16 -82 16 -69 Q16 -55 6 -53.2 Q13 -62 8 -84.6 Z" fill={shade(look.skin, 0.14)} opacity="0.55" />
      <HairCap look={look} />
      <ellipse cx="-8" cy="-80" rx="4.5" ry="2.2" fill="#ffffff" opacity="0.35" transform="rotate(-20 -8 -80)" />
      <circle cx="-5.6" cy="-67" r="2.1" fill={FACE} />
      <circle cx="5.6" cy="-67" r="2.1" fill={FACE} />
      <circle cx="-5" cy="-67.7" r="0.6" fill="#ffffff" />
      <circle cx="6.2" cy="-67.7" r="0.6" fill="#ffffff" />
      <path d="M-3.4 -60.6 Q0 -58 3.4 -60.6" fill="none" stroke={FACE} strokeWidth="1.5" strokeLinecap="round" />
      <ellipse cx="-10" cy="-61.5" rx="2.6" ry="1.6" fill="#e58a7a" opacity="0.35" />
      <ellipse cx="10" cy="-61.5" rx="2.6" ry="1.6" fill="#e58a7a" opacity="0.35" />
      {look.older ? <path d="M-5 -63.4 Q0 -62 5 -63.4" stroke={shade(look.hair, -0.1)} strokeWidth="1.2" fill="none" strokeLinecap="round" opacity="0.8" /> : null}
      {look.glasses ? (
        <g fill="none" stroke={FACE} strokeWidth="1.3">
          <rect x="-10.4" y="-71" width="9.2" height="7.6" rx="3" />
          <rect x="1.2" y="-71" width="9.2" height="7.6" rx="3" />
          <path d="M-1.2 -67.5 L1.2 -67.5" />
        </g>
      ) : null}
    </g>
  );
}

/** Head and shoulders, for portraits. */
export function ToyBust({ look }: { look: ToyLook }) {
  const shirt = look.shirt ?? '#f6f3ec';
  return (
    <g>
      <path
        d="M-21 -46 Q-27 -45 -28 -36 L-30 -4 L30 -4 L28 -36 Q27 -45 21 -46 Z"
        fill={look.clothes}
      />
      <path d="M14 -46 L21 -46 Q27 -45 28 -36 L30 -4 L19 -4 Q22 -26 14 -46 Z" fill={shade(look.clothes, 0.15)} opacity="0.7" />
      {look.jacket ? (
        <>
          <path d="M-7 -46 L0 -30 L7 -46 Z" fill={shirt} />
          <path d="M-7 -46 L-1 -31 L-8 -24 L-12 -44 Z" fill={shade(look.clothes, 0.22)} />
          <path d="M7 -46 L1 -31 L8 -24 L12 -44 Z" fill={shade(look.clothes, 0.22)} />
        </>
      ) : (
        <path d="M-8 -46 Q0 -38 8 -46 Z" fill={shade(look.clothes, 0.18)} />
      )}
      <rect x="-5" y="-55" width="10" height="11" rx="4" fill={shade(look.skin, 0.08)} />
      <ToyHead look={look} />
    </g>
  );
}

/** A seated figure (hips at y = 0, feet near y = 44), arms resting forward. */
export function ToySeated({
  look,
  handsOnLap,
  prop,
}: {
  look: ToyLook;
  handsOnLap: boolean;
  prop?: ReactNode;
}) {
  const trousers = look.trousers ?? '#3c4250';
  const shoe = '#2f2c2a';
  const arm = shade(look.clothes, 0.06);
  return (
    <g>
      {/* Stubby lower legs and shoes. */}
      <rect x="-15" y="2" width="13" height="34" rx="6.5" fill={trousers} />
      <rect x="2" y="2" width="13" height="34" rx="6.5" fill={shade(trousers, 0.1)} />
      <rect x="-17.5" y="33" width="16" height="10" rx="5" fill={shoe} />
      <rect x="1.5" y="33" width="16" height="10" rx="5" fill={shoe} />
      <rect x="-20" y="-9" width="40" height="17" rx="8.5" fill={trousers} />
      {/* Torso. */}
      <path d="M-19 -46 Q-25 -44 -25 -34 L-23 -4 L23 -4 L25 -34 Q25 -44 19 -46 Z" fill={look.clothes} />
      <path d="M13 -46 L19 -46 Q25 -44 25 -34 L23 -4 L16 -4 Q19 -26 13 -46 Z" fill={shade(look.clothes, 0.15)} opacity="0.7" />
      {look.jacket ? (
        <>
          <path d="M-6 -46 L0 -32 L6 -46 Z" fill={look.shirt ?? '#f6f3ec'} />
          <path d="M-6 -46 L-1 -33 L-7 -27 L-11 -44 Z" fill={shade(look.clothes, 0.22)} />
          <path d="M6 -46 L1 -33 L7 -27 L11 -44 Z" fill={shade(look.clothes, 0.22)} />
        </>
      ) : (
        <path d="M-7 -46 Q0 -39 7 -46 Z" fill={shade(look.clothes, 0.18)} />
      )}
      {/* Arms as rounded capsules, hands as round mitts. */}
      <path
        d={handsOnLap ? 'M-21 -40 Q-28 -20 -10 -9' : 'M-21 -40 Q-29 -18 -16 -6'}
        fill="none"
        stroke={arm}
        strokeWidth="10"
        strokeLinecap="round"
      />
      <path
        d={handsOnLap ? 'M21 -40 Q28 -20 10 -9' : 'M21 -40 Q29 -20 14 -10'}
        fill="none"
        stroke={shade(arm, 0.1)}
        strokeWidth="10"
        strokeLinecap="round"
      />
      {prop}
      <circle cx={handsOnLap ? -9 : -15} cy={handsOnLap ? -8 : -5} r="5" fill={look.skin} />
      <circle cx={handsOnLap ? 9 : 13} cy={handsOnLap ? -8 : -9} r="5" fill={shade(look.skin, 0.06)} />
      <rect x="-5" y="-55" width="10" height="11" rx="4" fill={shade(look.skin, 0.08)} />
    </g>
  );
}
