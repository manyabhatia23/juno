// Athena's storyline slides, laid out the way the client's own decks are: an
// argument for a title, then whatever proves it best. One hero number, two or
// three open figures, a chart, a pull quote, a statement, cards, a "so what"
// table or a numbered plan; product shots only when the slide is about the
// products. Drawn on the deck's fixed 1280×720 canvas; the body auto-fits, so
// every word shows and nothing is cut off.

import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Car,
  ChartColumn,
  Coffee,
  Smartphone,
  Store,
  Truck,
  Users,
  UsersRound,
  UtensilsCrossed,
  Wallet,
  type LucideIcon,
} from 'lucide-react';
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
  stats?: StoryStat[];
  cards?: StoryCard[];
  rows?: StoryRow[];
  callout?: { label: string; text: string } | null;
  picture?: WebImage | null;
  source_list?: { id: string; label: string; url: string | null; domain?: string | null }[];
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
function Figures({ stats, size = 76 }: { stats: StoryStat[]; size?: number }) {
  return (
    <div className="flex items-stretch">
      {stats.map((s, i) => {
        const Trend = s.trend ? TREND[s.trend] : null;
        return (
          <div key={s.value + s.label} className={cn('flex min-w-0 flex-1 flex-col gap-2 px-8', i === 0 ? 'pl-0' : 'border-l border-ink-black/12')}>
            <span
              className="flex items-center gap-2 leading-none font-bold tracking-[-0.03em] tabular-nums"
              style={{ fontSize: size, color: 'var(--color-brand, #1d3f6e)' }}
            >
              {s.value}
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
        <div key={c.heading + i} className={cn('flex min-w-0 flex-col gap-3 rounded-[18px] px-7 py-6', TINT)}>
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
      {rows.map((r) => (
        <div key={r.label} className={cn('grid grid-cols-[210px_1fr_1fr] items-center gap-7 rounded-[18px] px-7 py-5', TINT)}>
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
                className="rounded-r-[8px]"
                style={{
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
    <div className="flex items-baseline gap-2.5 rounded-[16px] bg-[#1f1a17] px-7 py-4 text-[19px] leading-[1.45] text-white">
      <span className="shrink-0 font-bold" style={{ color: 'var(--brand-2, #e9c46a)' }}>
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
              <span className="leading-[0.9] font-bold tracking-[-0.04em] tabular-nums" style={{ fontSize: 168, color: 'var(--color-brand, #1d3f6e)' }}>
                {hero.value}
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
    case 'product':
      return (
        <div className="flex flex-col gap-6">
          <ul className="grid gap-6" style={{ gridTemplateColumns: `repeat(${Math.min(Math.max((slide.products ?? []).length, 1), 4)}, minmax(0, 1fr))` }}>
            {(slide.products ?? []).slice(0, 4).map((p) => (
              <li key={p.name} className="flex flex-col gap-3">
                <a href={p.source_url} target="_blank" rel="noreferrer" className="flex aspect-[4/3] items-center justify-center overflow-hidden rounded-[18px] bg-white p-4 ring-1 ring-ink-black/8">
                  {p.image ? <img src={p.image} alt={p.name} className="max-h-full max-w-full object-contain" /> : null}
                </a>
                <span className="text-[20px] font-bold text-ink-black">{p.name}</span>
              </li>
            ))}
          </ul>
          {supporting}
        </div>
      );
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

export function StorySlide({ slide, logo, number, total }: { slide: DeckSlide & StoryData; logo?: string | null; number: number; total: number }) {
  const sources = slide.source_list ?? [];
  const domains = [...new Map(sources.map((s) => [domainOf(s), s])).entries()];
  const statement = slide.layout === 'statement';
  return (
    <div className="flex h-full flex-col bg-white px-16 pt-12 pb-7">
      <div className="flex shrink-0 items-center gap-3">
        {logo ? <img src={logo} alt="" className="h-7 w-auto max-w-[96px] object-contain" /> : null}
        {slide.act ? (
          <span className="text-[14px] font-semibold tracking-[0.14em] uppercase" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
            {slide.act}
          </span>
        ) : null}
      </div>
      <div className="mt-4 flex shrink-0 items-start justify-between gap-8">
        <div className="flex min-w-0 flex-col gap-3">
          <h2
            className={cn('leading-[1.04] font-bold tracking-[-0.03em] text-ink-black', statement ? 'text-[68px]' : 'text-[50px]')}
            style={{ fontFamily: 'var(--font-brand, inherit)' }}
          >
            {slide.title}
          </h2>
          {slide.lede ? <p className={cn('max-w-[960px] leading-[1.4] text-graphite', statement ? 'text-[28px]' : 'text-[21px]')}>{slide.lede}</p> : null}
        </div>
        <Spot name={slide.illustration} />
      </div>
      {/* The body takes the room that's left: it grows to fill or shrinks to fit, never cuts. */}
      <FitArea className="mt-6 flex-1" min={0.45} max={1.35} watch={slide.number}>
        <div className="flex flex-col gap-7 pb-1">
          <Body slide={slide} />
          {slide.callout?.text ? <Callout callout={slide.callout} /> : null}
        </div>
      </FitArea>
      <div className="mt-4 flex shrink-0 items-end justify-between gap-6 border-t border-ink-black/10 pt-3 text-[13px] text-smoke">
        <span className="min-w-0">
          {domains.length ? 'Sources: ' : ''}
          {domains.map(([domain, s], i) => (
            <span key={domain}>
              {i ? ' · ' : ''}
              {s.url ? (
                <a href={s.url} target="_blank" rel="noreferrer" title={s.label} className="underline decoration-ink-black/25 underline-offset-2 hover:text-ink-black">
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
    </div>
  );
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
          {categories.slice(0, 8).map((c) => (
            <li key={c.name} className={cn('flex min-w-0 flex-col gap-3 overflow-hidden rounded-[18px] p-4', TINT)}>
              <span className="flex aspect-square items-center justify-center overflow-hidden rounded-[12px] bg-white p-2">
                {c.image ? <img src={c.image} alt={c.name} className="max-h-full max-w-full object-contain" /> : null}
              </span>
              <span className="text-[20px] font-bold text-ink-black">{c.name}</span>
              <span className="text-[15px] leading-[1.4] text-graphite">{c.items.slice(0, 4).join(' · ')}</span>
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
