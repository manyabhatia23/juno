import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';
import { Eyebrow } from './Eyebrow';

interface StatCapsuleProps {
  label: string;
  value: ReactNode;
  className?: string;
}

// A metric cell: smoke caption label above a serif 36px display value.
export function StatCapsule({ label, value, className }: StatCapsuleProps) {
  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <Eyebrow>{label}</Eyebrow>
      <span className="font-display text-heading leading-heading tracking-heading text-ink-black">
        {value}
      </span>
    </div>
  );
}
