import type { ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import { cn } from '../../lib/cn';
import { RoomBanner } from '../../world/RoomBanner';
import { roomFor } from '../../world/rooms';
import { NavCapsule } from './NavCapsule';

interface PageShellProps {
  children: ReactNode;
  className?: string;
  /** Hide the room banner (the atrium paints its own full scene). */
  bare?: boolean;
}

/**
 * Standard page frame: the room map on top, the banner of the room this page
 * sits in, then a centered 1200px column. Each page fades in as you walk in.
 */
export function PageShell({ children, className, bare = false }: PageShellProps) {
  const room = roomFor(useLocation().pathname);
  return (
    <div className="min-h-screen pb-24">
      <NavCapsule />
      <main
        className={cn(
          'room-enter mx-auto flex max-w-[1200px] flex-col gap-12 px-4 pt-8 md:px-6',
          className,
        )}
      >
        {bare ? null : <RoomBanner room={room} />}
        {children}
      </main>
    </div>
  );
}
