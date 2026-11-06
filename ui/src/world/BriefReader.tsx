// The full brief, made readable: each main section sits beside a picture of
// what it says. Headline numbers are pulled out of the text in code (with the
// sentence they came from), competitors get the positioning map, customers get
// the segments, the evidence sections fold away, and photos of the brand break
// up the reading. Nothing here is written by a model; it rearranges the brief.

import { useMemo, type ReactNode } from 'react';
import { Markdown } from '../components/ui';
import { cn } from '../lib/cn';
import type { Deck, DeckSlide, WebImage } from '../lib/api';
import { BarChart } from './Deck';
import { FrameworkSlide } from './DeckFrameworks';

interface Section {
  id: string;
  title: string;
  body: string;
}

function split(markdown: string): { intro: string; sections: Section[] } {
  const parts = markdown.split(/^## +/m);
  const intro = parts[0].replace(/^# .*$/m, '').trim();
  const sections = parts.slice(1).map((part, i) => {
    const [title, ...rest] = part.split('\n');
    return { id: `s${i}`, title: title.trim(), body: rest.join('\n').trim() };
  });
  return { intro, sections };
}

interface Figure {
  value: string;
  label: string;
}

const FIGURE_RE = /([$€£]\s?\d[\d,.]*\s?(?:billion|million|bn|m|k)?|\d+(?:\.\d+)?\s?%)/i;

/** Up to `limit` stand-out numbers, each with the words around it. */
function figuresIn(text: string, limit = 4): Figure[] {
  const plain = text
    .split('\n')
    .filter((line) => !/^\s*#/.test(line))
    .join('\n')
    .replace(/\[(?:E:[^\]]+|\d+)\]/g, '')
    .replace(/[*_#>`]/g, '')
    .replace(/\s+/g, ' ');
  const sentences = plain.split(/(?<=[.!?])\s+(?=[A-Z"“])/);
  const out: Figure[] = [];
  for (const sentence of sentences) {
    const m = FIGURE_RE.exec(sentence);
    if (!m || sentence.length > 220) continue;
    const label = sentence.trim().replace(/\.$/, '');
    const value = m[1].trim().replace(/[,.]+$/, '');
    if (out.some((f) => f.value === value)) continue;
    out.push({ value, label });
    if (out.length >= limit) break;
  }
  return out;
}

function Figures({ figures }: { figures: Figure[] }) {
  return (
    <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {figures.map((f) => (
        <li key={f.value + f.label} className="flex flex-col gap-1.5 rounded-[14px] bg-paper-white p-4 shadow-hairline">
          <span className="font-display text-[34px] leading-none text-ink-black tabular-nums">{f.value}</span>
          <span className="line-clamp-3 text-[13px] leading-[1.4] text-graphite">{f.label}</span>
        </li>
      ))}
    </ul>
  );
}

function Photo({ image }: { image: WebImage }) {
  return (
    <figure className="overflow-hidden rounded-[14px] bg-paper-white shadow-hairline">
      <img src={image.url} alt={image.title ?? ''} loading="lazy" className="aspect-[4/3] w-full object-cover" />
      <figcaption className="px-3 py-2 text-[11px] text-smoke">
        <a href={image.source_url} target="_blank" rel="noreferrer" className="hover:underline">
          {[image.creator, image.license].filter(Boolean).join(' · ') || new URL(image.source_url).hostname}
        </a>
      </figcaption>
    </figure>
  );
}

function Segments({ slide }: { slide: DeckSlide }) {
  const items = (slide.items ?? []) as { name: string; need: string; personas: number }[];
  return (
    <ul className="flex flex-col gap-2.5">
      {items.map((s) => (
        <li key={s.name} className="rounded-[14px] bg-paper-white p-4 shadow-hairline">
          <span className="text-[15px] font-semibold text-ink-black">{s.name}</span>
          <p className="mt-1 text-[13px] italic leading-[1.4] text-smoke">{s.need}</p>
        </li>
      ))}
    </ul>
  );
}

function Visual({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <span className="text-[11px] font-semibold tracking-[0.06em] text-smoke uppercase">{title}</span>
      {children}
    </div>
  );
}

/** What to show beside a section, chosen from its heading and its text. */
function useVisuals(sections: Section[], deck: Deck | undefined): Map<string, ReactNode> {
  return useMemo(() => {
    const out = new Map<string, ReactNode>();
    const slides = deck?.slides ?? [];
    const scatter = slides.find((s) => s.kind === 'scatter');
    const segments = slides.find((s) => s.kind === 'segments');
    const chart = slides.find((s) => s.kind === 'chart');
    const cover = slides.find((s) => s.kind === 'title');
    const portfolio = slides.find((s) => s.kind === 'portfolio');
    const photos: WebImage[] = [
      ...(cover?.image ? [cover.image] : []),
      ...((portfolio?.products ?? [])
        .filter((p) => p.image)
        .map((p) => ({ url: p.image as string, title: p.name, source_url: p.source_url, creator: p.name, license: 'Wikimedia Commons' }))),
    ];
    let photo = 0;
    for (const [index, section] of sections.entries()) {
      // The opening section's numbers are already "At a glance": show a picture.
      if (index === 0 && photos.length) {
        out.set(section.id, <Photo image={photos[0]} />);
        photo = 1;
        continue;
      }
      const t = section.title.toLowerCase();
      if (/evidence|sources|method|limitation/.test(t)) {
        if (chart?.charts?.[0]) out.set(section.id, <Visual title="Where the evidence comes from"><BarChart spec={chart.charts[0]} /></Visual>);
        continue;
      }
      if (/compet|satisf|position|rival|landscape/.test(t) && scatter) {
        out.set(section.id, <Visual title={scatter.title}><div className="h-[300px]"><FrameworkSlide slide={scatter} /></div></Visual>);
        continue;
      }
      if (/customer|segment|consumer|audience|who /.test(t) && segments) {
        out.set(section.id, <Visual title="Who the customers are"><Segments slide={segments} /></Visual>);
        continue;
      }
      const figures = figuresIn(section.body);
      if (figures.length >= 2) {
        out.set(section.id, <Visual title="The numbers"><Figures figures={figures} /></Visual>);
        continue;
      }
      if (photos.length) {
        out.set(section.id, <Photo image={photos[photo % photos.length]} />);
        photo += 1;
      }
    }
    return out;
  }, [sections, deck]);
}

const FOLD_RE = /evidence base|evidence quality|limitations|methodology|sources$/i;

export function BriefReader({ markdown, deck }: { markdown: string; deck: Deck | undefined }) {
  const { intro, sections } = useMemo(() => split(markdown), [markdown]);
  const visuals = useVisuals(sections, deck);
  const headline = useMemo(() => figuresIn(sections[0]?.body ?? intro, 4), [sections, intro]);

  return (
    <div className="flex flex-col gap-12">
      {headline.length ? (
        <section className="flex flex-col gap-3 rounded-[20px] bg-ash-mist p-6">
          <span className="text-[11px] font-semibold tracking-[0.06em] text-smoke uppercase">At a glance</span>
          <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {headline.map((f) => (
              <li key={f.value + f.label} className="flex flex-col gap-1.5">
                <span className="font-display text-[40px] leading-none text-ink-black tabular-nums">{f.value}</span>
                <span className="line-clamp-3 text-[13px] leading-[1.4] text-graphite">{f.label}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[200px_minmax(0,1fr)]">
        <nav aria-label="Sections" className="hidden lg:block">
          <ol className="sticky top-20 flex flex-col gap-1.5 border-l border-gilt pl-4 text-[13px]">
            {sections.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`} className="block leading-[1.35] text-smoke hover:text-ink-black">
                  {s.title}
                </a>
              </li>
            ))}
          </ol>
        </nav>
        <div className="flex flex-col gap-14">
          {intro ? <Markdown demoteHeadings>{intro}</Markdown> : null}
          {sections.map((s) => {
            const visual = visuals.get(s.id);
            const fold = FOLD_RE.test(s.title);
            const body = <Markdown demoteHeadings className="max-w-none">{s.body}</Markdown>;
            return (
              <section key={s.id} id={s.id} className="scroll-mt-24">
                <h2 className="mb-4 font-display text-[28px] leading-[1.2] text-ink-black md:text-[32px]">{s.title}</h2>
                <div className={cn('grid grid-cols-1 gap-8', visual ? 'xl:grid-cols-[minmax(0,1fr)_340px]' : null)}>
                  {fold ? (
                    <details className="group rounded-[14px] bg-paper-white px-5 py-3 shadow-hairline">
                      <summary className="cursor-pointer text-[14px] font-medium text-graphite">
                        Notes on the evidence <span className="text-smoke">(open to read)</span>
                      </summary>
                      <div className="pt-3">{body}</div>
                    </details>
                  ) : (
                    body
                  )}
                  {visual ? <aside className="xl:sticky xl:top-20 xl:self-start">{visual}</aside> : null}
                </div>
              </section>
            );
          })}
        </div>
      </div>
    </div>
  );
}
