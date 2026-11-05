import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';

interface EyebrowProps {
  className?: string;
  children: ReactNode;
}

/**
 * The 12px uppercase caption used for section labels and stat captions. One
 * primitive so size and tracking never drift between call sites; override the
 * color through `className` (e.g. `text-paper-white/70` on the dusk gradient).
 */
export function Eyebrow({ className, children }: EyebrowProps) {
  return (
    <span
      className={cn(
        'text-[11.5px] leading-caption tracking-[0.06em] font-medium uppercase text-smoke',
        className,
      )}
    >
      {children}
    </span>
  );
}
