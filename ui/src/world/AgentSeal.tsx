import { cn } from '../lib/cn';
import type { Room } from './rooms';

interface AgentSealProps {
  room: Room;
  size?: number;
  className?: string;
  /** Light mark for dark backgrounds (banners, the atrium hero). */
  inverse?: boolean;
}

/** The agent's mark: their emblem in the accent colour inside a thin ring. */
export function AgentSeal({ room, size = 56, className, inverse = false }: AgentSealProps) {
  const Emblem = room.emblem;
  return (
    <span
      className={cn(
        'relative inline-flex shrink-0 items-center justify-center rounded-full',
        inverse
          ? 'bg-paper-white/95 text-ink-black shadow-[0_0_0_1px_rgba(255,255,255,0.5)]'
          : 'bg-paper-white text-signal-blue shadow-[0_0_0_1px_var(--color-gilt),0_1px_2px_rgba(28,26,23,0.08)]',
        !room.awake && 'opacity-60',
        className,
      )}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <Emblem size={Math.round(size * 0.44)} strokeWidth={1.5} />
    </span>
  );
}
