import { cn } from '../lib/cn';
import type { Room } from './rooms';

interface AgentSealProps {
  room: Room;
  size?: number;
  className?: string;
}

/** The agent's gilded medallion: their emblem struck in gold on a dark coin. */
export function AgentSeal({ room, size = 56, className }: AgentSealProps) {
  const Emblem = room.emblem;
  return (
    <span
      className={cn(
        'relative inline-flex shrink-0 items-center justify-center rounded-full',
        'bg-[radial-gradient(circle_at_35%_30%,#5a3c22,#24150b_70%)]',
        'shadow-[0_0_0_2px_#c9a25c,0_0_0_5px_rgba(201,162,92,0.25),0_8px_18px_-8px_rgba(0,0,0,0.6)]',
        !room.awake && 'grayscale-[0.6]',
        className,
      )}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <Emblem size={size * 0.46} strokeWidth={1.4} color="#e8c77e" />
    </span>
  );
}
