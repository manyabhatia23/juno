// Athena's storyline slides, laid out the way the client's own decks are: an
// argument for a title, then whatever proves it best. The deck builder picks a
// composition (slide.form) so neighbours never look alike: a colour panel down
// the side, a full-width band of numbers, one giant figure, a dark slide, a
// timeline, and so on. Drawn on the deck's fixed 1280×720 canvas; each body
// auto-fits, so every word shows and nothing is cut off. On screen the pieces
// fade in gently, one after another; PowerPoint is unaffected.

import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Car,
  ChartColumn,
  Coffee,
  Gift,
  Smartphone,
  Store,
  Truck,
  Users,
  UsersRound,
  UtensilsCrossed,
  Wallet,
  type LucideIcon,
} from 'lucide-react';
import type { CSSProperties, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { cn } from '../lib/cn';
import type { ChartSpec, DeckSlide, WebImage } from '../lib/api';
import { FitArea } from './FitArea';
import { PersonaPortrait } from './PersonaPortrait';

export interface StoryStat {
  value: string;
  label: string;
  source?: string | null;
  trend?: 'up' | 'down' | 'flat' | null;
}
export interface StoryCard {
  heading: string;
  body: string;
  tag?: string | null;
  source?: string | null;
}
export interface StoryRow {
  label: string;
  what: string;
  so_what: string;
}
export type StoryLayout =
  | 'hero'
  | 'numbers'
  | 'chart'
  | 'quote'
  | 'statement'
  | 'cards'
  | 'table'
  | 'plan'
  | 'product'
  | 'stats';
export interface StoryData {
  title: string;
  act?: string;
  lede?: string;
  layout?: StoryLayout;
  form?: string;
  stats?: StoryStat[];
  cards?: StoryCard[];
  rows?: StoryRow[];
  callout?: { label: string; text: string } | null;
  picture?: WebImage | null;
  unpictured?: string[];
  source_list?: { id: string; label: string; url: string | null; domain?: string | null }[];
}

/** Staggered entrance: the nth piece of a slide rises in after the one before. */
function rise(i: number): { className: string; style: CSSProperties } {
  return { className: 'sl-rise', style: { '--i': i } as CSSProperties };
}

/** A figure's size in px, as big as it can be without leaving its room. */
function sizeFor(values: string[], room: number, biggest: number): number {
  const longest = Math.max(...values.map((v) => v.length), 1);
  return Math.min(biggest, Math.floor(room / (longest * 0.68)));
}

/** A figure as it was written. */
export function CountUp({ value }: { value: string }) {
  return <>{value}</>;
}

const TREND = { up: ArrowUpRight, down: ArrowDownRight, flat: ArrowRight } as const;
const TINT = 'bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)]';

// Modern line icons in a tinted circle, like the client's Chevron deck.
const ICONS: Record<string, LucideIcon> = {
  app: Smartphone,
  store: Store,
  'drive-thru': Car,
  family: Users,
  meal: UtensilsCrossed,
  coffee: Coffee,
  chart: ChartColumn,
  people: UsersRound,
  delivery: Truck,
  money: Wallet,
};

function Spot({ name }: { name?: string | null }) {
  const Icon = name ? ICONS[name] : undefined;
  if (!Icon) return null;
  return (
    <span
      className="flex h-[92px] w-[92px] shrink-0 items-center justify-center rounded-full"
      style={{ background: 'color-mix(in srgb, var(--brand-fill, #1d3f6e) 10%, white)', color: 'var(--color-brand, #1d3f6e)' }}
      aria-hidden="true"
    >
      <Icon size={44} strokeWidth={1.4} />
    </span>
  );
}

/** Big open figures (no boxes), each with its label underneath. */
function Figures({ stats, size: wanted = 76 }: { stats: StoryStat[]; size?: number }) {
  // All in one row at one size, each inside its share of the slide.
  const size = sizeFor(stats.map((s) => s.value), 1120 / Math.max(stats.length, 1) - 64, wanted);
  return (
    <div className="flex items-stretch">
      {stats.map((s, i) => {
        const Trend = s.trend ? TREND[s.trend] : null;
        return (
          <div key={s.value + s.label} style={{ '--i': i } as CSSProperties} className={cn('sl-rise flex min-w-0 flex-1 flex-col gap-2 px-8', i === 0 ? 'pl-0' : 'border-l border-ink-black/12')}>
            <span
              className="flex items-center gap-2 leading-none font-bold tracking-[-0.03em] tabular-nums"
              style={{ fontSize: size, color: 'var(--color-brand, #1d3f6e)' }}
            >
              <CountUp value={s.value} />
              {Trend ? <Trend size={size * 0.42} strokeWidth={2.4} aria-hidden="true" /> : null}
            </span>
            <span className="text-[18px] leading-[1.35] text-graphite">{s.label}</span>
          </div>
        );
      })}
    </div>
  );
}

const TAG_TONE: Record<string, string> = {
  now: 'bg-[#e3efe2] text-[#2f5d2b]',
  next: 'bg-[#f5ecd6] text-[#7a5a12]',
  later: 'bg-ink-black/8 text-graphite',
  risk: 'bg-[#f6e3e0] text-[#8a2a1c]',
};

function Tag({ tag }: { tag: string }) {
  return (
    <span className={cn('rounded-full px-3 py-1 text-[14px] font-semibold', TAG_TONE[tag.toLowerCase()] ?? TAG_TONE.later)}>{tag}</span>
  );
}

function Cards({ cards, plan = false, columns }: { cards: StoryCard[]; plan?: boolean; columns?: number }) {
  const cols = columns ?? (cards.length === 4 ? 2 : Math.min(cards.length, 3));
  return (
    <div className="grid gap-5" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
      {cards.map((c, i) => (
        <div key={c.heading + i} style={{ '--i': i + 1 } as CSSProperties} className={cn('sl-rise flex min-w-0 flex-col gap-3 rounded-[18px] px-7 py-6', TINT)}>
          {plan || c.tag ? (
            <div className="flex items-center gap-2.5">
              {plan ? (
                <span
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[17px] font-bold"
                  style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}
                >
                  {i + 1}
                </span>
              ) : null}
              {c.tag ? <Tag tag={c.tag} /> : null}
            </div>
          ) : null}
          <h3 className="text-[23px] leading-[1.2] font-bold tracking-[-0.01em] text-ink-black">{c.heading}</h3>
          <p className="text-[18px] leading-[1.45] text-graphite">{c.body}</p>
        </div>
      ))}
    </div>
  );
}

function Rows({ rows }: { rows: StoryRow[] }) {
  return (
    <div className="flex flex-col gap-3">
      {rows.map((r, i) => (
        <div key={r.label} style={{ '--i': i } as CSSProperties} className={cn('sl-rise grid grid-cols-[210px_1fr_1fr] items-center gap-7 rounded-[18px] px-7 py-5', TINT)}>
          <span className="text-[22px] leading-[1.15] font-bold text-ink-black">{r.label}</span>
          <span className="text-[17px] leading-[1.45] text-graphite">{r.what}</span>
          <span className="text-[17px] leading-[1.45] font-medium text-ink-black">{r.so_what}</span>
        </div>
      ))}
    </div>
  );
}

/** A clean labelled bar chart that fills its area; "compare" draws two or three fat bars. */
export function StoryChart({ chart }: { chart: ChartSpec }) {
  const data = chart.data ?? [];
  const values = data.map((d) => d.value);
  const top = Math.max(...values.map(Math.abs), 1);
  const unit = chart.unit ?? '';
  const fmt = (v: number) => (unit === '%' ? `${v}%` : unit.startsWith('$') ? `$${v}${unit.slice(1)}` : `${v}${unit ? ` ${unit}` : ''}`);
  if (chart.type === 'line' && data.length > 1) {
    const W = 760;
    const H = 300;
    const lo = Math.min(0, ...values);
    const span = Math.max(...values) - lo || 1;
    const px = (i: number) => 40 + (i / (data.length - 1)) * (W - 80);
    const py = (v: number) => H - 40 - ((v - lo) / span) * (H - 80);
    return (
      <figure className="flex flex-col gap-2">
        {chart.title ? <figcaption className="text-[16px] font-semibold text-ink-black">{chart.title}</figcaption> : null}
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={chart.title ?? 'Chart'}>
          <line x1="40" y1={H - 40} x2={W - 40} y2={H - 40} stroke="currentColor" className="text-ink-black/25" />
          <polyline
            className="sl-draw"
            pathLength={1}
            points={data.map((d, i) => `${px(i)},${py(d.value)}`).join(' ')}
            fill="none"
            stroke="var(--brand-fill, #1d3f6e)"
            strokeWidth="4"
            strokeLinejoin="round"
          />
          {data.map((d, i) => (
            <g key={d.label}>
              <circle cx={px(i)} cy={py(d.value)} r="7" fill="white" stroke="var(--brand-fill, #1d3f6e)" strokeWidth="3" />
              <text x={px(i)} y={py(d.value) - 16} textAnchor="middle" className="fill-ink-black text-[18px] font-bold">
                {fmt(d.value)}
              </text>
              <text x={px(i)} y={H - 14} textAnchor="middle" className="fill-graphite text-[15px]">
                {d.label}
              </text>
            </g>
          ))}
        </svg>
      </figure>
    );
  }
  const fat = chart.type === 'compare' || data.length <= 3;
  return (
    <figure className="flex flex-col gap-4">
      {chart.title ? <figcaption className="text-[16px] font-semibold text-ink-black">{chart.title}</figcaption> : null}
      <ul className={cn('flex flex-col', fat ? 'gap-6' : 'gap-4')}>
        {data.map((d, i) => (
          <li key={d.label} className="grid grid-cols-[minmax(0,34%)_1fr] items-center gap-5">
            <span className="text-right text-[18px] leading-[1.3] text-graphite">{d.label}</span>
            <span className="flex items-center gap-3">
              <span
                className="sl-grow rounded-r-[8px]"
                style={{
                  ['--i' as string]: i,
                  width: `${Math.max(3, (Math.abs(d.value) / top) * 82)}%`,
                  height: fat ? 44 : 28,
                  background: i === 0 ? 'var(--brand-fill, #1d3f6e)' : 'color-mix(in srgb, var(--brand-fill, #1d3f6e) 45%, white)',
                }}
              />
              <span className="text-[22px] font-bold text-ink-black tabular-nums">{fmt(d.value)}</span>
            </span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

function Callout({ callout }: { callout: { label: string; text: string } }) {
  return (
    <div className="flex items-baseline gap-2.5 rounded-[16px] bg-[color-mix(in_srgb,var(--brand-fill,#1f1a17)_70%,black)] px-7 py-4 text-[19px] leading-[1.45] text-white">
      <span className="shrink-0 font-bold" style={{ color: 'var(--brand-2, #ffffff)' }}>
        {callout.label}:
      </span>
      <span>{callout.text}</span>
    </div>
  );
}

function domainOf(source: { domain?: string | null; url: string | null; label: string }): string {
  if (source.domain) return source.domain;
  try {
    return source.url ? new URL(source.url).hostname.replace(/^www\./, '') : source.label;
  } catch {
    return source.label;
  }
}

/** The slide's body, by layout. Old storylines (layout "stats") render as figures plus cards. */
function Body({ slide }: { slide: DeckSlide & StoryData }) {
  const stats = slide.stats ?? [];
  const cards = slide.cards ?? [];
  const rows = slide.rows ?? [];
  const layout = slide.layout ?? (stats.length ? 'stats' : 'cards');
  const supporting = rows.length ? <Rows rows={rows} /> : cards.length ? <Cards cards={cards} plan={layout === 'plan'} /> : null;
  switch (layout) {
    case 'hero': {
      const [hero, ...rest] = stats;
      return (
        <div className="grid grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] items-center gap-14">
          {hero ? (
            <div className="flex flex-col gap-4">
              <span className="leading-[0.9] font-bold tracking-[-0.04em] tabular-nums" style={{ fontSize: sizeFor([hero.value], 470, 168), color: 'var(--color-brand, #1d3f6e)' }}>
                <CountUp value={hero.value} />
              </span>
              <span className="text-[24px] leading-[1.3] font-semibold text-ink-black">{hero.label}</span>
            </div>
          ) : (
            <span />
          )}
          <div className="flex flex-col gap-5">
            {rest.length ? <Figures stats={rest} size={52} /> : null}
            {rows.length ? <Rows rows={rows} /> : cards.length ? <Cards cards={cards} columns={1} /> : null}
          </div>
        </div>
      );
    }
    case 'numbers':
    case 'stats':
      return (
        <div className="flex flex-col gap-10">
          {stats.length ? <Figures stats={stats.slice(0, 3)} size={stats.length === 1 ? 120 : 88} /> : null}
          {supporting}
        </div>
      );
    case 'chart':
      return slide.chart ? (
        <div className={cn('grid items-center gap-12', cards.length ? 'grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]' : 'grid-cols-1')}>
          <StoryChart chart={slide.chart} />
          {cards.length ? <Cards cards={cards} columns={1} /> : null}
        </div>
      ) : (
        <div className="flex flex-col gap-10">
          {stats.length ? <Figures stats={stats} /> : null}
          {supporting}
        </div>
      );
    case 'quote':
      return (
        <div className="grid grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] items-center gap-12">
          <blockquote className="flex flex-col gap-5">
            <span className="font-display text-[120px] leading-[0.6]" style={{ color: 'var(--brand-fill, #1d3f6e)' }} aria-hidden="true">
              “
            </span>
            <p className="font-display text-[40px] leading-[1.25] text-ink-black italic">{slide.quote?.text ?? slide.lede}</p>
            {slide.quote?.who ? <footer className="text-[19px] text-graphite">{slide.quote.who}</footer> : null}
          </blockquote>
          <div className="flex flex-col gap-6">
            {stats.length ? <Figures stats={stats.slice(0, 1)} size={72} /> : null}
            {cards.length ? <Cards cards={cards.slice(0, 2)} columns={1} /> : null}
          </div>
        </div>
      );
    case 'product': {
      const pictured = (slide.products ?? []).slice(0, 4);
      const named = (slide.unpictured ?? []).slice(0, Math.max(0, 4 - pictured.length));
      return (
        <div className="flex flex-col gap-6">
          <ul className="grid gap-6" style={{ gridTemplateColumns: `repeat(${Math.max(pictured.length + named.length, 2)}, minmax(0, 1fr))` }}>
            {pictured.map((p) => (
              <li key={p.name} className="flex min-w-0 flex-col gap-3">
                <a href={p.source_url} target="_blank" rel="noreferrer" className="sl-pop flex h-[230px] items-center justify-center overflow-hidden rounded-[18px] bg-white p-4 ring-1 ring-ink-black/8">
                  {p.image ? <img src={p.image} alt={p.name} className="max-h-full max-w-full object-contain" /> : null}
                </a>
                <span className="flex flex-col gap-0.5">
                  <span className="text-[20px] font-bold text-ink-black">{p.name}</span>
                  {p.photo_of ? <span className="text-[14px] text-smoke">Photo shows {p.photo_of}, the closest on its site</span> : null}
                </span>
              </li>
            ))}
            {named.map((name) => (
              <li key={name} className="flex min-w-0 flex-col gap-3">
                <span className={cn('flex h-[230px] items-center justify-center rounded-[18px]', TINT)} style={{ color: 'var(--color-brand, #1d3f6e)' }} aria-hidden="true">
                  <Gift size={56} strokeWidth={1.3} />
                </span>
                <span className="text-[20px] font-bold text-ink-black">{name}</span>
              </li>
            ))}
          </ul>
          {supporting}
        </div>
      );
    }
    case 'statement':
      return <div className="flex flex-col gap-8">{supporting}</div>;
    case 'plan':
      return (
        <div className="flex flex-col gap-8">
          {stats.length ? <Figures stats={stats.slice(0, 3)} size={56} /> : null}
          {cards.length ? <Cards cards={cards} plan columns={Math.min(cards.length, 4)} /> : rows.length ? <Rows rows={rows} /> : null}
        </div>
      );
    default:
      return (
        <div className="flex flex-col gap-8">
          {stats.length ? <Figures stats={stats.slice(0, 3)} size={56} /> : null}
          {supporting}
        </div>
      );
  }
}

type Tone = 'light' | 'dark';

function Sources({ slide, number, total, tone = 'light', className }: { slide: StoryData; number: number; total: number; tone?: Tone; className?: string }) {
  const domains = [...new Map((slide.source_list ?? []).map((s) => [domainOf(s), s])).entries()];
  return (
    <div
      className={cn(
        'flex shrink-0 items-end justify-between gap-6 border-t pt-3 text-[13px]',
        tone === 'dark' ? 'border-white/15 text-white/60' : 'border-ink-black/10 text-smoke',
        className,
      )}
    >
      <span className="min-w-0">
        {domains.length ? 'Sources: ' : ''}
        {domains.map(([domain, s], i) => (
          <span key={domain}>
            {i ? ' · ' : ''}
            {s.url ? (
              <a href={s.url} target="_blank" rel="noreferrer" title={s.label} className="underline decoration-current/30 underline-offset-2 hover:opacity-80">
                {domain}
              </a>
            ) : (
              domain
            )}
          </span>
        ))}
      </span>
      <span className="shrink-0 tabular-nums">
        {number} / {total}
      </span>
    </div>
  );
}

function Eyebrow({ act, logo, tone = 'light' }: { act?: string; logo?: string | null; tone?: Tone | 'fill' }) {
  return (
    <div className="flex shrink-0 items-center gap-3">
      {logo ? (
        <span className={cn('flex items-center', tone !== 'light' && 'rounded-[8px] bg-white px-2 py-1')}>
          <img src={logo} alt="" className="h-7 w-auto max-w-[96px] object-contain" />
        </span>
      ) : null}
      {act ? (
        <span
          className="text-[14px] font-semibold tracking-[0.14em] uppercase"
          style={{ color: tone === 'light' ? 'var(--color-brand, #1d3f6e)' : tone === 'dark' ? 'var(--brand-2, #ffffff)' : 'inherit' }}
        >
          {act}
        </span>
      ) : null}
    </div>
  );
}

function Title({ text, size = 50, color }: { text: string; size?: number; color?: string }) {
  return (
    <h2 {...rise(0)} className="sl-rise leading-[1.04] font-bold tracking-[-0.03em]" style={{ ...rise(0).style, fontSize: size, color: color ?? 'var(--color-ink-black)', fontFamily: 'var(--font-brand, inherit)' }}>
      {text}
    </h2>
  );
}

/** A takeaway; each composition wears it differently so it never reads as a repeated band. */
function Takeaway({ callout, look = 'bar', order = 5 }: { callout?: { label: string; text: string } | null; look?: 'bar' | 'rule' | 'tint' | 'glow'; order?: number }) {
  if (!callout?.text) return null;
  const { className, style } = rise(order);
  if (look === 'bar') {
    return (
      <div className={className} style={style}>
        <Callout callout={callout} />
      </div>
    );
  }
  if (look === 'glow') {
    return (
      <p className={cn(className, 'text-[22px] leading-[1.4] font-medium text-white')} style={style}>
        <span className="font-bold" style={{ color: 'var(--brand-2, #ffffff)' }}>{callout.label}: </span>
        {callout.text}
      </p>
    );
  }
  if (look === 'tint') {
    return (
      <p className={cn(className, 'rounded-[14px] px-6 py-4 text-[19px] leading-[1.4] text-ink-black', TINT)} style={style}>
        <span className="font-bold" style={{ color: 'var(--color-brand, #1d3f6e)' }}>{callout.label}: </span>
        {callout.text}
      </p>
    );
  }
  return (
    <p className={cn(className, 'border-l-[5px] pl-5 text-[20px] leading-[1.4] text-ink-black')} style={{ ...style, borderColor: 'var(--brand-2, var(--brand-fill, #1d3f6e))' }}>
      <span className="font-bold">{callout.label}: </span>
      {callout.text}
    </p>
  );
}

/** Cards with no boxes: a heading and a line, split by hairlines. */
function PlainList({ cards, start = 1, tone = 'light' }: { cards: StoryCard[]; start?: number; tone?: Tone }) {
  return (
    <ul className={cn('flex flex-col divide-y', tone === 'dark' ? 'divide-white/15' : 'divide-ink-black/10')}>
      {cards.map((c, i) => (
        <li key={c.heading + i} {...rise(start + i)} className="sl-rise flex flex-col gap-1.5 py-4 first:pt-0 last:pb-0">
          <h3 className={cn('text-[23px] leading-[1.2] font-bold', tone === 'dark' ? 'text-white' : 'text-ink-black')}>{c.heading}</h3>
          {c.body ? <p className={cn('text-[18px] leading-[1.45]', tone === 'dark' ? 'text-white/75' : 'text-graphite')}>{c.body}</p> : null}
        </li>
      ))}
    </ul>
  );
}

/** A full-height colour panel holding the argument; the proof sits beside it. */
function PanelForm({ slide, logo, number, total, children }: { slide: DeckSlide & StoryData; logo?: string | null; number: number; total: number; children: ReactNode }) {
  const stats = slide.stats ?? [];
  return (
    <div className="grid h-full grid-cols-[500px_minmax(0,1fr)] bg-white">
      <div className="sl-panel flex min-h-0 flex-col gap-5 px-12 py-11" style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}>
        <Eyebrow act={slide.act} logo={logo} tone="fill" />
        <Title text={slide.title} size={46} color="inherit" />
        {slide.lede ? <p {...rise(1)} className="sl-rise text-[20px] leading-[1.4] opacity-90">{slide.lede}</p> : null}
        {stats.length ? (
          <div className="mt-auto flex flex-col gap-4">
            {stats.slice(0, 3).map((s, i) => (
              <div key={s.value} {...rise(2 + i)} className="sl-rise flex flex-col gap-0.5">
                <span className="text-[52px] leading-none font-bold tracking-[-0.03em] tabular-nums" style={{ color: 'var(--brand-2, inherit)' }}>
                  <CountUp value={s.value} />
                </span>
                <span className="text-[16px] leading-[1.3] opacity-90">{s.label}</span>
              </div>
            ))}
          </div>
        ) : null}
      </div>
      <div className="flex min-h-0 min-w-0 flex-col px-12 pt-11 pb-7">
        <FitArea className="flex-1" min={0.45} max={1.3} watch={slide.number}>
          <div className="flex flex-col gap-6 pb-1">
            {children}
            <Takeaway callout={slide.callout} look="tint" />
          </div>
        </FitArea>
        <Sources slide={slide} number={number} total={total} className="mt-4" />
      </div>
    </div>
  );
}

/** The standard frame: title across the top, whatever fits below. */
function TopForm({
  slide,
  logo,
  number,
  total,
  size = 50,
  max = 1.35,
  children,
}: {
  slide: DeckSlide & StoryData;
  logo?: string | null;
  number: number;
  total: number;
  size?: number;
  max?: number;
  children: ReactNode;
}) {
  return (
    <div className="flex h-full flex-col bg-white px-16 pt-12 pb-7">
      <Eyebrow act={slide.act} logo={logo} />
      <div className="mt-4 flex shrink-0 items-start justify-between gap-8">
        <div className="flex min-w-0 flex-col gap-3">
          <Title text={slide.title} size={size} />
          {slide.lede ? <p {...rise(1)} className="sl-rise max-w-[960px] text-[21px] leading-[1.4] text-graphite">{slide.lede}</p> : null}
        </div>
        <Spot name={slide.illustration} />
      </div>
      <FitArea className="mt-6 flex-1" min={0.45} max={max} watch={slide.number}>
        <div className="flex flex-col gap-7 pb-1">{children}</div>
      </FitArea>
      <Sources slide={slide} number={number} total={total} className="mt-4" />
    </div>
  );
}

/** Near-black, with the second brand colour on the numbers: a change of pace. */
function DarkForm({ slide, logo, number, total, children }: { slide: DeckSlide & StoryData; logo?: string | null; number: number; total: number; children: ReactNode }) {
  return (
    <div className="flex h-full flex-col bg-[#171513] px-16 pt-12 pb-7">
      <Eyebrow act={slide.act} logo={logo} tone="dark" />
      <div className="mt-4 flex shrink-0 flex-col gap-3">
        <Title text={slide.title} size={54} color="#ffffff" />
        {slide.lede ? <p {...rise(1)} className="sl-rise max-w-[960px] text-[21px] leading-[1.4] text-white/75">{slide.lede}</p> : null}
      </div>
      <FitArea className="mt-7 flex-1" min={0.45} max={1.3} watch={slide.number}>
        <div className="flex flex-col gap-7 pb-1">
          {children}
          <Takeaway callout={slide.callout} look="glow" />
        </div>
      </FitArea>
      <Sources slide={slide} number={number} total={total} tone="dark" className="mt-4" />
    </div>
  );
}

function DarkNumbers({ stats }: { stats: StoryStat[] }) {
  const size = sizeFor(stats.map((s) => s.value), 1100 / Math.max(stats.length, 1) - 40, 72);
  return (
    <div className="flex gap-10">
      {stats.slice(0, 3).map((s, i) => (
        <div key={s.value} {...rise(1 + i)} className="sl-rise flex min-w-0 flex-1 flex-col gap-2">
          <span className="leading-none font-bold tracking-[-0.03em] tabular-nums" style={{ fontSize: size, color: 'var(--brand-2, #ffffff)' }}>
            <CountUp value={s.value} />
          </span>
          <span className="text-[17px] leading-[1.35] text-white/75">{s.label}</span>
        </div>
      ))}
    </div>
  );
}

/** The moves on a line: a rule grows across and each stop rises beneath it. */
function Timeline({ cards }: { cards: StoryCard[] }) {
  return (
    <div className="relative grid gap-7 pt-3" style={{ gridTemplateColumns: `repeat(${Math.min(cards.length, 4)}, minmax(0, 1fr))` }}>
      <span className="sl-grow absolute top-[29px] right-0 left-0 h-[3px] rounded-full" style={{ background: 'var(--brand-fill, #1d3f6e)' }} aria-hidden="true" />
      {cards.slice(0, 4).map((c, i) => (
        <div key={c.heading} {...rise(i + 1)} className="sl-rise relative flex min-w-0 flex-col gap-3">
          <span
            className="flex h-[38px] w-[38px] items-center justify-center rounded-full text-[17px] font-bold"
            style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}
          >
            {i + 1}
          </span>
          {c.tag ? <span className="w-fit"><Tag tag={c.tag} /></span> : null}
          <h3 className="text-[23px] leading-[1.2] font-bold text-ink-black">{c.heading}</h3>
          <p className="text-[18px] leading-[1.45] text-graphite">{c.body}</p>
        </div>
      ))}
    </div>
  );
}

/** A staircase: each move starts lower than the one before. */
function Steps({ cards }: { cards: StoryCard[] }) {
  return (
    <div className="grid items-start gap-5" style={{ gridTemplateColumns: `repeat(${Math.min(cards.length, 4)}, minmax(0, 1fr))` }}>
      {cards.slice(0, 4).map((c, i) => (
        <div key={c.heading} {...rise(i + 1)} className="sl-rise flex min-w-0 flex-col gap-2 border-t-[5px] pt-4" style={{ ...rise(i + 1).style, marginTop: i * 44, borderColor: 'var(--brand-fill, #1d3f6e)' }}>
          <span className="text-[44px] leading-none font-bold tabular-nums" style={{ color: 'var(--color-brand, #1d3f6e)' }}>{i + 1}</span>
          {c.tag ? <span className="w-fit"><Tag tag={c.tag} /></span> : null}
          <h3 className="text-[22px] leading-[1.2] font-bold text-ink-black">{c.heading}</h3>
          <p className="text-[17px] leading-[1.45] text-graphite">{c.body}</p>
        </div>
      ))}
    </div>
  );
}

/** A plain table with column headings and hairlines, no boxes. */
function Ledger({ rows, tone = 'light' }: { rows: StoryRow[]; tone?: Tone }) {
  const dark = tone === 'dark';
  return (
    <div className="flex flex-col">
      <div className={cn('grid grid-cols-[230px_1fr_1fr] gap-8 border-b-2 pb-2 text-[14px] font-semibold tracking-[0.08em] uppercase', dark ? 'border-white/40 text-white/60' : 'border-ink-black/70 text-smoke')}>
        <span />
        <span>What we found</span>
        <span>So what</span>
      </div>
      {rows.map((r, i) => (
        <div key={r.label} {...rise(i + 1)} className={cn('sl-rise grid grid-cols-[230px_1fr_1fr] items-baseline gap-8 border-b py-3.5', dark ? 'border-white/15' : 'border-ink-black/10')}>
          <span className={cn('text-[20px] leading-[1.2] font-bold', dark ? 'text-white' : 'text-ink-black')}>{r.label}</span>
          <span className={cn('text-[17px] leading-[1.4]', dark ? 'text-white/70' : 'text-graphite')}>{r.what}</span>
          <span className={cn('text-[17px] leading-[1.4] font-medium', dark ? 'text-white' : 'text-ink-black')}>{r.so_what}</span>
        </div>
      ))}
    </div>
  );
}

/** Rows stacked: a label, then the finding and what it means. */
function RowStack({ rows }: { rows: StoryRow[] }) {
  return (
    <ul className="flex flex-col divide-y divide-ink-black/10">
      {rows.map((r, i) => (
        <li key={r.label} {...rise(i + 1)} className="sl-rise flex flex-col gap-1 py-3.5 first:pt-0 last:pb-0">
          <span className="text-[20px] font-bold text-ink-black">{r.label}</span>
          <span className="text-[17px] leading-[1.4] text-graphite">{r.what}</span>
          <span className="text-[17px] leading-[1.4] font-medium" style={{ color: 'var(--color-brand, #1d3f6e)' }}>{r.so_what}</span>
        </li>
      ))}
    </ul>
  );
}

function SmallNumbers({ stats }: { stats: StoryStat[] }) {
  if (!stats.length) return null;
  return (
    <div className="flex flex-wrap gap-x-12 gap-y-3">
      {stats.slice(0, 3).map((s, i) => (
        <div key={s.value} {...rise(i)} className="sl-rise flex items-baseline gap-3">
          <span className="text-[40px] leading-none font-bold tabular-nums" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
            <CountUp value={s.value} />
          </span>
          <span className="max-w-[260px] text-[15px] leading-[1.3] text-graphite">{s.label}</span>
        </div>
      ))}
    </div>
  );
}

/** The slide, in the composition the deck builder chose for it. */
export function StorySlide({ slide, logo, number, total }: { slide: DeckSlide & StoryData; logo?: string | null; number: number; total: number }) {
  const stats = slide.stats ?? [];
  const cards = slide.cards ?? [];
  const rows = slide.rows ?? [];
  const frame = { slide, logo, number, total };
  switch (slide.form) {
    case 'panel':
    case 'panel_cards':
      return (
        <PanelForm {...frame}>
          {slide.products?.length ? (
            <ul className="grid grid-cols-2 gap-4">
              {slide.products.slice(0, 4).map((p, i) => (
                <li key={p.name} {...rise(i)} className="sl-rise flex flex-col gap-2">
                  <a href={p.source_url} target="_blank" rel="noreferrer" className="flex aspect-[4/3] items-center justify-center overflow-hidden rounded-[14px] bg-white p-3 ring-1 ring-ink-black/8">
                    {p.image ? <img src={p.image} alt={p.name} className="max-h-full max-w-full object-contain" /> : null}
                  </a>
                  <span className="text-[17px] font-semibold text-ink-black">{p.name}</span>
                </li>
              ))}
            </ul>
          ) : null}
          <PlainList cards={cards} />
        </PanelForm>
      );
    case 'panel_rows':
      return <PanelForm {...frame}><RowStack rows={rows} /></PanelForm>;
    case 'band':
      return (
        <div className="flex h-full flex-col bg-white pt-12 pb-7">
          <div className="flex shrink-0 flex-col gap-4 px-16">
            <Eyebrow act={slide.act} logo={logo} />
            <Title text={slide.title} />
            {slide.lede ? <p {...rise(1)} className="sl-rise max-w-[960px] text-[21px] leading-[1.4] text-graphite">{slide.lede}</p> : null}
          </div>
          <div className="sl-wipe mt-6 flex shrink-0 gap-10 px-16 py-6" style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}>
            {stats.slice(0, 3).map((s, i) => (
              <div key={s.value} {...rise(2 + i)} className="sl-rise flex min-w-0 flex-1 items-center gap-4">
                <span className="shrink-0 text-[58px] leading-none font-bold tracking-[-0.03em] tabular-nums" style={{ color: 'var(--brand-2, inherit)' }}>
                  <CountUp value={s.value} />
                </span>
                <span className="text-[16px] leading-[1.3]">{s.label}</span>
              </div>
            ))}
          </div>
          <FitArea className="mx-16 mt-5 flex-1" min={0.45} max={1.2} watch={slide.number}>
            <div className="flex flex-col gap-5 pb-1">
              <div className="grid gap-8" style={{ gridTemplateColumns: `repeat(${Math.max(Math.min(cards.length, 4), 1)}, minmax(0, 1fr))` }}>
                {cards.map((c, i) => (
                  <div key={c.heading} {...rise(4 + i)} className="sl-rise flex min-w-0 flex-col gap-2">
                    <h3 className="text-[21px] leading-[1.2] font-bold text-ink-black">{c.heading}</h3>
                    <p className="text-[17px] leading-[1.45] text-graphite">{c.body}</p>
                  </div>
                ))}
              </div>
              <Takeaway callout={slide.callout} look="rule" order={8} />
            </div>
          </FitArea>
          <Sources slide={slide} number={number} total={total} className="mx-16 mt-3" />
        </div>
      );
    case 'hero': {
      const [lead, ...rest] = stats;
      return (
        <TopForm {...frame}>
          <div className="grid grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] items-center gap-14">
            <div className="flex flex-col gap-3">
              {lead ? (
                <>
                  <span {...rise(1)} className="sl-rise leading-[0.9] font-bold tracking-[-0.04em] tabular-nums" style={{ ...rise(1).style, fontSize: sizeFor([lead.value], 470, 150), color: 'var(--color-brand, #1d3f6e)' }}>
                    <CountUp value={lead.value} />
                  </span>
                  <span {...rise(2)} className="sl-rise text-[22px] leading-[1.3] font-semibold text-ink-black">{lead.label}</span>
                </>
              ) : null}
              {rest.length ? <div className="mt-3"><SmallNumbers stats={rest} /></div> : null}
            </div>
            <PlainList cards={cards} start={3} />
          </div>
          <Takeaway callout={slide.callout} look="rule" />
        </TopForm>
      );
    }
    case 'dark':
      return (
        <DarkForm {...frame}>
          <DarkNumbers stats={stats} />
          {cards.length ? (
            <div className="grid gap-5" style={{ gridTemplateColumns: `repeat(${Math.min(cards.length, 4)}, minmax(0, 1fr))` }}>
              {cards.map((c, i) => (
                <div key={c.heading} {...rise(3 + i)} className="sl-rise flex min-w-0 flex-col gap-2 border-t border-white/25 pt-4">
                  <h3 className="text-[20px] leading-[1.2] font-bold text-white">{c.heading}</h3>
                  <p className="text-[16px] leading-[1.45] text-white/75">{c.body}</p>
                </div>
              ))}
            </div>
          ) : null}
        </DarkForm>
      );
    case 'dark_rows':
      return (
        <DarkForm {...frame}>
          <DarkNumbers stats={stats} />
          <Ledger rows={rows} tone="dark" />
        </DarkForm>
      );
    case 'side_numbers':
      return (
        <TopForm {...frame}>
          <div className="grid grid-cols-[320px_minmax(0,1fr)] gap-12">
            <div className="flex flex-col divide-y divide-ink-black/12">
              {stats.slice(0, 3).map((s, i) => (
                <div key={s.value} {...rise(1 + i)} className="sl-rise flex flex-col gap-1 py-4 first:pt-0">
                  <span className="text-[60px] leading-none font-bold tracking-[-0.03em] tabular-nums" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
                    <CountUp value={s.value} />
                  </span>
                  <span className="text-[16px] leading-[1.3] text-graphite">{s.label}</span>
                </div>
              ))}
            </div>
            <Cards cards={cards} columns={cards.length > 2 ? 2 : 1} />
          </div>
          <Takeaway callout={slide.callout} look="bar" />
        </TopForm>
      );
    case 'wall':
      return (
        <TopForm {...frame} max={1}>
          <div className="pt-6"><Figures stats={stats.slice(0, 3)} size={stats.length === 1 ? 170 : 110} /></div>
          <Takeaway callout={slide.callout} look="rule" />
        </TopForm>
      );
    case 'columns':
      return (
        <TopForm {...frame} size={56}>
          <div className="grid gap-9 pt-3" style={{ gridTemplateColumns: `repeat(${Math.max(Math.min(cards.length, 4), 1)}, minmax(0, 1fr))` }}>
            {cards.map((c, i) => (
              <div key={c.heading} {...rise(i + 1)} className="sl-rise flex min-w-0 flex-col gap-3 border-t-[3px] pt-4" style={{ ...rise(i + 1).style, borderColor: 'var(--brand-fill, #1d3f6e)' }}>
                <span className="text-[36px] leading-none font-bold tabular-nums" style={{ color: 'var(--color-brand, #1d3f6e)' }}>{String(i + 1).padStart(2, '0')}</span>
                <h3 className="text-[23px] leading-[1.2] font-bold text-ink-black">{c.heading}</h3>
                <p className="text-[18px] leading-[1.45] text-graphite">{c.body}</p>
              </div>
            ))}
          </div>
          <Takeaway callout={slide.callout} look="tint" />
        </TopForm>
      );
    case 'spotlight': {
      const [lead, ...rest] = cards;
      return (
        <TopForm {...frame}>
          <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] gap-10">
            {lead ? (
              <div {...rise(1)} className="sl-rise flex flex-col justify-center gap-3 rounded-[20px] px-9 py-8" style={{ ...rise(1).style, background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}>
                <h3 className="text-[32px] leading-[1.15] font-bold" style={{ color: 'inherit' }}>{lead.heading}</h3>
                <p className="text-[20px] leading-[1.4] opacity-95">{lead.body}</p>
              </div>
            ) : null}
            <PlainList cards={rest} start={2} />
          </div>
          <Takeaway callout={slide.callout} look="bar" />
        </TopForm>
      );
    }
    case 'ledger':
      return (
        <TopForm {...frame} max={1.2}>
          <SmallNumbers stats={stats} />
          <Ledger rows={rows} />
          <Takeaway callout={slide.callout} look="rule" order={7} />
        </TopForm>
      );
    case 'timeline':
      return (
        <TopForm {...frame} max={1.2}>
          <SmallNumbers stats={stats} />
          <Timeline cards={cards} />
          <Takeaway callout={slide.callout} look="tint" order={6} />
        </TopForm>
      );
    case 'steps':
      return (
        <TopForm {...frame} max={1.15}>
          <SmallNumbers stats={stats} />
          <Steps cards={cards} />
          <Takeaway callout={slide.callout} look="rule" order={6} />
        </TopForm>
      );
    case 'statement':
      return (
        <div className="flex h-full flex-col px-20 pt-14 pb-7" style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}>
          <Eyebrow act={slide.act} logo={logo} tone="fill" />
          <div className="flex min-h-0 flex-1 flex-col justify-center gap-6">
            <Title text={slide.title} size={84} color="inherit" />
            {slide.lede ? <p {...rise(1)} className="sl-rise max-w-[980px] text-[30px] leading-[1.35] opacity-95">{slide.lede}</p> : null}
            {cards.length ? (
              <div className="mt-3 grid gap-10" style={{ gridTemplateColumns: `repeat(${Math.min(cards.length, 3)}, minmax(0, 1fr))` }}>
                {cards.slice(0, 3).map((c, i) => (
                  <div key={c.heading} {...rise(2 + i)} className="sl-rise flex flex-col gap-1.5 border-t border-current/40 pt-3">
                    <h3 className="text-[21px] font-bold" style={{ color: 'inherit' }}>{c.heading}</h3>
                    <p className="text-[17px] leading-[1.4] opacity-90">{c.body}</p>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
          <Sources slide={slide} number={number} total={total} tone="dark" className="!border-current/25 !text-current/70" />
        </div>
      );
    default:
      // Chart, quote, product and anything older: the body picks its own shape.
      return (
        <TopForm {...frame}>
          <Body slide={slide} />
          <Takeaway callout={slide.callout} look="bar" />
        </TopForm>
      );
  }
}

interface PersonaItem {
  id: string;
  name: string;
  age?: number | null;
  occupation?: string | null;
  segment?: string;
  quote?: string;
  profile?: Record<string, unknown>;
}

function likesOf(profile: Record<string, unknown> | undefined): string[] {
  const raw = profile?.hobbies ?? profile?.likes;
  const list = Array.isArray(raw) ? raw : typeof raw === 'string' ? raw.split(/[,;]/) : [];
  return list
    .map((x) => (typeof x === 'string' ? x : typeof x === 'object' && x ? String((x as Record<string, unknown>).name ?? '') : ''))
    .map((x) => x.trim())
    .filter(Boolean)
    .slice(0, 2);
}

/** The top three customers, roomy: portrait, who they are, two likes and a line in their words. */
export function PeopleBody({ slide }: { slide: DeckSlide }) {
  const people = ((slide.items ?? []) as PersonaItem[]).slice(0, 3);
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-6" style={{ gridTemplateColumns: `repeat(${Math.max(people.length, 1)}, minmax(0, 1fr))` }}>
        {people.map((p) => {
          const likes = likesOf(p.profile);
          return (
            <div key={p.id} className={cn('flex min-w-0 flex-col gap-4 rounded-[20px] p-7', TINT)}>
              <div className="flex items-center gap-4">
                <PersonaPortrait persona={{ id: p.id, name: p.name, age: p.age, occupation: p.occupation, profile: p.profile }} size={96} className="shrink-0" />
                <div className="flex min-w-0 flex-col gap-1">
                  <span className="text-[23px] leading-[1.2] font-bold text-ink-black">
                    {p.name.split(' ')[0]}
                    {p.age ? <span className="font-normal text-smoke">, {p.age}</span> : null}
                  </span>
                  <span className="text-[16px] leading-[1.3] text-graphite">{p.occupation}</span>
                </div>
              </div>
              {p.segment ? (
                <span className="text-[15px] font-semibold" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
                  {p.segment}
                </span>
              ) : null}
              {likes.length ? <span className="text-[16px] text-graphite">Likes {likes.join(' and ').toLowerCase()}</span> : null}
              {p.quote ? <p className="font-display text-[20px] leading-[1.35] text-ink-black italic">“{p.quote}”</p> : null}
            </div>
          );
        })}
      </div>
      <Link to="/personas" className="w-fit text-[17px] font-semibold underline decoration-ink-black/25 underline-offset-4 hover:text-ink-black" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
        More customers in the Agora →
      </Link>
    </div>
  );
}

/** The range: product-line categories (photo, name, a few items), else a grid of products. */
export function CatalogBody({ slide }: { slide: DeckSlide }) {
  const categories = slide.categories ?? [];
  if (categories.length) {
    return (
      <div className="flex flex-col gap-4">
        <ul className="grid gap-5" style={{ gridTemplateColumns: `repeat(${categories.length <= 5 ? categories.length : 4}, minmax(0, 1fr))` }}>
          {categories.slice(0, 8).map((c, i) => (
            <li key={c.name} {...rise(i)} className={cn('sl-rise flex min-w-0 flex-col gap-3 overflow-hidden rounded-[18px] p-4', TINT)}>
              {c.image ? (
                <a href={c.source_url ?? undefined} target="_blank" rel="noreferrer" className="flex h-[150px] items-center justify-center overflow-hidden rounded-[12px] bg-white p-2">
                  <img src={c.image} alt={c.name} className="max-h-full max-w-full object-contain" />
                </a>
              ) : null}
              <span className="text-[21px] leading-[1.15] font-bold text-ink-black">{c.name}</span>
              <span className="text-[15px] leading-[1.35] text-graphite">{c.items.slice(0, 2).join(' · ')}</span>
            </li>
          ))}
        </ul>
        {slide.caption ? <p className="text-[14px] text-smoke">{slide.caption}</p> : null}
      </div>
    );
  }
  const products = slide.products ?? [];
  return (
    <div className="flex flex-col gap-4">
      <ul className="grid grid-cols-6 gap-4">
        {products.slice(0, 12).map((p) => (
          <li key={p.name} className={cn('flex min-w-0 flex-col gap-2 overflow-hidden rounded-[14px] p-2.5', TINT)}>
            <a href={p.source_url} target="_blank" rel="noreferrer" className="flex aspect-square items-center justify-center overflow-hidden rounded-[10px] bg-white p-2" title={p.description ?? p.name}>
              {p.image ? <img src={p.image} alt={p.name} loading="lazy" className="max-h-full max-w-full object-contain" /> : null}
            </a>
            <span className="px-1 text-[15px] leading-[1.25] font-semibold text-ink-black">{p.name}</span>
          </li>
        ))}
      </ul>
      {slide.caption ? (
        <p className="text-[14px] text-smoke">
          {slide.caption}{' '}
          {slide.source_url ? (
            <a href={slide.source_url} target="_blank" rel="noreferrer" className="underline hover:text-ink-black">
              See the record
            </a>
          ) : null}
        </p>
      ) : null}
    </div>
  );
}
