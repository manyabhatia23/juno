// Motion for the whole world: weighted smooth scrolling (Lenis) driving GSAP
// ScrollTrigger, plus the small set of scroll effects the pages reuse. Every
// effect is skipped when the visitor asks for reduced motion.

import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import Lenis from 'lenis';
import { cn } from '../lib/cn';

gsap.registerPlugin(ScrollTrigger);

export { gsap, ScrollTrigger };

/** The media query every effect is gated on. */
export const MOTION_OK = '(prefers-reduced-motion: no-preference)';

let lenis: Lenis | null = null;

/** Current scroll velocity (pixels per frame, signed); 0 without smooth scroll. */
export function scrollVelocity(): number {
  return lenis?.velocity ?? 0;
}

/**
 * Turn on smooth scrolling for the app. Call once at the root. Also returns
 * to the top on every route change and keeps ScrollTrigger measured as
 * lazy-loaded content changes the page height.
 */
export function useSmoothScroll(): void {
  const { pathname } = useLocation();

  useEffect(() => {
    if (!window.matchMedia(MOTION_OK).matches) return undefined;
    const instance = new Lenis({ lerp: 0.085, wheelMultiplier: 0.9, anchors: { offset: -90 } });
    lenis = instance;
    instance.on('scroll', ScrollTrigger.update);
    const tick = (time: number) => instance.raf(time * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    // Data arrives after first paint; re-measure triggers when the page grows.
    let pending = 0;
    const observer = new ResizeObserver(() => {
      window.clearTimeout(pending);
      pending = window.setTimeout(() => ScrollTrigger.refresh(), 120);
    });
    observer.observe(document.body);

    return () => {
      observer.disconnect();
      window.clearTimeout(pending);
      gsap.ticker.remove(tick);
      instance.destroy();
      lenis = null;
    };
  }, []);

  useEffect(() => {
    if (lenis) lenis.scrollTo(0, { immediate: true });
    else window.scrollTo(0, 0);
  }, [pathname]);
}

/**
 * Make the direct children of a container rise into place as they scroll into
 * view. ``skip`` leaves the first n children alone (e.g. a banner that is
 * already on screen).
 */
export function useRevealChildren(skip = 0) {
  const ref = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return undefined;
    const mm = gsap.matchMedia();
    mm.add(MOTION_OK, () => {
      const seen = new WeakSet<Element>();
      const attach = () => {
        Array.from(root.children)
          .slice(skip)
          .forEach((el) => {
            if (seen.has(el) || (el as HTMLElement).dataset.noReveal !== undefined) return;
            seen.add(el);
            gsap.from(el, {
              y: 70,
              opacity: 0,
              duration: 1.1,
              ease: 'expo.out',
              scrollTrigger: { trigger: el, start: 'top 88%', once: true },
            });
          });
      };
      attach();
      // Pages render skeletons first; pick up sections that arrive later.
      const watcher = new MutationObserver(attach);
      watcher.observe(root, { childList: true });
      return () => watcher.disconnect();
    });
    return () => mm.revert();
  }, [skip]);
  return ref;
}

interface SplitTitleProps {
  text: string;
  className?: string;
  as?: 'h1' | 'h2';
  /** Animate when scrolled into view instead of straight away. */
  onScroll?: boolean;
  delay?: number;
}

/** A display title whose words slide up out of a mask, one after another. */
export function SplitTitle({ text, className, as: Tag = 'h1', onScroll = false, delay = 0 }: SplitTitleProps) {
  const ref = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const mm = gsap.matchMedia();
    mm.add(MOTION_OK, () => {
      gsap.from(el.querySelectorAll('[data-word]'), {
        yPercent: 115,
        rotate: 4,
        duration: 1.2,
        delay,
        ease: 'expo.out',
        stagger: 0.08,
        scrollTrigger: onScroll ? { trigger: el, start: 'top 85%', once: true } : undefined,
      });
    });
    return () => mm.revert();
  }, [text, onScroll, delay]);
  return (
    <Tag ref={ref} className={className} aria-label={text}>
      {text.split(' ').map((word, i) => (
        <span key={`${word}-${i}`} aria-hidden="true" className="inline-block overflow-hidden pb-[0.08em] align-bottom">
          <span data-word className="inline-block">
            {word}
            {i < text.split(' ').length - 1 ? ' ' : ''}
          </span>
        </span>
      ))}
    </Tag>
  );
}

interface MarqueeProps {
  items: string[];
  className?: string;
  itemClassName?: string;
}

/**
 * An endless strip that drifts on its own and surges with the scroll, turning
 * round when you scroll back up.
 */
export function Marquee({ items, className, itemClassName }: MarqueeProps) {
  const track = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = track.current;
    if (!el || items.length === 0) return undefined;
    if (!window.matchMedia(MOTION_OK).matches) return undefined;
    let x = 0;
    let direction = -1;
    const tick = (_time: number, deltaMs: number) => {
      const velocity = scrollVelocity();
      if (Math.abs(velocity) > 0.5) direction = velocity > 0 ? -1 : 1;
      const speed = 0.04 + Math.min(Math.abs(velocity) * 0.02, 0.9);
      x += direction * speed * deltaMs;
      const half = el.scrollWidth / 2;
      if (half > 0) x = ((x % half) - half) % half;
      el.style.transform = `translate3d(${x}px,0,0)`;
    };
    gsap.ticker.add(tick);
    return () => gsap.ticker.remove(tick);
  }, [items]);
  if (items.length === 0) return null;
  const row = [...items, ...items];
  return (
    <div className={cn('overflow-hidden', className)} aria-label={items.join('. ')}>
      <div ref={track} className="flex w-max will-change-transform" aria-hidden="true">
        {row.map((item, i) => (
          <span key={i} className={cn('flex shrink-0 items-center', itemClassName)}>
            {item}
            <span className="mx-8 text-gilt">✦</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** Wraps content so it drifts slower than the page (depth). */
export function Parallax({ children, speed = 0.2, className }: { children: ReactNode; speed?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const mm = gsap.matchMedia();
    mm.add(MOTION_OK, () => {
      gsap.fromTo(
        el,
        { yPercent: -speed * 50 },
        {
          yPercent: speed * 50,
          ease: 'none',
          scrollTrigger: { trigger: el.parentElement ?? el, start: 'top bottom', end: 'bottom top', scrub: true },
        },
      );
    });
    return () => mm.revert();
  }, [speed]);
  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  );
}

// On wide screens with a mouse, a row of boxes (the rooms, the creators) lines up as a corridor that slides
// sideways while the section is held in place. Phones, tablets and reduced
// motion get the plain grid: sideways scrolling is awkward there.
export function useCorridor(refresh?: unknown, screens = 1) {
  const section = useRef<HTMLElement>(null);
  const track = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = section.current;
    const row = track.current;
    if (!el || !row) return undefined;
    const mm = gsap.matchMedia();
    mm.add(`${MOTION_OK} and (min-width: 1100px) and (pointer: fine)`, () => {
      row.dataset.corridor = '';
      const distance = () => Math.max(0, row.scrollWidth - row.clientWidth);
      gsap.to(row, {
        x: () => -distance(),
        ease: 'none',
        scrollTrigger: {
          trigger: el,
          start: 'top top+=70',
          // Short hold: about one screen of scrolling crosses the corridor.
          end: () => `+=${Math.min(distance(), window.innerHeight * screens)}`,
          pin: true,
          scrub: 0.8,
          invalidateOnRefresh: true,
        },
      });
      return () => {
        delete row.dataset.corridor;
      };
    });
    return () => mm.revert();
  }, [refresh, screens]);
  return { section, track };
}
