// The agents in person: each an illustrated goddess (see GoddessArt.tsx), in
// the same illustration language as the personas. The Agora, the customers'
// room, is Polyhymnia, muse of many voices.

import { cn } from '../lib/cn';
import { GoddessPortrait, type GoddessId } from './GoddessArt';
import type { Room } from './rooms';

interface AgentSealProps {
  room: Room;
  size?: number;
  className?: string;
  /** Light ring for dark backgrounds (banners, the home hero). */
  inverse?: boolean;
}

/** The agent's illustrated portrait. */
export function AgentSeal({ room, size = 56, className, inverse = false }: AgentSealProps) {
  return (
    <span
      className={cn(
        'relative inline-flex shrink-0 rounded-full',
        inverse
          ? 'shadow-[0_0_0_1.5px_rgba(255,255,255,0.55)]'
          : 'shadow-[0_1px_3px_rgba(13,29,54,0.25)]',
        !room.awake && 'opacity-60',
        className,
      )}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <GoddessPortrait id={room.id as GoddessId} size={size} className="h-full w-full" />
    </span>
  );
}
