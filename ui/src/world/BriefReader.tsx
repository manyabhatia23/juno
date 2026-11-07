// The full brief, made readable at any width: headline numbers are pulled out
// of the text in code (with the sentence they came from), competitors get the
// positioning map, customers get the top people, and the evidence sections fold
// away. Nothing here is written by a model; it rearranges the brief.

import { useMemo, type ReactNode } from 'react';
import { Markdown } from '../components/ui';
import { cn } from '../lib/cn';
import type { Deck, DeckSlide } from '../lib/api';
import { BarChart, useDeckColours } from './Deck';
import { FrameworkSlide } from './DeckFrameworks';

interface Section {
  id: string;
  title: string;
  body: string;
}

// Notes the writer left for itself, not findings: "how sure am I" tables and
// lists of what's missing. The open questions keep their own section at the end.
const WRITER_NOTES = /^(confidence summary|evidence (gaps|limits)\b.*|what remains unverified)$/i;

/** The brief as a reader should see it: no writer's notes, and tables that hold together. */
function tidy(markdown: string): string {
  const kept: string[] = [];
  let skipLevel = 0;
  for (const line of markdown.split('\n')) {
    const heading = /^(#{3,6})\s+(.*)$/.exec(line);
    const anyHeading = /^(#{1,6})\s/.exec(line);
    if (skipLevel && anyHeading && anyHeading[1].length <= skipLevel) skipLevel = 0;
    if (heading && WRITER_NOTES.test(heading[2].trim())) skipLevel = heading[1].length;
    if (!skipLevel) kept.push(line);
  }
  // A blank line between table rows breaks the table into raw text.
  return kept.join('\n').replace(/^(\|.*\|)\s*\n\s*\n(?=\|)/gm, '$1\n');
}

function split(raw: string): { intro: string; sections: Section[] } {
  const markdown = tidy(raw);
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
    <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-1">
      {figures.map((f) => (
        <li key={f.value + f.label} className="flex min-w-0 flex-col gap-1.5 rounded-[14px] bg-paper-white p-4 shadow-hairline">
          <span className="font-display text-[32px] leading-[1.05] break-words text-ink-black tabular-nums">{f.value}</span>
          <span className="text-[14px] leading-[1.4] text-graphite">{f.label}</span>
        </li>
      ))}
    </ul>
  );
}

function People({ slide }: { slide: DeckSlide }) {
  const items = ((slide.items ?? []) as { id: string; name: string; occupation?: string | null; quote?: string }[]).slice(0, 3);
  return (
    <ul className="flex flex-col gap-2.5">
      {items.map((p) => (
        <li key={p.id} className="rounded-[14px] bg-paper-white p-4 shadow-hairline">
          <span className="text-[15px] font-semibold text-ink-black">
            {p.name.split(' ')[0]}
            {p.occupation ? <span className="font-normal text-smoke">, {p.occupation}</span> : null}
          </span>
          {p.quote ? <p className="mt-1 text-[14px] leading-[1.4] text-graphite italic">“{p.quote}”</p> : null}
        </li>
      ))}
    </ul>
  );
}

function Visual({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <span className="text-[13px] font-medium text-smoke">{title}</span>
      {children}
    </div>
  );
}

interface SectionVisual {
  node: ReactNode;
  /** Wide visuals (the map) sit under the text at full width, never squeezed beside it. */
  wide?: boolean;
}

/** What to show beside a section, chosen from its heading and its text. */
function useVisuals(sections: Section[], deck: Deck | undefined): Map<string, SectionVisual> {
  return useMemo(() => {
    const out = new Map<string, SectionVisual>();
    const slides = deck?.slides ?? [];
    const scatter = slides.find((s) => s.kind === 'scatter' && s.title === 'Where the brands sit');
    const people = slides.find((s) => s.kind === 'people');
    const chart = slides.find((s) => s.kind === 'chart');
    let mapped = false;
    let peopleShown = false;
    for (const [index, section] of sections.entries()) {
      // The opening section's numbers are already "At a glance".
      if (index === 0) continue;
      const t = section.title.toLowerCase();
      if (/evidence|sources|method|limitation/.test(t)) {
        if (chart?.charts?.[0]) out.set(section.id, { node: <Visual title="Where the evidence comes from"><BarChart spec={chart.charts[0]} /></Visual> });
        continue;
      }
      if (/compet|position|rival|landscape/.test(t) && scatter && !mapped) {
        mapped = true;
        out.set(section.id, { wide: true, node: <Visual title={scatter.title}><FrameworkSlide slide={scatter} stacked /></Visual> });
        continue;
      }
      // Once: the first section about customers, not every one that mentions them.
      if (/customer|segment|consumer|audience|who /.test(t) && people && !peopleShown) {
        peopleShown = true;
        out.set(section.id, { node: <Visual title="Who the customers are"><People slide={people} /></Visual> });
        continue;
      }
      const figures = figuresIn(section.body, 3);
      if (figures.length >= 2) out.set(section.id, { node: <Visual title="The numbers"><Figures figures={figures} /></Visual> });
    }
    return out;
  }, [sections, deck]);
}

const FOLD_RE = /evidence base|evidence quality|limitations|methodology|sources$/i;

export function BriefReader({ markdown, deck }: { markdown: string; deck: Deck | undefined }) {
  const { intro, sections } = useMemo(() => split(markdown), [markdown]);
  const visuals = useVisuals(sections, deck);
  const headline = useMemo(() => figuresIn(sections[0]?.body ?? intro, 4), [sections, intro]);
  const colours = useDeckColours();

  return (
    <div className="flex min-w-0 flex-col gap-10 break-words md:gap-12" style={colours}>
      {headline.length ? (
        <section className="flex flex-col gap-4 rounded-[20px] bg-paper-white p-5 shadow-hairline md:p-7">
          <span className="text-[13px] font-medium text-smoke">At a glance</span>
          <ul className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
            {headline.map((f) => (
              <li key={f.value + f.label} className="flex min-w-0 flex-col gap-1.5">
                <span className="font-display text-[34px] leading-[1.05] break-words text-ink-black tabular-nums md:text-[40px]">{f.value}</span>
                <span className="text-[14px] leading-[1.4] text-graphite">{f.label}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[190px_minmax(0,1fr)]">
        <nav aria-label="Sections" className="hidden min-w-0 lg:block">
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
        <div className="flex min-w-0 flex-col gap-12 md:gap-14">
          {intro ? <Markdown demoteHeadings>{intro}</Markdown> : null}
          {sections.map((s) => {
            const visual = visuals.get(s.id);
            const fold = FOLD_RE.test(s.title);
            const body = <Markdown demoteHeadings className="max-w-none min-w-0 overflow-x-auto">{s.body}</Markdown>;
            const side = visual && !visual.wide ? visual.node : null;
            return (
              <section key={s.id} id={s.id} className="min-w-0 scroll-mt-24">
                <h2 className="mb-4 font-display text-[26px] leading-[1.2] text-ink-black md:text-[32px]">{s.title}</h2>
                <div className={cn('grid grid-cols-1 gap-8', side ? 'xl:grid-cols-[minmax(0,1fr)_300px]' : null)}>
                  {fold ? (
                    <details className="group min-w-0 rounded-[14px] bg-paper-white px-5 py-3 shadow-hairline">
                      <summary className="cursor-pointer text-[14px] font-medium text-graphite">
                        Notes on the evidence <span className="text-smoke">(open to read)</span>
                      </summary>
                      <div className="pt-3">{body}</div>
                    </details>
                  ) : (
                    body
                  )}
                  {side ? <aside className="min-w-0 xl:self-start">{side}</aside> : null}
                </div>
                {visual?.wide ? <div className="mt-8 min-w-0">{visual.node}</div> : null}
              </section>
            );
          })}
        </div>
      </div>
    </div>
  );
}
