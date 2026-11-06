// Fit content to its box without cutting anything: the content is laid out at
// a width of box/scale and scaled by `scale`, and the largest scale whose
// height still fits is found by binary search before the browser paints. Slides
// are a fixed 1280×720 canvas, so this settles once per slide; no "…", no
// clipped words, and short content can grow to fill the page (max > 1).

import { useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { cn } from '../lib/cn';

export function FitArea({
  children,
  className,
  min = 0.5,
  max = 1,
  watch,
}: {
  children: ReactNode;
  className?: string;
  /** Smallest scale allowed (text never goes below this share of its size). */
  min?: number;
  /** Largest scale: above 1 lets sparse content grow to fill the box. */
  max?: number;
  /** Anything that changes the content (e.g. the slide number), to refit. */
  watch?: unknown;
}) {
  const outer = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState<{ scale: number; width: number } | null>(null);

  useLayoutEffect(() => {
    const box = outer.current;
    const content = inner.current;
    if (!box || !content) return undefined;
    const measure = () => {
      const width = box.clientWidth;
      const height = box.clientHeight;
      if (!width || !height) return;
      // Height of the content when laid out for a given scale.
      const heightAt = (scale: number) => {
        content.style.width = `${width / scale}px`;
        return content.scrollHeight * scale;
      };
      let lo = min;
      let hi = max;
      if (heightAt(max) <= height) {
        lo = max;
      } else {
        for (let step = 0; step < 9; step += 1) {
          const mid = (lo + hi) / 2;
          if (heightAt(mid) <= height) lo = mid;
          else hi = mid;
        }
      }
      content.style.width = `${width / lo}px`;
      setFit((prev) => (prev && Math.abs(prev.scale - lo) < 0.001 && prev.width === width ? prev : { scale: lo, width }));
    };
    measure();
    // Web fonts can change line breaks after the first layout.
    let cancelled = false;
    document.fonts?.ready.then(() => {
      if (!cancelled) measure();
    });
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    return () => {
      cancelled = true;
      observer.disconnect();
    };
  }, [min, max, watch]);

  return (
    <div ref={outer} className={cn('relative min-h-0 overflow-hidden', className)}>
      <div
        ref={inner}
        className="absolute top-0 left-0"
        style={{
          width: fit ? fit.width / fit.scale : '100%',
          transform: fit ? `scale(${fit.scale})` : undefined,
          transformOrigin: 'top left',
          visibility: fit ? 'visible' : 'hidden',
        }}
      >
        {children}
      </div>
    </div>
  );
}
