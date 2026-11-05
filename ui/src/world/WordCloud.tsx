// What customers keep saying, at a glance: the most-used words and two-word
// phrases in the language bank, sized by how often they appear and coloured by
// the tone of the phrases they appear in. Counting happens here, in code.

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
export function cloudTerms(phrases: LanguagePhrase[], brand: string, limit = 30): CloudTerm[] {
  const brandWords = new Set(tokens(brand));
  const keep = (w: string) => w.length >= 3 && !STOPWORDS.has(w) && !brandWords.has(w) && !/^\d+$/.test(w);
  const words = new Map<string, Set<string>>();
  const pairs = new Map<string, Set<string>>();
  const sentimentById = new Map(phrases.map((p) => [p.id, p.sentiment]));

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
    terms.push({ term: pair, count: ids.size, tone: 'mixed', phraseIds: [...ids] });
    for (const part of pair.split(' ')) {
      if ((words.get(part)?.size ?? 0) <= ids.size) absorbed.add(part);
    }
  }
  for (const [word, ids] of words) {
    if (absorbed.has(word)) continue;
    terms.push({ term: word, count: ids.size, tone: 'mixed', phraseIds: [...ids] });
  }
  // Repeated terms first; one-off words only fill the gaps, longest (most
  // specific) first, so a small bank does not become a wall of trivia.
  const repeated = terms.filter((t) => t.count >= 2).sort((a, b) => b.count - a.count);
  const once = terms
    .filter((t) => t.count < 2)
    .sort((a, b) => b.term.length - a.term.length || a.term.localeCompare(b.term));
  const fill = Math.max(0, Math.min(limit, Math.max(16, repeated.length)) - repeated.length);
  return [...repeated, ...once.slice(0, fill)]
    .slice(0, limit)
    .map((t) => ({ ...t, tone: toneOf(t.phraseIds.map((id) => sentimentById.get(id) ?? '')) }));
}

interface WordCloudProps {
  terms: CloudTerm[];
  active: string | null;
  onPick: (term: string | null) => void;
}

/** A tidy, centred flow of terms; click one to filter the phrases below. */
export function WordCloud({ terms, active, onPick }: WordCloudProps) {
  if (terms.length === 0) return null;
  const max = Math.max(...terms.map((t) => t.count));
  const min = Math.min(...terms.map((t) => t.count));
  const size = (count: number) => {
    if (max === min) return 24;
    const share = (Math.sqrt(count) - Math.sqrt(min)) / (Math.sqrt(max) - Math.sqrt(min));
    return Math.round(15 + share * 29);
  };
  // Biggest terms in the middle, smaller ones fanning out to both sides.
  const ordered: CloudTerm[] = [];
  terms.forEach((t, i) => (i % 2 ? ordered.unshift(t) : ordered.push(t)));
  const tones = (['negative', 'positive', 'mixed'] as Tone[]).filter((tone) =>
    terms.some((t) => t.tone === tone),
  );

  return (
    <figure className="flex flex-col gap-4 rounded-[14px] bg-paper-white px-6 py-7 shadow-hairline">
      <ul className="mx-auto flex max-w-[900px] flex-wrap items-baseline justify-center gap-x-5 gap-y-2">
        {ordered.map((t, i) => {
          const selected = active === t.term;
          return (
            <li key={t.term} style={{ transform: `translateY(${(i % 3) - 1}px)` }}>
              <button
                type="button"
                onClick={() => onPick(selected ? null : t.term)}
                title={`${t.count} phrase${t.count === 1 ? '' : 's'}`}
                aria-pressed={selected}
                className={cn(
                  'rounded-[6px] px-1 leading-[1.15] transition-opacity hover:opacity-70',
                  'focus-visible:outline-2 focus-visible:outline-offset-2',
                  selected && 'bg-ink-black/5 underline decoration-2 underline-offset-4',
                  active && !selected && 'opacity-40',
                )}
                style={{
                  fontSize: size(t.count),
                  color: COLOURS[t.tone],
                  fontWeight: t.count === max ? 600 : 500,
                }}
              >
                {t.term}
              </button>
            </li>
          );
        })}
      </ul>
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
          Sized by how often customers use the word; colour shows the tone of the phrases it appears in.
        </span>
      </figcaption>
    </figure>
  );
}
