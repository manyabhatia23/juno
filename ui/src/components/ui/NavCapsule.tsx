import { NavLink, useLocation } from 'react-router-dom';
import { cn } from '../../lib/cn';
import { roomFor, ROOMS } from '../../world/rooms';
import { JunoLogo } from '../../world/JunoLogo';
import { ThemeToggle } from '../../world/theme';

/**
 * The top bar, kept quiet: Juno's logo, then "Juno" (home) and the other
 * rooms as plain words with a thin underline on the one you're in, and the
 * light/dark switch. Everything else lives in the rooms themselves.
 */
export function NavCapsule() {
  const { pathname } = useLocation();
  const here = roomFor(pathname);
  return (
    <header className="sticky top-0 z-20 bg-ash-mist/80 backdrop-blur-md">
      <nav
        aria-label="Rooms"
        className="mx-auto flex h-12 max-w-[1200px] items-center gap-4 px-4 md:px-6"
      >
        <NavLink to="/" className="flex shrink-0 items-center" aria-label="Juno home">
          <JunoLogo className="max-sm:[&>span:last-child]:hidden" />
        </NavLink>
        <ul
          className={cn(
            'ml-auto flex min-w-0 flex-nowrap items-center gap-0.5 overflow-x-auto sm:gap-1',
            '[-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden',
          )}
        >
          {ROOMS.map((room) => {
            const active = room.id === here.id;
            return (
              <li key={room.id} className="shrink-0">
                <NavLink
                  to={room.links[0].to}
                  title={
                    room.id === 'atrium'
                      ? 'Back to Juno'
                      : room.id === 'agora'
                        ? 'The Agora: your customers'
                        : `${room.agent}: ${room.label}`
                  }
                  aria-current={active ? 'page' : undefined}
                  className={cn(
                    'relative block whitespace-nowrap px-2 py-1.5 text-[13px] transition-colors sm:px-2.5',
                    active ? 'font-medium text-ink-black' : 'text-smoke hover:text-ink-black',
                    !room.awake && !active && 'opacity-60',
                  )}
                >
                  {room.id === 'atrium' ? 'Juno' : room.label}
                  {active ? (
                    <span className="absolute inset-x-2 -bottom-px h-[1.5px] rounded-full bg-ink-black sm:inset-x-2.5" aria-hidden="true" />
                  ) : null}
                </NavLink>
              </li>
            );
          })}
        </ul>
        <span className="h-4 w-px shrink-0 bg-gilt" aria-hidden="true" />
        <ThemeToggle />
      </nav>
    </header>
  );
}
