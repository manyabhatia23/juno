import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';

interface StatCapsuleProps {
  label: string;
  value: ReactNode;
  className?: string;
}

// A metric cell: smoke caption label above a serif 36px display value.
export function StatCapsule({ label, value, className }: StatCapsuleProps) {
  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <span className="text-[12px] font-medium uppercase tracking-[-0.24px] text-smoke">
        {label}
      </span>
      <span className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        {value}
      </span>
    </div>
  );
}
