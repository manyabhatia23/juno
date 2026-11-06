// A persona as a one-page poster, in the order marketers present them: name
// and nickname, portrait and bio, a demographic strip, their quote, what
// drives and frustrates them, what they think of the brand, how they decide,
// their media and favourite brands. Built only from the profile (see
// pipeline/persona_poster.py); an empty section is left out, never filled in.

import { useState, type ReactNode } from 'react';
import {
  Facebook,
  Globe,
  Instagram,
  Linkedin,
  Mail,
  MessageCircle,
  Mic,
  Newspaper,
  Radio,
  Star,
  Tv,
  Twitter,
  Youtube,
  type LucideIcon,
} from 'lucide-react';
import { cn } from '../lib/cn';
import { usePersonaPoster, type PersonaPosterData } from '../lib/agora';
import { PersonaSources } from './PersonaSources';

const PLATFORM_ICONS: Record<string, LucideIcon> = {
  Instagram,
  YouTube: Youtube,
  Facebook,
  LinkedIn: Linkedin,
  X: Twitter,
  WhatsApp: MessageCircle,
  Podcasts: Mic,
  Newsletters: Mail,
  TV: Tv,
  Radio,
  News: Newspaper,
  Reviews: Star,
};

function Heading({ children }: { children: ReactNode }) {
  return <h4 className="text-[11.5px] font-bold tracking-[0.06em] text-ink-black uppercase">{children}</h4>;
}

function Bullets({ items }: { items: PersonaPosterData['motivations'] }) {
  return (
    <ul className="flex list-disc flex-col gap-1.5 pl-4 text-[13.5px] leading-[1.4] text-graphite marker:text-smoke">
      {items.map((item) => (
        <li key={item.bold + item.rest}>
          <strong className="font-semibold text-ink-black">{item.bold}</strong>
          {item.rest ? ` ${item.rest}` : ''}
        </li>
      ))}
    </ul>
  );
}

function Panel({ title, children, tone = 'paper' }: { title: ReactNode; children: ReactNode; tone?: 'paper' | 'tint' }) {
  return (
    <section className="flex flex-col gap-2">
      <Heading>{title}</Heading>
      <div className={cn('rounded-[12px] p-3.5', tone === 'tint' ? 'bg-signal-blue/[0.07]' : 'bg-ash-mist')}>{children}</div>
    </section>
  );
}

/**
 * The poster for one persona. ``compact`` stacks everything in one column
 * (the Agora's side panel); the full layout puts motivations and frustrations
 * side by side, as on a printed persona sheet.
 */
export function PersonaPoster({
  personaId,
  portrait,
  summary,
  compact = false,
}: {
  personaId: string;
  portrait?: ReactNode;
  /** A short "job, age; hobbies; likes" block under the name. */
  summary?: ReactNode;
  compact?: boolean;
}) {
  const { data } = usePersonaPoster(personaId);
  // The side panel opens short (who they are, in their words); the rest is a click away.
  const [open, setOpen] = useState(!compact);
  if (!data) return null;
  const known = data.demographics.filter((d) => d.value !== '—').length;
  return (
    <article className="flex flex-col gap-4">
      <header className={cn('flex gap-3', compact ? 'items-center' : 'items-start gap-5')}>
        {portrait}
        <div className="flex min-w-0 flex-col gap-1">
          {data.nickname ? (
            <span className={cn('font-display leading-[1.05] text-signal-blue', compact ? 'text-[20px]' : 'text-[30px]')}>
              {data.nickname}
            </span>
          ) : null}
          <span className={cn('font-semibold text-ink-black', compact ? 'text-[14px]' : 'text-[17px]')}>{data.name}</span>
          {!compact && data.bio ? <p className="max-w-[620px] text-[15px] leading-[1.5] text-graphite">{data.bio}</p> : null}
        </div>
      </header>
      {summary}
      {compact && data.quote ? (
        <blockquote className="font-display text-[17px] leading-[1.35] text-ink-black italic">“{data.quote}”</blockquote>
      ) : null}
      {compact ? (
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((now) => !now)}
          className="inline-flex w-fit items-center gap-1 text-[13px] font-medium text-signal-blue hover:underline"
        >
          {open ? 'Show less' : 'Full profile: income, goals, media, sources'}
        </button>
      ) : null}
      {!open ? null : (
      <>
      {compact && data.bio ? <p className="text-[13.5px] leading-[1.45] text-graphite">{data.bio}</p> : null}

      {known ? (
        <dl
          className={cn(
            'grid rounded-[10px] bg-[var(--color-sun,#e9c46a)]/80 px-3 py-2 text-ink-black',
            compact ? 'grid-cols-2 gap-x-3 gap-y-1.5' : 'grid-cols-[repeat(auto-fit,minmax(130px,1fr))] gap-3',
          )}
        >
          {data.demographics.map((d) => (
            // Values wrap instead of being cut off; a long one (an education
            // line) takes two cells so it stays at about two lines.
            <div key={d.label} className={cn('flex min-w-0 flex-col', d.value.length > 30 && 'col-span-2')}>
              <dt className="text-[10px] font-bold tracking-[0.08em] uppercase opacity-70">{d.label}</dt>
              <dd className="text-[13px] leading-[1.3] font-semibold [overflow-wrap:anywhere]">{d.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {data.quote && !compact ? (
        <blockquote className="rounded-[10px] bg-paper-white px-4 py-3 text-center text-[14px] italic leading-[1.45] text-graphite ring-1 ring-black/10">
          “{data.quote}”
        </blockquote>
      ) : null}

      <div className={cn('grid gap-4', compact ? 'grid-cols-1' : 'grid-cols-2')}>
        {data.motivations.length ? (
          <Panel title="Motivations & goals" tone="tint">
            <Bullets items={data.motivations} />
          </Panel>
        ) : null}
        {data.frustrations.length ? (
          <Panel title="Frustrations & pain points" tone="tint">
            <Bullets items={data.frustrations} />
          </Panel>
        ) : null}
      </div>

      {data.opinion ? (
        <Panel title={data.opinion.title}>
          <p className="text-[13.5px] leading-[1.5] text-graphite">{data.opinion.text}</p>
        </Panel>
      ) : null}

      {data.decision.length ? (
        <dl
          className={cn(
            'grid overflow-hidden rounded-[10px] bg-ink-black/[0.05] ring-1 ring-black/10',
            compact ? 'grid-cols-1 divide-y divide-black/10' : 'grid-flow-col auto-cols-fr divide-x divide-black/10',
          )}
        >
          {data.decision.map((d) => (
            <div key={d.label} className="flex flex-col gap-0.5 px-3 py-2">
              <dt className="text-[10px] font-bold tracking-[0.08em] text-signal-blue uppercase">{d.label}</dt>
              <dd className="text-[13px] leading-[1.35] text-ink-black">{d.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      <div className={cn('grid gap-4', compact || !data.brands.length ? 'grid-cols-1' : 'grid-cols-2')}>
        {data.platforms.length || data.media.length ? (
          <Panel title="Media">
            {data.platforms.length ? (
              <ul className="flex flex-wrap gap-1.5">
                {data.platforms.map((p) => {
                  const Icon = PLATFORM_ICONS[p] ?? Globe;
                  return (
                    <li key={p} className="inline-flex items-center gap-1.5 rounded-full bg-paper-white px-2.5 py-1 text-[12.5px] font-medium text-ink-black ring-1 ring-black/10">
                      <Icon size={13} aria-hidden="true" /> {p}
                    </li>
                  );
                })}
              </ul>
            ) : null}
            {data.follows.length ? (
              <p className="mt-2 text-[13px] font-semibold text-ink-black">{data.follows.join('  ')}</p>
            ) : null}
            {data.media.length ? (
              <p className="mt-2 text-[12.5px] leading-[1.4] text-smoke">{data.media.join(' · ')}</p>
            ) : null}
          </Panel>
        ) : null}
        {data.brands.length ? (
          <Panel title="Favourite brands">
            <ul className="flex flex-wrap gap-1.5">
              {data.brands.map((b) => (
                <li key={b} className="rounded-full bg-paper-white px-2.5 py-1 text-[12.5px] font-semibold text-ink-black ring-1 ring-black/10">
                  {b}
                </li>
              ))}
            </ul>
          </Panel>
        ) : null}
      </div>

      <PersonaSources personaId={personaId} />
      </>
      )}
    </article>
  );
}
