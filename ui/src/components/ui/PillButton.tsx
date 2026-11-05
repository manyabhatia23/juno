import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { cn } from '../../lib/cn';

export type PillVariant = 'primary' | 'hero' | 'heroGhost' | 'ghost';

interface PillButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: PillVariant;
  children: ReactNode;
}

// Canon: every interactive element is a full pill (radius 50px), Inter, no serif.
const VARIANTS: Record<PillVariant, string> = {
  // Primary: signal-blue fill, white text, Inter 600, button shadow.
  primary:
    'bg-[linear-gradient(180deg,#a8742a,#7f5010)] text-paper-white font-semibold shadow-button hover:brightness-110',
  // Hero: white fill, black text (sits on the dusk gradient).
  hero: 'bg-paper-white text-ink-black font-semibold shadow-button hover:opacity-90',
  // Ghost: transparent, 1.5px black border, black Inter 500 text.
  ghost:
    'bg-transparent text-ink-black font-medium border-[1.5px] border-ink-black hover:opacity-60',
  // Hero ghost: white border/text on the dusk gradient (canon forbids black
  // text on the gradient, so the hero secondary never uses the black ghost).
  heroGhost:
    'bg-transparent text-paper-white font-medium border-[1.5px] border-paper-white hover:opacity-60',
};

export function PillButton({
  variant = 'primary',
  className,
  children,
  type = 'button',
  ...props
}: PillButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-[50px]',
        'px-6 py-3 font-display text-[12px] leading-none tracking-[0.12em] uppercase',
        'transition-opacity duration-150 disabled:cursor-not-allowed disabled:opacity-40',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-blue',
        VARIANTS[variant],
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}
