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
        className="mx-auto flex max-w-[1200px] flex-wrap items-center gap-x-4 px-4 pt-1.5 sm:h-12 sm:flex-nowrap sm:pt-0 md:px-6"
      >
        <NavLink to="/" className="flex shrink-0 items-center" aria-label="Juno home">
          <JunoLogo className="max-sm:[&>span:last-child]:hidden" />
        </NavLink>
        <ul
          className={cn(
            // Phones: the rooms get their own full-width row under the logo,
            // so nothing hides off the edge. Wider screens: one line.
            'order-last flex w-full min-w-0 flex-nowrap items-center justify-between sm:order-none sm:ml-auto sm:w-auto sm:justify-start sm:gap-1',
          )}
        >
          {ROOMS.map((room) => {
            const active = room.id === here.id;
            return (
              <li key={room.id} className={cn('shrink-0', room.id === 'atrium' && 'max-sm:hidden')}>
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
                    'relative block whitespace-nowrap px-1.5 py-1.5 text-[13px] transition-colors sm:px-2.5',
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
        <span className="h-4 w-px shrink-0 bg-gilt max-sm:hidden" aria-hidden="true" />
        <span className="max-sm:ml-auto">
          <ThemeToggle />
        </span>
      </nav>
    </header>
  );
}
