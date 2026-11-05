import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { cn } from '../../lib/cn';

interface FilterPillProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  selected?: boolean;
  children: ReactNode;
}

/**
 * Selected-state chip for filters, tabs, and pickers. The active choice reads
 * as the blue-tint active state (canon), never as the primary CTA pill, so a
 * filled blue pill keeps exactly one meaning: "this runs something". Unselected
 * chips stay quiet: white with a hairline ring, no ink border.
 */
export function FilterPill({
  selected = false,
  className,
  children,
  type = 'button',
  ...props
}: FilterPillProps) {
  return (
    <button
      type={type}
      aria-pressed={selected}
      className={cn(
        'inline-flex items-center justify-center rounded-[50px] px-4 py-2',
        'text-[14px] leading-none tracking-[-0.28px] transition-colors duration-150',
        selected
          ? 'bg-[rgba(201,162,92,0.25)] font-semibold text-signal-blue'
          : 'bg-paper-white font-medium text-graphite shadow-hairline hover:text-ink-black',
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
