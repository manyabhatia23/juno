import { useLayoutEffect, useRef } from 'react';
import { NavLink } from 'react-router-dom';
import { cn } from '../lib/cn';
import { AgentSeal } from './AgentSeal';
import type { Room } from './rooms';
import { gsap, MOTION_OK, SplitTitle } from './motion';
import { Scene } from './Scene';

/**
 * The view as you walk into a room: its painted scene, the agent who keeps it
 * and what they say, and the doors to the pages inside.
 */
export function RoomBanner({ room }: { room: Room }) {
  const ref = useRef<HTMLElement>(null);
  // As you scroll past, the scene sinks and swells while the words lift away.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const mm = gsap.matchMedia();
    mm.add(MOTION_OK, () => {
      const scroll = { trigger: el, start: 'top top+=80', end: 'bottom top', scrub: true };
      gsap.to(el.querySelector('[data-scene]'), { yPercent: 18, scale: 1.15, ease: 'none', scrollTrigger: scroll });
      gsap.to(el.querySelector('[data-copy]'), { yPercent: -25, opacity: 0, ease: 'none', scrollTrigger: scroll });
      gsap.from(el.querySelectorAll('[data-rise]'), {
        y: 30,
        opacity: 0,
        duration: 1,
        delay: 0.35,
        stagger: 0.1,
        ease: 'expo.out',
      });
    });
    return () => mm.revert();
  }, [room.id]);
  return (
    <section ref={ref} className="relative overflow-hidden rounded-[30px] shadow-glow">
      <div data-scene className="absolute inset-0 origin-bottom">
        <Scene kind={room.id} className="h-full w-full" />
      </div>
      <div
        className="absolute inset-0 bg-[linear-gradient(90deg,rgba(28,17,8,0.82)_0%,rgba(28,17,8,0.55)_45%,rgba(28,17,8,0)_80%)]"
        aria-hidden="true"
      />
      <div data-copy className="relative flex min-h-[280px] flex-col justify-end gap-5 px-6 py-8 md:px-10 md:py-10">
        <div className="flex items-center gap-4">
          <AgentSeal room={room} size={64} className="agent-float" />
          <div className="flex flex-col gap-1">
            <span className="font-display text-[11px] tracking-[0.22em] text-gilt-soft uppercase">
              {room.agent} · {room.role}
              {room.awake ? '' : ' · still being built'}
            </span>
            <SplitTitle
              text={room.name}
              delay={0.15}
              className="font-display text-[30px] leading-[1.05] tracking-[0.04em] text-paper-white md:text-[42px]"
            />
          </div>
        </div>
        <p data-rise className="max-w-[560px] text-[19px] italic leading-[1.35] text-paper-white/90">
          “{room.greeting}”
        </p>
        {room.links.length > 1 ? (
          <div data-rise className="flex flex-wrap gap-2">
            {room.links.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.to === '/'}
                className={({ isActive }) =>
                  cn(
                    'rounded-[50px] border px-4 py-2 font-display text-[11px] tracking-[0.14em] uppercase transition-colors',
                    isActive
                      ? 'border-gilt bg-gilt text-ink-black'
                      : 'border-paper-white/50 text-paper-white hover:bg-paper-white/15',
                  )
                }
              >
                {link.label}
              </NavLink>
            ))}
          </div>
        ) : null}
      </div>
    </section>
  );
}
