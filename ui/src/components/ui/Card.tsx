import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from '../../lib/cn';

// Canon radii for card surfaces: 22px, 26px, or 30px on the ash-mist canvas.
export type CardRadius = 22 | 26 | 30;

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  radius?: CardRadius;
  /** Render the 5px ash-mist glow ring (canon elevation). Off = 1px hairline. */
  glow?: boolean;
  /**
   * Mark the card as clickable: adds the hairline-to-glow hover affordance, a
   * pointer cursor, and a signal-blue focus-visible ring. Pair with `role`,
   * `tabIndex`, and `onClick` (spread through) to make it keyboard operable.
   */
  interactive?: boolean;
  children: ReactNode;
}

// Radius rule: 22 = compact/grid cards and banners, 26 = list rows and section
// cards, 30 = page-level panels. Values map to the @theme radius tokens.
const RADIUS_CLASS: Record<CardRadius, string> = {
  22: 'rounded-2xl-2',
  26: 'rounded-3xl',
  30: 'rounded-3xl-2',
};

export function Card({
  radius = 22,
  glow = true,
  interactive = false,
  className,
  children,
  ...props
}: CardProps) {
  return (
    <div
      className={cn(
        'bg-paper-white p-5',
        RADIUS_CLASS[radius],
        // Elevation is a glow ring or hairline outline, never a drop shadow.
        interactive
          ? 'card-hover cursor-pointer shadow-hairline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-blue'
          : glow
            ? 'shadow-glow'
            : 'shadow-hairline',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
