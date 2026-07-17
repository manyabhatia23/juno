import type { ReactNode } from 'react';
import { cn } from '../lib/cn';

interface DuskHeroProps {
  title: string;
  subtitle?: string;
  /** Hero pill CTA slot (white fill / black text on the gradient). */
  action?: ReactNode;
  className?: string;
}

/**
 * The single dramatic gradient moment: a rounded dusk band carrying white serif
 * display copy and an optional hero pill. White text only, never black, per the
 * design hard rules.
 */
export function DuskHero({ title, subtitle, action, className }: DuskHeroProps) {
  return (
    <section
      className={cn(
        'bg-dusk flex flex-col gap-6 rounded-[30px] px-10 py-14 text-paper-white',
        className,
      )}
    >
      <div className="flex flex-col gap-3">
        <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-paper-white">
          {title}
        </h1>
        {subtitle ? (
          <p className="max-w-[560px] text-[18px] leading-[1.35] tracking-[-0.36px] text-paper-white/90">
            {subtitle}
          </p>
        ) : null}
      </div>
      {action ? <div className="flex items-center gap-3">{action}</div> : null}
    </section>
  );
}
