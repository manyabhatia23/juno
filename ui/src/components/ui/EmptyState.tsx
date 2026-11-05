import { cn } from '../../lib/cn';
import { PillButton } from './PillButton';

interface EmptyStateCta {
  label: string;
  onClick: () => void;
}

interface EmptyStateProps {
  title: string;
  body?: string;
  cta?: EmptyStateCta;
  className?: string;
}

// Editorial empty state: serif heading, smoke body copy, optional pill CTA.
export function EmptyState({ title, body, cta, className }: EmptyStateProps) {
  return (
    <div className={cn('flex flex-col items-start gap-4 py-12', className)}>
      <h2 className="font-display text-[32px] leading-[1.15] tracking-[0.02em] text-ink-black">
        {title}
      </h2>
      {body ? (
        <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
          {body}
        </p>
      ) : null}
      {cta ? (
        <PillButton variant="primary" onClick={cta.onClick}>
          {cta.label}
        </PillButton>
      ) : null}
    </div>
  );
}
