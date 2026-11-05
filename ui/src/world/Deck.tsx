// Athena's presentation: the research as full-width 16:9 slides with charts.
// Slide content and every number come from GET /api/deck (counted in code);
// this file only lays them out. Arrow keys and the dots move between slides.

import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight, Download, Maximize2 } from 'lucide-react';
import { cn } from '../lib/cn';
import { FrameworkSlide } from './DeckFrameworks';
import { exportUrls, type ChartSpec, type Deck, type DeckSlide } from '../lib/api';

// Categorical order for multi-series parts of a whole, validated for colour-vision
// deficiency on white. Single-series bars use the (brandable) accent instead.
const SERIES = ['#9a5a14', '#1f6fa0', '#4f8a2e'];

/** Horizontal bars, one series: gold marks, values labelled at the bar end. */
export function BarChart({ spec, max }: { spec: ChartSpec; max?: number }) {
  const top = max ?? Math.max(1, ...spec.data.map((d) => d.value));
  return (
    <figure className="flex flex-col gap-3">
      <figcaption className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
        {spec.title}
      </figcaption>
      <ul className="flex flex-col gap-2.5">
        {spec.data.map((d) => (
          <li key={d.label} className="group grid grid-cols-[minmax(0,38%)_1fr] items-center gap-3" title={`${d.label}: ${d.value}`}>
            <span className="truncate text-right text-[15px] text-graphite">{d.label}</span>
            <span className="flex items-center gap-2">
              <span
                className="h-[16px] rounded-r-[4px] bg-signal-blue transition-opacity group-hover:opacity-80"
                style={{ width: `${Math.max(2, (d.value / top) * 100)}%` }}
              />
              <span className="text-[15px] font-semibold text-ink-black tabular-nums">{d.value}</span>
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

/** Part of a whole as one bar split into labelled shares, with a legend. */
export function ShareBar({ spec }: { spec: ChartSpec }) {
  const total = spec.data.reduce((sum, d) => sum + d.value, 0) || 1;
  return (
    <figure className="flex flex-col gap-3">
      <figcaption className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
        {spec.title}
      </figcaption>
      <div className="flex h-10 w-full gap-[2px] overflow-hidden rounded-[6px]">
        {spec.data.map((d, i) => (
          <span
            key={d.label}
            title={`${d.label}: ${d.value} of ${total}`}
            className="h-full transition-[filter] hover:brightness-125"
            style={{ width: `${(d.value / total) * 100}%`, background: SERIES[i % SERIES.length] }}
          />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-5 gap-y-1">
        {spec.data.map((d, i) => (
          <li key={d.label} className="flex items-center gap-2 text-[15px] text-graphite">
            <span className="h-3 w-3 rounded-[3px]" style={{ background: SERIES[i % SERIES.length] }} />
            {d.label}
            <span className="font-semibold text-ink-black tabular-nums">
              {d.value} ({Math.round((d.value / total) * 100)}%)
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ol className="flex flex-col gap-5">
      {items.map((item, i) => (
        <li key={item} className="grid grid-cols-[48px_1fr] items-baseline gap-4">
          <span className="text-[15px] font-semibold text-signal-blue tabular-nums">{String(i + 1).padStart(2, '0')}</span>
          <span className="text-[20px] leading-[1.4] tracking-[-0.01em] text-ink-black md:text-[22px]">{item}</span>
        </li>
      ))}
    </ol>
  );
}

interface Segment {
  name: string;
  description: string;
  need: string;
  personas: number;
}

interface Source {
  title: string;
  domain: string;
  tier: string;
  url: string | null;
}

function SlideBody({ slide }: { slide: DeckSlide }): ReactNode {
  switch (slide.kind) {
    case 'bullets':
      return <Bullets items={(slide.items ?? []) as string[]} />;
    case 'chart':
      return (
        <div className="flex flex-col gap-8">
          <div className="grid grid-cols-1 gap-10 md:grid-cols-2">
            {(slide.charts ?? []).map((spec) => (
              <BarChart key={spec.title} spec={spec} />
            ))}
          </div>
          {slide.caption ? <p className="text-[17px] italic text-smoke">{slide.caption}</p> : null}
        </div>
      );
    case 'segments': {
      const items = (slide.items ?? []) as Segment[];
      return (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          {items.map((s) => (
            <div key={s.name} className="flex flex-col gap-3 rounded-[12px] bg-ash-mist p-5">
              <span className="text-[32px] leading-none font-semibold tracking-[-0.02em] text-signal-blue tabular-nums">{s.personas}</span>
              <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">personas</span>
              <h3 className="font-display text-[20px] leading-[1.2] text-ink-black">{s.name}</h3>
              <p className="text-[14px] leading-[1.5] text-graphite">{s.description}</p>
              <p className="mt-auto text-[15px] italic text-smoke">{s.need}</p>
            </div>
          ))}
        </div>
      );
    }
    case 'swot': {
      const q = slide.quadrants ?? {};
      return (
        <div className="grid grid-cols-1 gap-px overflow-hidden rounded-[12px] bg-gilt md:grid-cols-2">
          {['strengths', 'weaknesses', 'opportunities', 'threats'].map((name) => (
            <div key={name} className="flex flex-col gap-3 bg-paper-white p-5">
              <h3 className="text-[12px] font-semibold tracking-[0.06em] text-signal-blue uppercase">{name}</h3>
              <ul className="flex list-disc flex-col gap-1.5 pl-5 text-[14px] leading-[1.45] text-graphite marker:text-smoke">
                {(q[name] ?? []).slice(0, 3).map((item) => (
                  <li key={item} className="line-clamp-2">
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      );
    }
    case 'pestle':
      return (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {(slide.factors ?? []).map((f) => (
            <div key={f.name} className="flex flex-col gap-2 rounded-[12px] bg-ash-mist p-5">
              <h3 className="text-[12px] font-semibold tracking-[0.06em] text-signal-blue uppercase">{f.name}</h3>
              {f.items.length ? (
                f.items.map((item) => (
                  <p key={item} className="text-[14px] leading-[1.5] text-graphite">{item}</p>
                ))
              ) : (
                <p className="text-[16px] italic text-smoke">Nothing found in the sources.</p>
              )}
            </div>
          ))}
        </div>
      );
    case 'voices':
      return (
        <div className="grid grid-cols-1 gap-10 md:grid-cols-[1fr_1.3fr]">
          {slide.chart ? <ShareBar spec={slide.chart} /> : <span />}
          <div className="flex flex-col gap-5">
            {(slide.quotes ?? []).map((quote) => (
              <blockquote key={quote} className="border-l-2 border-signal-blue pl-5 text-[22px] italic leading-[1.35] text-ink-black">
                “{quote}”
              </blockquote>
            ))}
          </div>
        </div>
      );
    case 'abtest':
      return (
        <div className="flex flex-col gap-6">
          {slide.chart ? <BarChart spec={slide.chart} max={5} /> : null}
          {slide.caption ? <p className="text-[17px] italic text-smoke">{slide.caption}</p> : null}
        </div>
      );
    case 'sources': {
      const items = (slide.items ?? []) as Source[];
      return (
        <ul className="grid grid-cols-1 gap-x-8 gap-y-2 md:grid-cols-2">
          {items.map((s) => (
            <li key={`${s.title}-${s.domain}`} className="flex flex-col border-b border-gilt pb-2">
              {s.url ? (
                <a href={s.url} target="_blank" rel="noreferrer" className="text-[14px] font-medium text-ink-black hover:text-signal-blue">
                  {s.title}
                </a>
              ) : (
                <span className="text-[14px] font-medium text-ink-black">{s.title}</span>
              )}
              <span className="text-[13px] text-smoke">
                {s.domain} · {s.tier}
              </span>
            </li>
          ))}
        </ul>
      );
    }
    default:
      return <FrameworkSlide slide={slide} />;
  }
}

function TitleSlide({ slide }: { slide: DeckSlide }) {
  return (
    <div className="relative flex h-full flex-col justify-between bg-ink-black p-8 text-paper-white md:p-14">
      {/* The company's own colour, read from its website, marks the cover. */}
      <span
        className="absolute top-0 left-0 h-full w-2"
        style={{ background: 'var(--color-brand, var(--color-signal-blue))' }}
        aria-hidden="true"
      />
      <span className="text-[12px] font-medium tracking-[0.06em] text-paper-white/60 uppercase">Market research · prepared by Athena</span>
      <div className="flex flex-col gap-3">
        <h2 className="font-display text-[48px] leading-none text-paper-white md:text-[76px]">{slide.title}</h2>
        <p className="text-[22px] italic text-paper-white/70">{slide.subtitle}</p>
      </div>
      <div className="flex flex-wrap gap-10">
        {(slide.facts ?? []).map((f) => (
          <div key={f.label} className="flex flex-col">
            <span className="text-[40px] leading-none font-semibold tracking-[-0.02em] text-paper-white tabular-nums">{f.value}</span>
            <span className="mt-1 text-[13px] text-paper-white/60">{f.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function Slide({ slide, company, total }: { slide: DeckSlide; company: string; total: number }) {
  if (slide.kind === 'title') return <TitleSlide slide={slide} />;
  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto bg-paper-white p-6 md:p-12">
      <div className="flex items-baseline justify-between gap-4">
        <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">{company}</span>
        <span className="text-[13px] text-smoke tabular-nums">
          {slide.number} / {total}
        </span>
      </div>
      <h2 className="font-display text-[30px] leading-[1.15] text-ink-black md:text-[38px]">
        {slide.title}
      </h2>
      <div className="gilt-rule w-10" aria-hidden="true" />
      <div className="flex-1">
        <SlideBody slide={slide} />
      </div>
      {slide.note ? <p className="text-[14px] italic text-smoke">{slide.note}</p> : null}
    </div>
  );
}

/** The presentation: one slide at a time, with keyboard and dot navigation. */
export function DeckViewer({ deck }: { deck: Deck }) {
  const [index, setIndex] = useState(0);
  const total = deck.slides.length;
  const go = useCallback((next: number) => setIndex(Math.min(total - 1, Math.max(0, next))), [total]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return;
      if (event.key === 'ArrowRight' || event.key === 'PageDown') go(index + 1);
      if (event.key === 'ArrowLeft' || event.key === 'PageUp') go(index - 1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [go, index]);

  const slide = deck.slides[index];
  if (!slide) return null;
  return (
    <section className="flex flex-col gap-4" aria-roledescription="presentation" aria-label={`${deck.company} research`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {deck.slides.map((s, i) => (
            <button
              key={s.number}
              type="button"
              onClick={() => go(i)}
              aria-label={`Slide ${s.number}: ${s.title}`}
              aria-current={i === index ? 'step' : undefined}
              className={cn(
                'rounded-full px-3 py-1 text-[13px] transition-colors',
                i === index ? 'bg-ink-black text-paper-white' : 'bg-paper-white text-graphite shadow-hairline hover:text-ink-black',
              )}
            >
              {s.kind === 'title' ? 'Cover' : s.title}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => document.getElementById('deck-stage')?.requestFullscreen?.()}
            className="inline-flex items-center gap-2 rounded-[9px] bg-paper-white px-3.5 py-2 text-[13px] font-medium text-ink-black shadow-hairline hover:bg-ash-mist"
          >
            <Maximize2 size={13} aria-hidden="true" /> Present
          </button>
          <a
            href={exportUrls.deck}
            className="inline-flex items-center gap-2 rounded-[9px] bg-ink-black px-3.5 py-2 text-[13px] font-medium text-paper-white shadow-button hover:bg-signal-blue"
          >
            <Download size={13} aria-hidden="true" /> PowerPoint
          </a>
        </div>
      </div>

      <div id="deck-stage" className="force-light brand-scope relative overflow-hidden rounded-[16px] bg-paper-white shadow-glow">
        <div key={slide.number} className="room-enter aspect-auto md:aspect-video">
          <Slide slide={slide} company={deck.company ?? ''} total={total} />
        </div>
        <button
          type="button"
          onClick={() => go(index - 1)}
          disabled={index === 0}
          aria-label="Previous slide"
          className="absolute top-1/2 left-3 -translate-y-1/2 rounded-full bg-paper-white/85 p-2 shadow-hairline disabled:opacity-0"
        >
          <ChevronLeft size={22} />
        </button>
        <button
          type="button"
          onClick={() => go(index + 1)}
          disabled={index === total - 1}
          aria-label="Next slide"
          className="absolute top-1/2 right-3 -translate-y-1/2 rounded-full bg-paper-white/85 p-2 shadow-hairline disabled:opacity-0"
        >
          <ChevronRight size={22} />
        </button>
      </div>
      <p className="text-center text-[14px] italic text-smoke">Use the arrow keys to move through the slides.</p>
    </section>
  );
}
