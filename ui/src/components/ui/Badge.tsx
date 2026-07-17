import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';
import type { Verdict } from '../../lib/api';

export type BadgeVariant = 'neutral' | 'blue-tint' | 'outline';

interface BadgeProps {
  variant?: BadgeVariant;
  className?: string;
  children: ReactNode;
}

const VARIANTS: Record<BadgeVariant, string> = {
  // Neutral: ash-mist bg, graphite text.
  neutral: 'bg-ash-mist text-graphite',
  // Active / PASS: signal-blue tinted background and text.
  'blue-tint': 'bg-[rgba(0,122,255,0.12)] text-signal-blue',
  // BLOCK: ghost pill, 1.5px black border, black text. No red semantics.
  outline: 'bg-transparent text-ink-black border-[1.5px] border-ink-black',
};

/**
 * Map a gate verdict to its canon badge variant. PASS reads as the single
 * chromatic accent; WARN stays neutral; BLOCK is an outlined ghost pill. No
 * red/green/amber semantics anywhere.
 */
export function verdictVariant(verdict: Verdict | string): BadgeVariant {
  switch (verdict) {
    case 'PASS':
      return 'blue-tint';
    case 'BLOCK':
      return 'outline';
    case 'WARN':
    default:
      return 'neutral';
  }
}

export function Badge({ variant = 'neutral', className, children }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-[50px] px-2.5 py-1',
        'text-[12px] font-medium leading-none tracking-[-0.24px]',
        VARIANTS[variant],
        className,
      )}
    >
      {children}
    </span>
  );
}
