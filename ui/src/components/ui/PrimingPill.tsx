import { cn } from '../../lib/cn';

interface PrimingPillProps {
  active: number;
  target: number;
  /** Optional trailing sentence, e.g. "New personas appear here automatically." */
  note?: string;
  className?: string;
}

/**
 * The single background-priming indicator: ping dot, plain label, progress.
 * Rendered inside the floating PrimeBanner on most routes and inline on the
 * Personas page (where the floating banner is suppressed to avoid doubling).
 */
export function PrimingPill({ active, target, note, className }: PrimingPillProps) {
  return (
    <span className={cn('flex items-center gap-3', className)}>
      <span className="relative flex h-2.5 w-2.5 flex-none" aria-hidden>
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-signal-blue opacity-60" />
        <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-signal-blue" />
      </span>
      <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-ink-black">
        Priming calibrated personas
      </span>
      <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-smoke">
        {active} of {target} ready{note ? `. ${note}` : ''}
      </span>
    </span>
  );
}
