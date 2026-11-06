// Athena's presentation: the research as full-width 16:9 slides with charts.
// Slide content and every number come from GET /api/deck (counted in code);
// this file only lays them out. Arrow keys and the dots move between slides.

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight, Download, Loader2, Maximize2 } from 'lucide-react';
import { cn } from '../lib/cn';
import { useNavigate } from 'react-router-dom';
import { useBrand } from '../lib/queries';
import { useBrandOff } from './BrandTheme';
import { CatalogBody, PeopleBody, StorySlide, type StoryData } from './StorySlide';
import { FrameworkSlide } from './DeckFrameworks';
import { FitArea } from './FitArea';
import { api, exportUrls, type ChartSpec, type Deck, type DeckSlide, type WebImage } from '../lib/api';

/** Near-black or white, whichever reads better on a colour. */
function inkOn(hex: string): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return '#ffffff';
  const n = parseInt(m[1], 16);
  const lum = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  return lum > 0.6 ? '#14171f' : '#ffffff';
}

/**
 * The company's colours for the slides only: --brand-fill (its main colour,
 * from its logo, for the cover and marks), --brand-2 (its second logo colour,
 * e.g. McDonald's yellow beside its red), --color-brand (darkened until text
 * is readable on white) and --brand-ink (text on the fill). The rest of the
 * app keeps navy.
 */
export function useDeckColours(): CSSProperties {
  const brand = useBrand().data;
  const off = useBrandOff();
  const fill = off ? null : brand?.accent;
  const text = off ? null : brand?.accent_text;
  if (!fill) return {};
  const second = brand?.accent2 ?? null;
  return {
    ['--brand-fill' as string]: fill,
    // A one-colour brand (Coca-Cola red) has no second colour; marks fall back.
    ...(second ? { ['--brand-2' as string]: second } : {}),
    ['--color-brand' as string]: text ?? fill,
    ['--brand-ink' as string]: inkOn(fill),
  };
}

function Credit({ image, className }: { image: WebImage; className?: string }) {
  const by = [image.creator, image.license].filter(Boolean).join(' · ');
  return (
    <a
      href={image.source_url}
      target="_blank"
      rel="noreferrer"
      className={cn('block text-[11px] hover:underline', className)}
      title={image.title || image.source_url}
    >
      {by ? `Photo: ${by}` : `Picture: ${new URL(image.source_url).hostname.replace(/^www\./, '')}`}
    </a>
  );
}

// Categorical order for multi-series parts of a whole, validated for colour-vision
// deficiency on white. Single-series bars use the (brandable) accent instead.
const SERIES = ['#9a5a14', '#1f6fa0', '#4f8a2e'];

/** Horizontal bars, one series: gold marks, values labelled at the bar end. */
export function BarChart({ spec, max }: { spec: ChartSpec; max?: number }) {
  const top = max ?? Math.max(1, ...spec.data.map((d) => d.value));
  return (
    <figure className="flex flex-col gap-3">
      <figcaption className="text-[13px] font-semibold tracking-[0.06em] text-smoke uppercase">
        {spec.title}
      </figcaption>
      <ul className="flex flex-col gap-3">
        {spec.data.map((d) => (
          <li key={d.label} className="group grid grid-cols-[minmax(0,38%)_1fr] items-center gap-3" title={`${d.label}: ${d.value}`}>
            <span className="text-right text-[16px] leading-[1.3] text-graphite">{d.label}</span>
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
          <span className="text-[22px] leading-[1.4] tracking-[-0.01em] text-ink-black">{item}</span>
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

interface Opportunity {
  route: string;
  title: string;
  why: string;
  risk: string;
  level: string;
}

function RiskPill({ level }: { level: string }) {
  const tone = level.toLowerCase().startsWith('high')
    ? 'bg-[#f6e3e0] text-[#8a2a1c]'
    : level.toLowerCase().startsWith('low')
      ? 'bg-[#e3efe2] text-[#2f5d2b]'
      : 'bg-[#f5ecd6] text-[#7a5a12]';
  return <span className={cn('rounded-full px-2.5 py-0.5 text-[11px] font-semibold', tone)}>Risk: {level.toLowerCase()}</span>;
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
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-2 gap-10">
            {(slide.charts ?? []).map((spec) => (
              <BarChart key={spec.title} spec={spec} />
            ))}
            {slide.top_sources?.length ? (
              <div className="flex flex-col gap-3">
                <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">Main sources used</span>
                <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-[15px] text-graphite marker:text-smoke">
                  {slide.top_sources.map((s) => (
                    <li key={s.label}>
                      {s.url ? (
                        <a href={s.url} target="_blank" rel="noreferrer" className="underline decoration-ink-black/25 underline-offset-2 hover:text-ink-black">
                          {s.label}
                        </a>
                      ) : (
                        s.label
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            ) : null}
          </div>
          {slide.caption ? <p className="text-[16px] italic text-smoke">{slide.caption}</p> : null}
        </div>
      );
    case 'segments': {
      const items = (slide.items ?? []) as Segment[];
      return (
        <div className="grid grid-cols-3 gap-5">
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
        <div className="grid grid-cols-2 gap-5">
          {['strengths', 'weaknesses', 'opportunities', 'threats'].map((name) => (
            <div key={name} className="flex flex-col gap-3 rounded-[18px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-7 py-6">
              <h3 className="text-[22px] font-bold text-ink-black capitalize">{name}</h3>
              <ul className="flex list-disc flex-col gap-2 pl-5 text-[17px] leading-[1.45] text-graphite marker:text-[var(--brand-fill,#1d3f6e)]">
                {(q[name] ?? []).slice(0, 3).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      );
    }
    case 'pestle':
      return (
        <div className="grid grid-cols-3 gap-5">
          {(slide.factors ?? []).filter((f) => f.items.length).map((f) => (
            <div key={f.name} className="flex flex-col gap-2.5 rounded-[18px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-6 py-5">
              <h3 className="text-[21px] font-bold text-ink-black">{f.name}</h3>
              {f.items.map((item) => (
                <p key={item} className="text-[16px] leading-[1.45] text-graphite">{item}</p>
              ))}
            </div>
          ))}
        </div>
      );
    case 'voices':
      return (
        <div className="grid grid-cols-[1fr_1.3fr] gap-10">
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
    case 'headline':
      return (
        <div className="flex h-full flex-col gap-8">
          <Bullets items={(slide.items ?? []) as string[]} />
          {slide.callout ? (
            <p className="mt-auto rounded-[12px] border-l-4 border-[var(--brand-fill,#1d3f6e)] bg-ash-mist px-6 py-5 text-[24px] leading-[1.35] font-semibold text-ink-black">
              {slide.callout}
            </p>
          ) : null}
        </div>
      );
    case 'moments': {
      const items = (slide.items ?? []) as { name: string; date: string; days_away: number }[];
      return (
        <div className="flex flex-col gap-5">
          <div className="grid gap-5" style={{ gridTemplateColumns: `repeat(${Math.min(items.length, 3)}, minmax(0, 1fr))` }}>
            {items.map((m) => (
              <div key={m.name} className="flex flex-col gap-1 rounded-[18px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-6 py-5">
                <span className="text-[44px] leading-none font-bold tabular-nums" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
                  {m.days_away}
                  <span className="ml-1.5 text-[17px] font-medium text-graphite">{m.days_away === 1 ? 'day' : 'days'}</span>
                </span>
                <span className="text-[22px] font-bold text-ink-black">{m.name}</span>
                <span className="text-[16px] text-graphite">
                  {new Date(`${m.date}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}
                </span>
              </div>
            ))}
          </div>
          <p className="text-[15px] text-smoke">{slide.market ? `Dates for ${slide.market}.` : 'US dates. Pick a market to change them.'} Worked out from the calendar.</p>
        </div>
      );
    }
    case 'portfolio':
      return <CatalogBody slide={slide} />;
    case 'people':
      return <PeopleBody slide={slide} />;
    case 'opportunities': {
      // Three to a slide, so each card can be read from the back of the room.
      const items = ((slide.items ?? []) as Opportunity[]).slice(0, 3);
      return (
        <ul className="grid grid-cols-3 gap-5">
          {items.map((o) => (
            <li key={o.title} className="flex flex-col gap-2.5 rounded-[12px] border border-ink-black/10 bg-paper-white p-5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold tracking-[0.06em] text-signal-blue uppercase">{o.route}</span>
                <RiskPill level={o.level} />
              </div>
              <h3 className="text-[21px] leading-[1.25] font-semibold text-ink-black">{o.title}</h3>
              <p className="text-[15px] leading-[1.5] text-graphite">{o.why}</p>
              {o.risk ? (
                <p className="mt-auto border-t border-ink-black/10 pt-2.5 text-[13px] leading-[1.4] text-smoke">
                  <span className="font-semibold text-ink-black">Watch: </span>
                  {o.risk}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      );
    }
    case 'risks': {
      const items = (slide.items ?? []) as { kind: string; text: string }[];
      return (
        <ul className="flex flex-col divide-y divide-ink-black/10 rounded-[12px] border border-ink-black/10 bg-paper-white">
          {items.map((r) => (
            <li key={r.text} className="grid grid-cols-[180px_1fr] gap-6 px-5 py-4">
              <span className="text-[12px] font-semibold tracking-[0.05em] text-signal-blue uppercase">{r.kind}</span>
              <span className="text-[17px] leading-[1.4] text-ink-black">{r.text}</span>
            </li>
          ))}
        </ul>
      );
    }
    case 'moves': {
      const items = (slide.items ?? []) as { title: string; detail: string }[];
      return (
        <ol className="flex flex-col gap-4">
          {items.map((m, i) => (
            <li key={m.title} className="grid grid-cols-[52px_1fr] items-start gap-4">
              <span
                className="flex h-10 w-10 items-center justify-center rounded-full text-[16px] font-semibold tabular-nums"
                style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}
              >
                {i + 1}
              </span>
              <span className="flex flex-col gap-0.5">
                <span className="text-[19px] leading-[1.3] font-semibold text-ink-black">{m.title}</span>
                {m.detail ? <span className="text-[15px] leading-[1.45] text-graphite">{m.detail}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      );
    }
    case 'sources': {
      const items = (slide.items ?? []) as Source[];
      return (
        <ul className="grid grid-cols-2 gap-x-8 gap-y-2">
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

/** The cover: the company's colour and logo, with one of its products from its own website. */
function TitleSlide({ slide }: { slide: DeckSlide }) {
  const image = slide.image ?? null;
  return (
    <div className="relative grid h-full grid-cols-[1.05fr_1fr] overflow-hidden bg-white">
      <div className="sl-panel relative flex flex-col justify-between gap-8 p-16" style={{ background: 'var(--brand-fill, #f3ede0)', color: 'var(--brand-ink, #0f1d33)' }}>
        <span className="text-[14px] font-medium tracking-[0.1em] uppercase opacity-80">Market research · prepared by Athena</span>
        <div className="flex flex-col gap-5">
          <h2 className="sl-rise text-[92px] leading-[0.98] font-bold tracking-[-0.03em]" style={{ color: 'inherit', fontFamily: 'var(--font-brand, inherit)' }}>
            {slide.title}
          </h2>
          <span className="sl-grow h-1.5 w-24 rounded-full" style={{ background: 'var(--brand-2, var(--brand-ink, currentColor))' }} aria-hidden="true" />
          <p className="sl-rise text-[24px] leading-[1.3] opacity-90" style={{ '--i': 2 } as CSSProperties}>{slide.subtitle}</p>
        </div>
        <span />
      </div>
      <figure className="relative flex min-h-0 flex-col items-center justify-center p-12">
        {slide.logo ? (
          <img
            src={slide.logo}
            alt=""
            className={cn('sl-pop object-contain', image ? 'absolute top-10 right-12 h-16 w-auto max-w-[150px]' : 'max-h-[320px] w-[62%]')}
          />
        ) : null}
        {image ? (
          <>
            {/\.png|png-alpha/i.test(image.url) ? (
              <span
                className="sl-pop absolute top-1/2 left-1/2 h-[440px] w-[440px] -translate-x-1/2 -translate-y-1/2 rounded-full"
                style={{ background: 'color-mix(in srgb, var(--brand-2, var(--brand-fill, #1d3f6e)) 22%, white)' }}
                aria-hidden="true"
              />
            ) : null}
            <img src={image.url} alt={image.title ?? ''} className="sl-pop relative max-h-[420px] w-[86%] rounded-[16px] object-contain" />
            <figcaption className="absolute right-12 bottom-6 text-smoke">
              <Credit image={image} />
            </figcaption>
          </>
        ) : null}
      </figure>
    </div>
  );
}

// Framework and appendix slides grow to fill the page when they're sparse.
const FILL: Partial<Record<DeckSlide['kind'], number>> = {
  swot: 1.4,
  pestle: 1.4,
  forces: 1.4,
  matrix: 1.4,
  bullets: 1.35,
  people: 1.2,
  portfolio: 1.3,
  moments: 1.3,
};

function Slide({ slide, company, total, logo }: { slide: DeckSlide; company: string; total: number; logo?: string | null }) {
  if (slide.kind === 'title') return <TitleSlide slide={slide} />;
  if (slide.kind === 'story') return <StorySlide slide={slide as DeckSlide & StoryData} logo={logo} number={slide.number} total={total} />;
  const map = slide.kind === 'scatter';
  return (
    <div className="relative flex h-full flex-col bg-white px-16 pt-12 pb-7">
      {/* The company's colour runs down the edge. */}
      <span className="absolute top-0 left-0 h-full w-1.5" style={{ background: 'var(--brand-fill, #1d3f6e)' }} aria-hidden="true" />
      <div className="flex shrink-0 items-center gap-3">
        {logo ? <img src={logo} alt="" className="h-7 w-auto max-w-[96px] object-contain" /> : null}
        <span className="text-[14px] font-semibold tracking-[0.14em] uppercase" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
          {slide.act || company}
        </span>
      </div>
      <h2 className="sl-rise mt-4 shrink-0 text-[46px] leading-[1.06] font-bold tracking-[-0.03em] text-ink-black" style={{ fontFamily: 'var(--font-brand, inherit)' }}>
        {slide.title}
      </h2>
      {map ? (
        <div className="sl-rise mt-4 min-h-0 flex-1">
          <SlideBody slide={slide} />
        </div>
      ) : (
        <FitArea className="mt-5 flex-1" min={0.45} max={FILL[slide.kind] ?? 1.25} watch={slide.number}>
          <div className="sl-kids pb-1">
            <SlideBody slide={slide} />
          </div>
        </FitArea>
      )}
      <div className="mt-4 flex shrink-0 items-end justify-between gap-4 border-t border-ink-black/10 pt-3">
        {slide.note ? <p className="text-[13px] italic text-smoke">{slide.note}</p> : <span />}
        <span className="shrink-0 text-[13px] text-smoke tabular-nums">
          {company} · {slide.number} / {total}
        </span>
      </div>
    </div>
  );
}

/**
 * Scale the fixed 1280×720 slide to fit the space (and the screen when
 * presenting). Measured before paint, so the slide never shows at full size
 * and then shrinks.
 */
function useFit(): [React.RefObject<HTMLDivElement>, number | null] {
  const ref = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState<number | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const measure = () => {
      const full = document.fullscreenElement === el;
      const width = full ? window.innerWidth : el.clientWidth;
      const height = full ? window.innerHeight : Math.max(200, window.innerHeight - 170);
      const next = Math.min(width / 1280, height / 720);
      setScale((prev) => (prev !== null && Math.abs(prev - next) < 0.0005 ? prev : next));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    window.addEventListener('resize', measure);
    document.addEventListener('fullscreenchange', measure);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', measure);
      document.removeEventListener('fullscreenchange', measure);
    };
  }, []);
  return [ref, scale];
}

/** Research made by an older version can be brought up to date, by choice: it uses credits. */
function UpdateResearch({ company }: { company: string }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = (horizon: string) => {
    setBusy(true);
    api.updateResearch(horizon).then(
      () => navigate('/'),
      (failure: Error) => {
        setBusy(false);
        setError(failure.message);
      },
    );
  };
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[12px] bg-paper-white px-4 py-3 text-[14px] shadow-hairline">
      <span className="min-w-0 flex-1 text-graphite">
        <span className="font-semibold text-ink-black">{company} was researched with an older version.</span> Update it for the full argued
        presentation, Five Forces and the positioning map. It takes a while and uses AI credits.
      </span>
      {error ? <span className="text-signal-blue">{error}</span> : null}
      <button type="button" disabled={busy} onClick={() => run('immediate')} className="rounded-[9px] bg-ink-black px-3.5 py-2 text-[13px] font-medium text-paper-white disabled:opacity-50">
        Update: next 90 days
      </button>
      <button type="button" disabled={busy} onClick={() => run('overarching')} className="rounded-[9px] px-3.5 py-2 text-[13px] font-medium text-ink-black ring-1 ring-ink-black/20 disabled:opacity-50">
        Update: overarching
      </button>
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

  const colours = useDeckColours();
  const [stageRef, scale] = useFit();
  const slide = deck.slides[index];
  if (!slide) return null;
  return (
    <section className="flex flex-col gap-4" aria-roledescription="presentation" aria-label={`${deck.company} research`}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 md:flex-nowrap">
        {/* One line: where you are, a jump list, and a progress strip you can click. */}
        <label className="relative flex w-full min-w-0 items-center gap-2 md:w-auto">
          <span className="text-[13px] text-smoke tabular-nums">
            {index + 1}/{total}
          </span>
          <select
            value={index}
            onChange={(event) => go(Number(event.target.value))}
            aria-label="Go to slide"
            className="min-w-0 flex-1 cursor-pointer truncate rounded-[9px] bg-paper-white py-2 pr-8 pl-3 text-[14px] font-medium text-ink-black shadow-hairline outline-none hover:bg-ash-mist md:max-w-[280px] md:flex-none"
          >
            {deck.slides.map((s, i) => (
              <option key={s.number} value={i}>
                {s.kind === 'title' ? 'Cover' : s.title}
              </option>
            ))}
          </select>
        </label>
        <div className="hidden min-w-0 flex-1 items-center gap-[3px] md:flex" role="presentation">
          {deck.slides.map((s, i) => (
            <button
              key={s.number}
              type="button"
              tabIndex={-1}
              onClick={() => go(i)}
              title={s.kind === 'title' ? 'Cover' : s.title}
              aria-hidden="true"
              className={cn(
                'h-1.5 flex-1 rounded-full transition-colors',
                i === index ? 'bg-ink-black' : i < index ? 'bg-ink-black/40' : 'bg-ink-black/12 hover:bg-ink-black/30',
              )}
            />
          ))}
        </div>
        <div className="ml-auto flex shrink-0 gap-2">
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

      {deck.outdated ? <UpdateResearch company={deck.company ?? 'This company'} /> : null}
      {deck.visuals_ready === false ? (
        <p className="inline-flex items-center gap-2 text-[13px] text-smoke">
          <Loader2 size={13} className="animate-spin" aria-hidden="true" /> Athena is finding pictures of the products and stores…
        </p>
      ) : null}
      <div
        id="deck-stage"
        ref={stageRef}
        style={{ ...colours, aspectRatio: '16 / 9', maxHeight: scale !== null ? 720 * scale : undefined }}
        className="force-light brand-scope relative mx-auto w-full overflow-hidden rounded-[16px] bg-white shadow-glow [&:fullscreen]:max-h-none [&:fullscreen]:rounded-none [&:fullscreen]:bg-black"
      >
        {/* Every slide is drawn at 1280×720 and scaled, so nothing scrolls or reflows. */}
        {scale !== null ? (
          <div
            className="absolute top-1/2 left-1/2 overflow-hidden"
            style={{ width: 1280, height: 720, transform: `translate(-50%, -50%) scale(${scale})`, transformOrigin: 'center' }}
          >
            {/* The fade-in lives on an inner layer so it never fights the scale. */}
            <div key={slide.number} className="slide-enter h-full w-full">
              <Slide slide={slide} company={deck.company ?? ''} total={total} logo={deck.logo} />
            </div>
          </div>
        ) : null}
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
