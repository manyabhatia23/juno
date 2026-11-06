// Athena's storyline slides, laid out the way the client's own decks are: an
// argument for a title, two or three big sourced numbers, short cards or a
// "so what" table, a dark callout band, a picture, and the sources in a line
// at the foot. Drawn on the deck's fixed 1280×720 canvas.

import { ArrowDownRight, ArrowRight, ArrowUpRight } from 'lucide-react';
import { cn } from '../lib/cn';
import type { DeckSlide, WebImage } from '../lib/api';
import { PersonaPortrait } from './PersonaPortrait';

export interface StoryStat {
  value: string;
  label: string;
  source: string;
  trend: 'up' | 'down' | 'flat' | null;
}
export interface StoryCard {
  heading: string;
  body: string;
  tag: string | null;
  source: string | null;
}
export interface StoryRow {
  label: string;
  what: string;
  so_what: string;
}
export interface StoryData {
  title: string;
  act?: string;
  lede?: string;
  layout?: 'stats' | 'cards' | 'table' | 'plan';
  stats?: StoryStat[];
  cards?: StoryCard[];
  rows?: StoryRow[];
  callout?: { label: string; text: string } | null;
  picture?: WebImage | null;
  source_list?: { id: string; label: string; url: string | null }[];
}

const TREND = { up: ArrowUpRight, down: ArrowDownRight, flat: ArrowRight } as const;

function Stats({ stats }: { stats: StoryStat[] }) {
  return (
    <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${stats.length}, minmax(0, 1fr))` }}>
      {stats.map((s) => {
        const Trend = s.trend ? TREND[s.trend] : null;
        return (
          <div
            key={s.value + s.label}
            className="flex min-w-0 flex-col justify-between gap-1 rounded-[14px] px-5 py-4"
            style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}
          >
            <span className="flex items-center gap-2 text-[44px] leading-none font-bold tracking-[-0.03em]" style={{ color: 'var(--brand-2, inherit)' }}>
              {s.value}
              {Trend ? <Trend size={26} strokeWidth={2.5} aria-hidden="true" /> : null}
            </span>
            <span className="line-clamp-2 text-[14px] leading-[1.3] opacity-90">{s.label}</span>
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

function Cards({ cards, plan }: { cards: StoryCard[]; plan: boolean }) {
  const cols = cards.length === 4 ? 2 : cards.length;
  return (
    <div className="grid min-h-0 gap-3" style={{ gridTemplateColumns: `repeat(${plan ? cards.length : cols}, minmax(0, 1fr))` }}>
      {cards.map((c, i) => (
        <div key={c.heading + i} className="flex min-w-0 flex-col gap-1.5 rounded-[14px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-5 py-4">
          {plan || c.tag ? (
            <div className="flex items-center gap-2">
              {plan ? (
                <span
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[14px] font-bold"
                  style={{ background: 'var(--brand-fill, #1d3f6e)', color: 'var(--brand-ink, #fff)' }}
                >
                  {i + 1}
                </span>
              ) : null}
              {c.tag ? (
                <span className={cn('rounded-full px-2.5 py-0.5 text-[12px] font-semibold', TAG_TONE[c.tag.toLowerCase()] ?? TAG_TONE.later)}>
                  {c.tag}
                </span>
              ) : null}
            </div>
          ) : null}
          <h3 className="line-clamp-2 text-[19px] leading-[1.2] font-bold tracking-[-0.01em] text-ink-black">{c.heading}</h3>
          <p className="line-clamp-4 text-[15px] leading-[1.4] text-graphite">{c.body}</p>
        </div>
      ))}
    </div>
  );
}

function Rows({ rows }: { rows: StoryRow[] }) {
  return (
    <div className="flex min-h-0 flex-col gap-2">
      {rows.map((r) => (
        <div key={r.label} className="grid shrink-0 grid-cols-[170px_1fr_1fr] items-center gap-5 rounded-[14px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] px-5 py-2.5">
          <span className="line-clamp-2 text-[17px] leading-[1.15] font-bold text-ink-black">{r.label}</span>
          <span className="line-clamp-3 text-[14px] leading-[1.4] text-graphite">{r.what}</span>
          <span className="line-clamp-3 text-[14px] leading-[1.4] text-ink-black">{r.so_what}</span>
        </div>
      ))}
    </div>
  );
}

export function StorySlide({ slide, logo, number, total }: { slide: DeckSlide & StoryData; logo?: string | null; number: number; total: number }) {
  const stats = slide.stats ?? [];
  const cards = slide.cards ?? [];
  const rows = slide.rows ?? [];
  const picture = slide.picture ?? null;
  const sources = slide.source_list ?? [];
  return (
    <div className="flex h-full flex-col bg-white px-16 pt-12 pb-7">
      <div className="flex items-center gap-3">
        {logo ? <img src={logo} alt="" className="h-6 w-auto max-w-[90px] object-contain" /> : null}
        {slide.act ? (
          <span className="text-[13px] font-semibold tracking-[0.14em] uppercase" style={{ color: 'var(--color-brand, #1d3f6e)' }}>
            {slide.act}
          </span>
        ) : null}
      </div>
      <div className={cn('mt-3 grid min-h-0 flex-1 gap-8', picture ? 'grid-cols-[minmax(0,1fr)_340px]' : 'grid-cols-1')}>
        <div className="flex min-h-0 min-w-0 flex-col gap-4">
          <h2
            className={cn(
              'shrink-0 leading-[1.04] font-bold tracking-[-0.03em] text-ink-black',
              slide.title.length > (picture ? 30 : 44) ? 'text-[38px]' : 'text-[46px]',
            )}
            style={{ fontFamily: 'var(--font-brand, inherit)' }}
          >
            {slide.title}
          </h2>
          {slide.lede ? <p className="line-clamp-2 max-w-[760px] shrink-0 text-[17px] leading-[1.4] text-graphite">{slide.lede}</p> : null}
          {stats.length ? <div className="shrink-0"><Stats stats={stats} /></div> : null}
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            {rows.length ? <Rows rows={rows.slice(0, stats.length ? 3 : 5)} /> : null}
            {cards.length && !rows.length ? (
              <Cards cards={cards.slice(0, stats.length ? 3 : 4)} plan={slide.layout === 'plan'} />
            ) : null}
          </div>
          {slide.callout?.text ? (
            <div className="flex shrink-0 items-baseline gap-2 rounded-[14px] bg-[#1f1a17] px-5 py-3 text-[16px] leading-[1.4] text-white">
              <span className="shrink-0 font-bold" style={{ color: 'var(--brand-2, #e9c46a)' }}>
                {slide.callout.label}:
              </span>
              <span className="line-clamp-2">{slide.callout.text}</span>
            </div>
          ) : null}
        </div>
        {picture ? (
          <figure className="relative min-h-0 overflow-hidden rounded-[16px] bg-ash-mist">
            <img src={picture.url} alt={picture.title ?? ''} className="h-full w-full object-cover" />
            <figcaption className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 to-transparent px-3 pt-6 pb-2 text-[11px] text-white/85">
              <a href={picture.source_url} target="_blank" rel="noreferrer" className="hover:underline">
                {[picture.creator, picture.license].filter(Boolean).join(' · ') || new URL(picture.source_url).hostname.replace(/^www\./, '')}
              </a>
            </figcaption>
          </figure>
        ) : null}
      </div>
      <div className="mt-4 flex items-end justify-between gap-6 border-t border-ink-black/10 pt-2.5 text-[12px] text-smoke">
        <span className="line-clamp-1 min-w-0">
          {sources.length ? 'Sources: ' : ''}
          {sources.map((s, i) => (
            <span key={s.id}>
              {i ? ' · ' : ''}
              {s.url ? (
                <a href={s.url} target="_blank" rel="noreferrer" className="underline decoration-ink-black/25 underline-offset-2 hover:text-ink-black">
                  {s.label}
                </a>
              ) : (
                s.label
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

/** The customers as people: portrait, who they are, what they'd say. */
export function PeopleBody({ slide }: { slide: DeckSlide }) {
  const people = (slide.items ?? []) as PersonaItem[];
  return (
    <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.min(people.length, 3)}, minmax(0, 1fr))` }}>
      {people.slice(0, 6).map((p) => (
        <div key={p.id} className="flex min-w-0 gap-3 rounded-[14px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_7%,white)] p-4">
          <PersonaPortrait persona={{ id: p.id, name: p.name, age: p.age, occupation: p.occupation, profile: p.profile }} size={64} className="shrink-0" />
          <div className="flex min-w-0 flex-col gap-1">
            <span className="text-[17px] leading-[1.2] font-bold text-ink-black">
              {p.name}
              {p.age ? <span className="font-normal text-smoke">, {p.age}</span> : null}
            </span>
            <span className="line-clamp-1 text-[13px] text-graphite">{p.occupation}</span>
            {p.segment ? <span className="line-clamp-1 text-[12px] font-semibold" style={{ color: 'var(--color-brand, #1d3f6e)' }}>{p.segment}</span> : null}
            {p.quote ? <p className="line-clamp-3 text-[13px] leading-[1.35] text-ink-black italic">“{p.quote}”</p> : null}
          </div>
        </div>
      ))}
    </div>
  );
}

/** The whole range as a catalogue: small photo tiles with names. */
export function CatalogBody({ slide }: { slide: DeckSlide }) {
  const products = slide.products ?? [];
  return (
    <div className="flex flex-col gap-3">
      <ul className="grid grid-cols-10 gap-2">
        {products.slice(0, 30).map((p) => (
          <li key={p.name} className="flex min-w-0 flex-col overflow-hidden rounded-[10px] bg-[color-mix(in_srgb,var(--brand-fill,#1d3f6e)_6%,white)]">
            <a href={p.source_url} target="_blank" rel="noreferrer" className="block aspect-square overflow-hidden bg-white" title={p.description ?? p.name}>
              {p.image ? <img src={p.image} alt={p.name} loading="lazy" className="h-full w-full object-cover" /> : null}
            </a>
            <span className="line-clamp-2 px-1.5 py-1 text-[10.5px] leading-[1.2] font-semibold text-ink-black">{p.name}</span>
          </li>
        ))}
      </ul>
      {slide.caption ? (
        <p className="text-[12px] text-smoke">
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
