// Juno's mark: an abstract peacock-feather eye (Juno's bird), nested
// teardrops in navy, dark blue and beige, then "Juno" in the display serif.
// The accents are fixed colours; the word follows the text colour so it reads
// on light and dark backgrounds alike.

import { cn } from '../lib/cn';

export function JunoMark({ size = 24, className }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 32 32" width={size} height={size} className={cn('shrink-0', className)} aria-hidden="true">
      <path d="M16 2 C25 9 27 17 24 23 C21.5 28 10.5 28 8 23 C5 17 7 9 16 2 Z" fill="#1b2f4b" stroke="#e8dcc6" strokeWidth="0.9" />
      <path d="M16 7.5 C22 12.5 23 18 21 21.6 C19.4 24.6 12.6 24.6 11 21.6 C9 18 10 12.5 16 7.5 Z" fill="#e8dcc6" />
      <path d="M16 12 C19.6 15.2 20 18.6 18.8 20.6 C17.8 22.2 14.2 22.2 13.2 20.6 C12 18.6 12.4 15.2 16 12 Z" fill="#2f6ba8" />
      <circle cx="16" cy="18.4" r="2.1" fill="#1b2f4b" />
      <path d="M16 23.6 L16 30.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" className="text-ink-black" />
    </svg>
  );
}

export function JunoLogo({ className }: { className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-1.5', className)}>
      <JunoMark size={24} />
      <span className="font-display text-[19px] leading-none font-semibold tracking-[-0.01em] text-ink-black">
        Juno
      </span>
    </span>
  );
}
