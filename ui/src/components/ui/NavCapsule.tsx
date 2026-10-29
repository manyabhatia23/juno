import { NavLink } from 'react-router-dom';
import { cn } from '../../lib/cn';

interface NavItem {
  label: string;
  to: string;
}

// Links render in the Product-style order from the spec.
const ITEMS: NavItem[] = [
  { label: 'Dashboard', to: '/' },
  { label: 'Brief', to: '/brief' },
  { label: 'Personas', to: '/personas' },
  { label: 'Panel', to: '/panel' },
  { label: 'Vera', to: '/vera' },
  { label: 'Studies', to: '/studies' },
  { label: 'Deliverables', to: '/deliverables' },
  { label: 'Pulse', to: '/pulse' },
  { label: 'Run', to: '/run' },
];

export function NavCapsule() {
  return (
    <nav
      className={cn(
        'sticky top-4 z-10 mx-auto flex w-fit max-w-[calc(100vw-32px)] items-center gap-6',
        // Floating white capsule: radius 22px, 1px border + 5px ash glow ring.
        // On narrow viewports the capsule stays within the screen and its
        // items scroll horizontally inside it instead of widening the page.
        'overflow-x-auto [-ms-overflow-style:none] [scrollbar-width:none]',
        '[&::-webkit-scrollbar]:hidden',
        'rounded-[22px] border border-ash-mist bg-paper-white px-4 py-2 shadow-glow',
      )}
    >
      <div className="flex shrink-0 items-center gap-2">
        {/* Brand: gradient circle mark + serif-free wordmark. */}
        <span className="bg-dusk-mark h-6 w-6 rounded-full" aria-hidden="true" />
        <span className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">Agora</span>
      </div>
      <ul className="flex items-center gap-5">
        {ITEMS.map((item) => (
          <li key={item.to} className="shrink-0">
            <NavLink
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                cn(
                  'rounded-[50px] text-[14px] font-medium tracking-[-0.28px] transition-opacity',
                  'focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-signal-blue',
                  isActive ? 'text-signal-blue' : 'text-ink-black hover:opacity-60',
                )
              }
            >
              {item.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
