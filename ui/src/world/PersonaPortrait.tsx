// An illustrated head-and-shoulders portrait of a persona, drawn in code from
// the same look as their figure in the Agora square (skin, hair, clothing,
// age and gender cues), cropped to a circle. Editorial illustration, not a
// photo: these are simulated people.

import { useId } from 'react';
import { cn } from '../lib/cn';
import { genderOf, Hair, INK, lookFor } from './personaLook';

export interface PortraitSubject {
  id: string;
  name: string;
  age?: number | null;
  occupation?: string | null;
  profile?: Record<string, unknown>;
}

const BACKDROPS = ['#e7e2d8', '#dfe3e6', '#e6ddd6', '#dde3db', '#e3dfe8'];

export function PersonaPortrait({
  persona,
  size = 96,
  className,
}: {
  persona: PortraitSubject;
  size?: number;
  className?: string;
}) {
  const uid = useId().replace(/:/g, '');
  const look = lookFor(persona, genderOf(persona.profile));
  const age = persona.age ?? 35;
  const backdrop = BACKDROPS[persona.id.length % BACKDROPS.length];
  const older = age >= 50;
  return (
    <svg
      viewBox="0 0 100 100"
      width={size}
      height={size}
      className={cn('shrink-0 rounded-full', className)}
      role="img"
      aria-label={`Illustrated portrait of ${persona.name}`}
    >
      <defs>
        <clipPath id={`clip-${uid}`}>
          <circle cx="50" cy="50" r="50" />
        </clipPath>
        <pattern id={`hatch-${uid}`} width="2.4" height="2.4" patternUnits="userSpaceOnUse" patternTransform="rotate(-40)">
          <line x1="0" y1="1.2" x2="2.4" y2="1.2" stroke={INK} strokeWidth="0.35" />
        </pattern>
      </defs>
      <g clipPath={`url(#clip-${uid})`}>
        <rect width="100" height="100" fill={backdrop} />
        <rect x="62" width="38" height="100" fill={`url(#hatch-${uid})`} opacity="0.18" />
        {/* Head drawn in the figure's coordinates, scaled up and centred. */}
        <g transform="translate(50 47) scale(1.85) translate(0 66)">
          {look.style === 'long' ? (
            <path d="M-16 -66 Q-19 -36 -15 -24 L15 -24 Q19 -36 16 -66 Z" fill={look.hair} stroke={INK} strokeWidth="0.6" />
          ) : null}
          {/* Shoulders and clothing. */}
          <path
            d="M-30 -14 Q-29 -40 -10 -45 L10 -45 Q29 -40 30 -14 Z"
            fill={look.clothes}
            stroke={INK}
            strokeWidth="0.6"
          />
          {look.jacket ? (
            <>
              <path d="M-7 -45 L0 -32 L-5 -14 L-12 -14 Z" fill="#00000022" stroke={INK} strokeWidth="0.45" />
              <path d="M7 -45 L0 -32 L5 -14 L12 -14 Z" fill="#00000022" stroke={INK} strokeWidth="0.45" />
              <path d="M-5 -45 L0 -34 L5 -45 Z" fill="#f4f1ea" stroke={INK} strokeWidth="0.45" />
            </>
          ) : (
            <path d="M-6.5 -45 Q0 -38 6.5 -45" fill="none" stroke={INK} strokeWidth="0.55" />
          )}
          <rect x="-4" y="-55" width="8" height="10" fill={look.skin} stroke={INK} strokeWidth="0.55" />
          <path d="M-4 -49 Q0 -46 4 -49" fill="none" stroke={INK} strokeWidth="0.4" opacity="0.5" />
          {/* Ears, face, and the light falling from the left. */}
          <ellipse cx="-13" cy="-65" rx="2.4" ry="3.4" fill={look.skin} stroke={INK} strokeWidth="0.5" />
          <ellipse cx="13" cy="-65" rx="2.4" ry="3.4" fill={look.skin} stroke={INK} strokeWidth="0.5" />
          <ellipse cx="0" cy="-66" rx="13" ry="14.5" fill={look.skin} stroke={INK} strokeWidth="0.65" />
          <path d="M5 -79 Q14 -70 11 -58 Q8 -53 3 -52 Q10 -60 5 -79 Z" fill={INK} opacity="0.07" />
          {look.style === 'long' ? (
            <path d="M-14 -68 Q0 -88 14 -68 Q8 -77 0 -76 Q-8 -77 -14 -68 Z" fill={look.hair} stroke={INK} strokeWidth="0.6" />
          ) : (
            <Hair style={look.style} colour={look.hair} />
          )}
          {/* Brows, eyes, nose, mouth. */}
          <path d="M-7.5 -70.5 Q-4.5 -72 -2 -70.8" fill="none" stroke={look.hair === '#b9b4ac' ? '#7d776e' : look.hair} strokeWidth="0.9" strokeLinecap="round" />
          <path d="M2 -70.8 Q4.5 -72 7.5 -70.5" fill="none" stroke={look.hair === '#b9b4ac' ? '#7d776e' : look.hair} strokeWidth="0.9" strokeLinecap="round" />
          <ellipse cx="-4.6" cy="-66.6" rx="1.1" ry="1.25" fill={INK} />
          <ellipse cx="4.6" cy="-66.6" rx="1.1" ry="1.25" fill={INK} />
          {look.female ? (
            <>
              <path d="M-6.4 -67.6 L-6.9 -68.3" stroke={INK} strokeWidth="0.45" />
              <path d="M6.4 -67.6 L6.9 -68.3" stroke={INK} strokeWidth="0.45" />
            </>
          ) : null}
          {older ? (
            <>
              <path d="M-8 -65.5 L-9.3 -64.6 M-8 -66.6 L-9.4 -66.6" stroke={INK} strokeWidth="0.3" opacity="0.6" />
              <path d="M8 -65.5 L9.3 -64.6 M8 -66.6 L9.4 -66.6" stroke={INK} strokeWidth="0.3" opacity="0.6" />
              <path d="M-5 -59.8 Q-6.2 -58.2 -5.6 -57" fill="none" stroke={INK} strokeWidth="0.3" opacity="0.5" />
            </>
          ) : null}
          <path d="M0.4 -66 Q1.6 -62 0.2 -61 Q-0.6 -60.8 -1.2 -61.2" fill="none" stroke={INK} strokeWidth="0.55" strokeLinecap="round" />
          <path
            d="M-3.6 -57.6 Q0 -55.3 3.6 -57.6"
            fill={look.female ? '#b8665a' : 'none'}
            fillOpacity={look.female ? 0.55 : 0}
            stroke={INK}
            strokeWidth="0.6"
            strokeLinecap="round"
          />
          <circle cx="-7.6" cy="-60.8" r="2.3" fill="#d9846b" opacity="0.15" />
          <circle cx="7.6" cy="-60.8" r="2.3" fill="#d9846b" opacity="0.15" />
          {look.glasses ? (
            <g fill="none" stroke={INK} strokeWidth="0.6">
              <circle cx="-4.6" cy="-66.4" r="3.4" />
              <circle cx="4.6" cy="-66.4" r="3.4" />
              <path d="M-1.2 -66.6 Q0 -67.6 1.2 -66.6 M-8 -66.8 L-12.4 -67.6 M8 -66.8 L12.4 -67.6" />
            </g>
          ) : null}
        </g>
      </g>
      <circle cx="50" cy="50" r="49.4" fill="none" stroke={INK} strokeOpacity="0.18" strokeWidth="1.2" />
    </svg>
  );
}
