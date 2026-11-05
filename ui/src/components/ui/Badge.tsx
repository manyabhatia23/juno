import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';
import type { Verdict } from '../../lib/api';

export type BadgeVariant = 'neutral' | 'blue-tint' | 'outline' | 'solid';

interface BadgeProps {
  variant?: BadgeVariant;
  className?: string;
  children: ReactNode;
}

const VARIANTS: Record<BadgeVariant, string> = {
  // Neutral: ash-mist bg, graphite text.
  neutral: 'bg-ash-mist text-graphite',
  // Active / PASS: signal-blue tinted background and text.
  'blue-tint': 'bg-[rgba(201,162,92,0.22)] text-signal-blue',
  // BLOCK: ghost pill, 1.5px black border, black text. No red semantics.
  outline: 'bg-transparent text-ink-black border-[1.5px] border-ink-black',
  // NOT USABLE: solid ink fill, paper-white text. The strongest stop affordance
  // in the monochrome canon; never borrows the blue accent reserved for PASS.
  solid: 'bg-ink-black text-paper-white',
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

/**
 * Map a gate decision-readiness tier to its canon badge variant. NOT USABLE is
 * the most severe state (solid ink pill, the strongest stop affordance);
 * HYPOTHESIS ONLY reads as a caution (neutral). Neither ever borrows the blue
 * accent reserved for a clean PASS, so a floored or capped artifact can never
 * masquerade as usable.
 */
export function readinessVariant(readiness: string): BadgeVariant {
  switch (readiness) {
    case 'NOT USABLE':
      return 'solid';
    case 'HYPOTHESIS ONLY':
    default:
      return 'neutral';
  }
}

export function Badge({ variant = 'neutral', className, children }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-[50px] px-2.5 py-1',
        'text-[12px] font-medium leading-[1.3] tracking-[-0.24px]',
        VARIANTS[variant],
        className,
      )}
    >
      {children}
    </span>
  );
}
