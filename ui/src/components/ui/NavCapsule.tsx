import { NavLink, useLocation } from 'react-router-dom';
import { cn } from '../../lib/cn';
import { roomFor, ROOMS } from '../../world/rooms';
import { useActiveProject } from '../../world/JunoDesk';

/**
 * The world map bar: one door per room, the room you stand in lit in gold, and
 * the company being studied on the right.
 */
export function NavCapsule() {
  const { pathname } = useLocation();
  const here = roomFor(pathname);
  const { active } = useActiveProject();
  return (
    <nav
      aria-label="Rooms"
      className={cn(
        'sticky top-4 z-20 mx-auto flex w-fit max-w-[calc(100vw-32px)] items-center gap-5',
        'overflow-x-auto [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden',
        'rounded-[14px] bg-paper-white/90 px-3 py-1.5 shadow-glow backdrop-blur-md',
      )}
    >
      <NavLink to="/" className="flex shrink-0 items-center gap-2">
        <span
          className="flex h-6 w-6 items-center justify-center rounded-[7px] bg-ink-black font-wordmark text-[13px] font-semibold text-paper-white"
          aria-hidden="true"
        >
          A
        </span>
        <span className="font-wordmark text-[15px] font-semibold tracking-[0.16em] text-ink-black">
          AGORA
        </span>
      </NavLink>
      <span className="h-5 w-px shrink-0 bg-gilt" aria-hidden="true" />
      <ul className="flex items-center gap-1">
        {ROOMS.map((room) => {
          const Emblem = room.emblem;
          const active = room.id === here.id;
          return (
            <li key={room.id} className="shrink-0">
              <NavLink
                to={room.links[0].to}
                title={`${room.name}: ${room.agent}, ${room.role}`}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'flex items-center gap-1.5 rounded-[9px] px-2.5 py-1.5 transition-colors',
                  'text-[13px] font-medium tracking-[-0.01em]',
                  active
                    ? 'bg-ash-mist text-ink-black shadow-hairline'
                    : 'text-smoke hover:bg-ash-mist hover:text-ink-black',
                  !room.awake && !active && 'opacity-60',
                )}
              >
                <Emblem size={14} strokeWidth={1.6} aria-hidden="true" />
                <span className="hidden lg:inline">{room.agent}</span>
              </NavLink>
            </li>
          );
        })}
      </ul>
      {active ? (
        <>
          <span className="h-5 w-px shrink-0 bg-gilt" aria-hidden="true" />
          <NavLink
            to="/"
            title="Switch or add a company"
            className="hidden shrink-0 items-center gap-1.5 text-[13px] text-smoke hover:text-ink-black md:flex"
          >
            Studying{' '}
            <span className="font-medium text-ink-black">
              {active.company.split(':')[0]}
            </span>
          </NavLink>
        </>
      ) : null}
    </nav>
  );
}
