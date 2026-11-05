// A persona's portrait: the head and shoulders of their toy figure from the
// Agora square (same skin, hair, clothes, age cues, decided by their id), on a
// soft backdrop, cropped to a circle. Illustrations, not photos: these are
// simulated people.

import { useId } from 'react';
import { cn } from '../lib/cn';
import { genderOf, lookFor } from './personaLook';
import { ToyBust } from './toyFigure';

export interface PortraitSubject {
  id: string;
  name: string;
  age?: number | null;
  occupation?: string | null;
  profile?: Record<string, unknown>;
}

const BACKDROPS = ['#e6ecf3', '#efe8dc', '#e3e9ef', '#ece6dc', '#e7ebf0'];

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
  const backdrop = BACKDROPS[persona.id.length % BACKDROPS.length];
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
      </defs>
      <g clipPath={`url(#clip-${uid})`}>
        <rect width="100" height="100" fill={backdrop} />
        <circle cx="50" cy="112" r="46" fill="#ffffff" opacity="0.35" />
        <g transform="translate(50 47) scale(1.42) translate(0 66)">
          <ToyBust
            look={{
              ...look,
              shirt: '#f6f3ec',
              older: (persona.age ?? 35) >= 55 && !look.female,
            }}
          />
        </g>
      </g>
    </svg>
  );
}
