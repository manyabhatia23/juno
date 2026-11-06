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
    <section ref={ref} className="relative overflow-hidden rounded-[18px] shadow-glow">
      <div data-scene className="absolute inset-0 origin-bottom [filter:saturate(0.55)_contrast(0.95)]">
        <Scene kind={room.id} className="h-full w-full" />
      </div>
      <div
        className="absolute inset-0 bg-[linear-gradient(90deg,rgba(22,21,19,0.78)_0%,rgba(22,21,19,0.5)_45%,rgba(22,21,19,0.08)_85%)]"
        aria-hidden="true"
      />
      <div data-copy className="relative flex min-h-[210px] flex-col justify-end gap-3.5 px-6 py-6 md:px-9 md:py-7">
        <div className="flex items-center gap-3.5">
          <AgentSeal room={room} size={44} inverse />
          <div className="flex flex-col gap-1">
            <span className="text-[12px] font-medium tracking-[0.02em] text-white/70">
              {room.id === 'agora' ? 'The Agora' : room.agent} · {room.label}
              {room.awake ? '' : ' · still being built'}
            </span>
            <SplitTitle
              text={room.name}
              delay={0.15}
              className="font-display text-[28px] leading-[1.1] text-white md:text-[36px]"
            />
          </div>
        </div>
        <p data-rise className="max-w-[560px] text-[17px] italic leading-[1.4] text-white/85">
          “{room.greeting}”
        </p>
        {room.links.length > 1 ? (
          <div data-rise className="flex flex-nowrap gap-2 overflow-x-auto [scrollbar-width:none]">
            {room.links.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.to === '/'}
                className={({ isActive }) =>
                  cn(
                    'shrink-0 whitespace-nowrap rounded-[9px] px-3 py-1.5 text-[13px] font-medium transition-colors',
                    isActive
                      ? 'bg-paper-white text-ink-black'
                      : 'bg-paper-white/10 text-white hover:bg-paper-white/20',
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
