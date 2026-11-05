// A persona's portrait: head and shoulders of the same illustrated person who
// sits in the Agora square (same face, hair, clothes and age cues, decided by
// their profile and id), on a soft backdrop, cropped to a circle. Illustrations,
// not photos: these are simulated people.

import { useId } from 'react';
import { cn } from '../lib/cn';
import { usePersona } from '../lib/queries';
import { HumanBust, humanLookFor } from './humanFigure';
import { hash } from './personaLook';

export interface PortraitSubject {
  id: string;
  name: string;
  age?: number | null;
  occupation?: string | null;
  profile?: Record<string, unknown>;
}

const BACKDROPS = ['#e3eaf2', '#efe7da', '#e6ece7', '#ece4e6', '#e8e6f0'];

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
  // Cards pass a summary without the profile; read it so the look matches the square.
  const detail = usePersona(persona.profile ? '' : persona.id).data;
  const profile = persona.profile ?? (detail?.profile as Record<string, unknown> | undefined);
  const look = humanLookFor({ ...persona, profile });
  const backdrop = BACKDROPS[hash(persona.id) % BACKDROPS.length];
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
        <radialGradient id={`light-${uid}`} cx="30%" cy="20%" r="80%">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.55" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g clipPath={`url(#clip-${uid})`}>
        <rect width="100" height="100" fill={backdrop} />
        <rect width="100" height="100" fill={`url(#light-${uid})`} />
        <g transform="translate(50 50) scale(1.6) translate(0 75.75)">
          <HumanBust look={look} />
        </g>
      </g>
    </svg>
  );
}
