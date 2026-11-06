// What customers keep saying, at a glance: the most-used words and two-word
// phrases in the language bank, sized by how often they appear and coloured by
// the tone of the phrases they appear in. Counting happens here, in code.

import { useEffect, useState } from 'react';
import cloud from 'd3-cloud';
import type { LanguagePhrase } from '../lib/api';
import { cn } from '../lib/cn';

const STOPWORDS = new Set(
  `a about above after again against all am an and any are aren't as at be because been before
being below between both but by can can't cannot could couldn't did didn't do does doesn't doing
don't down during each few for from further had hadn't has hasn't have haven't having he he'd
he'll he's her here here's hers herself him himself his how how's i i'd i'll i'm i've if in into
is isn't it it's its itself let's me more most mustn't my myself no nor not of off on once only or
other ought our ours ourselves out over own same shan't she she'd she'll she's should shouldn't so
some such than that that's the their theirs them themselves then there there's these they they'd
they'll they're they've this those through to too under until up very was wasn't we we'd we'll
we're we've were weren't what what's when when's where where's which while who who's whom why
why's with won't would wouldn't you you'd you'll you're you've your yours yourself yourselves just
really get got gets getting one ones also like even still much many make made makes thing things
way well back said say says going goes went go come came lot lots bit quite actually ever never
every since yet will shall may might must need needs use used using want wanted know knew see seen
thought think good new old first last two three day days time times something anything nothing
im ive dont didnt doesnt cant wont isnt wasnt theyre youre thats its ago away around almost
enough else another without within across along already always often sometimes maybe probably
perhaps per via etc yes yeah okay ok january february march april june july august september
october november december monday tuesday wednesday thursday friday saturday sunday week weeks
month months year years today yesterday tomorrow`.split(/\s+/),
);

const COLOURS = {
  positive: 'var(--color-signal-blue)',
  negative: '#8a4b3a',
  mixed: '#6b665d',
} as const;

type Tone = keyof typeof COLOURS;

export interface CloudTerm {
  term: string;
  count: number;
  tone: Tone;
  phraseIds: string[];
  /** Up to three of the phrases it comes from, shown on hover. */
  phrases: string[];
}

function tokens(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[’']/g, "'")
    .replace(/[^a-z0-9'\- ]+/g, ' ')
    .replace(/(^|\s)-+|-+(\s|$)/g, ' ')
    .split(/\s+/)
    .map((w) => w.replace(/^'+|'+$/g, '').replace(/'s$/, ''))
    .filter(Boolean);
}

function toneOf(sentiments: string[]): Tone {
  const pos = sentiments.filter((s) => s === 'positive').length;
  const neg = sentiments.filter((s) => s === 'negative').length;
  if (neg > pos && neg >= sentiments.length / 2) return 'negative';
  if (pos > neg && pos >= sentiments.length / 2) return 'positive';
  return 'mixed';
}

/** Top terms (words and repeated two-word phrases) across the phrases. */
export function cloudTerms(phrases: LanguagePhrase[], brand: string, limit = 40): CloudTerm[] {
  const brandWords = new Set(tokens(brand));
  const keep = (w: string) => w.length >= 3 && !STOPWORDS.has(w) && !brandWords.has(w) && !/^\d+$/.test(w);
  const words = new Map<string, Set<string>>();
  const pairs = new Map<string, Set<string>>();
  const sentimentById = new Map(phrases.map((p) => [p.id, p.sentiment]));
  const textById = new Map(phrases.map((p) => [p.id, p.text]));

  for (const phrase of phrases) {
    const ws = tokens(phrase.text);
    ws.forEach((w, i) => {
      if (keep(w)) {
        if (!words.has(w)) words.set(w, new Set());
        words.get(w)!.add(phrase.id);
      }
      const next = ws[i + 1];
      if (next && keep(w) && keep(next)) {
        const pair = `${w} ${next}`;
        if (!pairs.has(pair)) pairs.set(pair, new Set());
        pairs.get(pair)!.add(phrase.id);
      }
    });
  }

  const terms: CloudTerm[] = [];
  const absorbed = new Set<string>();
  // Two-word phrases said in at least two places beat their single words.
  for (const [pair, ids] of pairs) {
    if (ids.size < 2) continue;
    terms.push({ term: pair, count: ids.size, tone: 'mixed', phraseIds: [...ids], phrases: [] });
    for (const part of pair.split(' ')) {
      if ((words.get(part)?.size ?? 0) <= ids.size) absorbed.add(part);
    }
  }
  for (const [word, ids] of words) {
    if (absorbed.has(word)) continue;
    terms.push({ term: word, count: ids.size, tone: 'mixed', phraseIds: [...ids], phrases: [] });
  }
  // Repeated terms first; one-off words only fill the gaps, longest (most
  // specific) first, so a small bank does not become a wall of trivia.
  const repeated = terms.filter((t) => t.count >= 2).sort((a, b) => b.count - a.count);
  const once = terms
    .filter((t) => t.count < 2)
    .sort((a, b) => b.term.length - a.term.length || a.term.localeCompare(b.term));
  const fill = Math.max(0, Math.min(limit, Math.max(30, repeated.length)) - repeated.length);
  return [...repeated, ...once.slice(0, fill)]
    .slice(0, limit)
    .map((t) => ({
      ...t,
      tone: toneOf(t.phraseIds.map((id) => sentimentById.get(id) ?? '')),
      phrases: t.phraseIds.slice(0, 3).map((id) => textById.get(id) ?? '').filter(Boolean),
    }));
}

interface WordCloudProps {
  terms: CloudTerm[];
  active: string | null;
  onPick: (term: string | null) => void;
}

// The cloud's own drawing space; the SVG scales to whatever width it is given,
// so resizing never needs a new layout and nothing jumps.
const CLOUD_W = 900;
const CLOUD_H = 380;
const FONT = 'Inter, ui-sans-serif, system-ui, sans-serif';

interface Placed {
  term: string;
  x: number;
  y: number;
  rotate: number;
  size: number;
}

// Seeded, so the same words always land in the same cloud.
function seeded(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A real word cloud (d3-cloud's spiral packing); click a word to filter the phrases below. */
export function WordCloud({ terms, active, onPick }: WordCloudProps) {
  const max = Math.max(...terms.map((t) => t.count), 1);
  const min = Math.min(...terms.map((t) => t.count), 1);
  const [placed, setPlaced] = useState<Placed[]>([]);
  const key = terms.map((t) => `${t.term}:${t.count}`).join('|');

  useEffect(() => {
    if (terms.length === 0) return undefined;
    const random = seeded(terms.length * 7 + 11);
    const sizeOf = (count: number) => {
      const share = max === min ? 0.25 : (Math.sqrt(count) - Math.sqrt(min)) / (Math.sqrt(max) - Math.sqrt(min));
      return Math.round(17 + share * 45 + random() * 5);
    };
    const words = [...terms]
      .sort((a, b) => b.count - a.count)
      .map((t) => ({ text: t.term, size: sizeOf(t.count) }));
    const layout = cloud<cloud.Word>()
      .size([CLOUD_W, CLOUD_H])
      .words(words)
      .padding(3)
      .spiral('archimedean')
      .rotate(() => (random() < 0.28 ? -90 : 0))
      .random(random)
      .font(FONT)
      .fontWeight(600)
      .fontSize((d) => d.size ?? 16)
      .on('end', (out) => {
        setPlaced(
          out.map((w) => ({
            term: w.text ?? '',
            x: w.x ?? 0,
            y: w.y ?? 0,
            rotate: w.rotate ?? 0,
            size: w.size ?? 16,
          })),
        );
      });
    layout.start();
    return () => {
      layout.stop();
    };
    // `key` stands for the terms: same words, same cloud.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  if (terms.length === 0) return null;
  const byTerm = new Map(terms.map((t) => [t.term, t]));
  const tones = (['negative', 'positive', 'mixed'] as Tone[]).filter((tone) =>
    terms.some((t) => t.tone === tone),
  );

  return (
    <figure className="flex flex-col gap-4 rounded-[14px] bg-paper-white px-4 py-5 shadow-hairline md:px-6">
      <svg
        viewBox={`${-CLOUD_W / 2} ${-CLOUD_H / 2} ${CLOUD_W} ${CLOUD_H}`}
        className="mx-auto block aspect-[900/380] w-full max-w-[900px]"
        role="group"
        aria-label="Words customers use most"
      >
        {placed.map((w) => {
          const t = byTerm.get(w.term);
          if (!t) return null;
          const selected = active === t.term;
          return (
            <text
              key={w.term}
              role="button"
              tabIndex={0}
              aria-pressed={selected}
              transform={`translate(${w.x} ${w.y}) rotate(${w.rotate})`}
              textAnchor="middle"
              onClick={() => onPick(selected ? null : t.term)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onPick(selected ? null : t.term);
                }
              }}
              className={cn('cursor-pointer outline-none transition-opacity hover:opacity-70', active && !selected && 'opacity-30')}
              style={{
                fontFamily: FONT,
                fontSize: w.size,
                fontWeight: 600,
                fill: COLOURS[t.tone],
                textDecoration: selected ? 'underline' : undefined,
              }}
            >
              <title>
                {`${t.count} phrase${t.count === 1 ? '' : 's'}\n${t.phrases.map((q) => `“${q}”`).join('\n')}`}
              </title>
              {w.term}
            </text>
          );
        })}
      </svg>
      <figcaption className="flex flex-col items-center gap-2 text-center">
        <span className="flex flex-wrap justify-center gap-4 text-[13px] text-graphite">
          {tones.map((tone) => (
            <span key={tone} className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLOURS[tone] }} />
              {tone === 'mixed' ? 'Mixed or neutral' : tone === 'negative' ? 'Mostly negative' : 'Mostly positive'}
            </span>
          ))}
        </span>
        <span className="text-[13px] text-smoke">
          Bigger means said more often; colour shows the tone. Click a word to see the phrases.
        </span>
      </figcaption>
    </figure>
  );
}
