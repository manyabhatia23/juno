import type { ReactNode } from 'react';
import { cn } from '../../lib/cn';
import { NavCapsule } from './NavCapsule';

interface PageShellProps {
  children: ReactNode;
  className?: string;
}

/**
 * Standard page frame: ash-mist canvas, floating nav capsule at the top, and a
 * centered 1200px content column with generous section gaps.
 */
export function PageShell({ children, className }: PageShellProps) {
  return (
    <div className="min-h-screen bg-ash-mist pb-24">
      <NavCapsule />
      <main
        className={cn(
          'mx-auto flex max-w-[1200px] flex-col gap-12 px-6 pt-12',
          className,
        )}
      >
        {children}
      </main>
    </div>
  );
}
