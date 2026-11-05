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
        'rounded-[22px] border border-gilt/60 bg-paper-white/85 px-4 py-2 shadow-glow backdrop-blur-md',
      )}
    >
      <NavLink to="/" className="flex shrink-0 items-center gap-2">
        <span className="bg-dusk-mark h-6 w-6 rounded-full shadow-[0_0_0_1px_#9a6a22]" aria-hidden="true" />
        <span className="font-display text-[16px] font-semibold tracking-[0.14em] text-ink-black">
          AGORA
        </span>
      </NavLink>
      <span className="h-6 w-px shrink-0 bg-gilt/60" aria-hidden="true" />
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
                  'flex items-center gap-1.5 rounded-[50px] px-3 py-1.5 transition-colors',
                  'font-display text-[11px] tracking-[0.1em] uppercase',
                  active
                    ? 'bg-[linear-gradient(180deg,#a8742a,#7f5010)] text-paper-white'
                    : 'text-ink-black hover:bg-gilt-soft/60',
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
          <span className="h-6 w-px shrink-0 bg-gilt/60" aria-hidden="true" />
          <NavLink
            to="/"
            title="Switch or add a company"
            className="hidden shrink-0 items-center gap-1 text-[14px] italic text-smoke hover:text-ink-black md:flex"
          >
            Studying{' '}
            <span className="font-semibold not-italic text-signal-blue">
              {active.company.split(':')[0]}
            </span>
          </NavLink>
        </>
      ) : null}
    </nav>
  );
}
