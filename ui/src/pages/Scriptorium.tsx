import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { Feather, X } from 'lucide-react';
import {
  Badge,
  Card,
  ErrorState,
  Eyebrow,
  FilterPill,
  PageShell,
  PageTitle,
  PillButton,
  SelectInput,
  Skeleton,
} from '../components/ui';
import type { LanguagePhrase } from '../lib/api';
import {
  keys,
  useConcepts,
  useCreateJob,
  useJob,
  useLanguage,
  usePersonas,
  useStatus,
} from '../lib/queries';
import { Collabs } from '../world/Collabs';
import { NoraFeedback, PostGrid } from '../world/NoraPosts';
import { cloudTerms, WordCloud } from '../world/WordCloud';

function capitalize(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

// A phrase on a slip of paper: the customer's exact words, never rewritten.
function PhraseSlip({ phrase }: { phrase: LanguagePhrase }) {
  return (
    <figure className="flex flex-col gap-2 rounded-[6px] bg-paper-white px-5 py-4 shadow-hairline [transform:rotate(var(--tilt))]">
      <blockquote className="text-[20px] italic leading-[1.3] text-ink-black">“{phrase.text}”</blockquote>
      <figcaption className="flex flex-wrap items-center gap-2 text-[13px] text-smoke">
        <Badge variant={phrase.sentiment === 'positive' ? 'blue-tint' : 'neutral'}>
          {phrase.sentiment}
        </Badge>
        {phrase.segment_name ? <span>{phrase.segment_name}</span> : null}
        <span className="font-mono text-[11px]">from {phrase.evidence_id}</span>
      </figcaption>
    </figure>
  );
}

// Start one of Nora's jobs and refresh her shelves when it finishes.
function useNoraJob() {
  const client = useQueryClient();
  const create = useCreateJob();
  const [jobId, setJobId] = useState('');
  const job = useJob(jobId);
  const status = job.data?.status;
  useEffect(() => {
    if (status === 'completed') {
      void client.invalidateQueries({ queryKey: keys.language });
      void client.invalidateQueries({ queryKey: keys.concepts });
    }
  }, [status, client]);
  return {
    start: (argv: string[]) => create.mutate(argv, { onSuccess: (res) => setJobId(res.id) }),
    busy: create.isPending || status === 'running',
    status,
    error: create.error?.message ?? null,
    tail: job.data?.output_tail ?? '',
  };
}

function AskNora() {
  const personas = usePersonas('active').data ?? [];
  const [personaId, setPersonaId] = useState('');
  const job = useNoraJob();
  const chosen = personaId || personas[0]?.id || '';
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <Feather size={18} className="text-signal-blue" aria-hidden="true" />
        <Eyebrow>Ask Nora</Eyebrow>
      </div>
      <p className="text-[17px] text-graphite">
        Nora reads your evidence for phrases customers actually used, then writes post ideas aimed
        at one person, each drawn as a sketch of the scene. Add your own picture to any idea and it’s
        ready to post. Each run uses a little AI credit and takes a minute or two.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <PillButton variant="ghost" disabled={job.busy} onClick={() => job.start(['language', 'build'])}>
          Gather phrases
        </PillButton>
        <SelectInput
          aria-label="Persona to write for"
          value={chosen}
          onChange={(event) => setPersonaId(event.target.value)}
          className="min-w-[220px]"
        >
          {personas.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </SelectInput>
        <PillButton
          variant="primary"
          disabled={job.busy || !chosen}
          onClick={() => job.start(['concepts', 'generate', '--persona', chosen, '-n', '3'])}
        >
          Write 3 ideas
        </PillButton>
      </div>
      {job.busy ? <p className="text-[15px] italic text-smoke">Nora is writing…</p> : null}
      {job.status === 'completed' ? (
        <p className="text-[15px] italic text-signal-blue">Done. The shelves below are updated.</p>
      ) : null}
      {job.status === 'failed' || job.error ? (
        <pre className="max-h-40 overflow-auto rounded-[12px] bg-ash-mist p-3 text-[12px] whitespace-pre-wrap">
          {job.error ?? job.tail}
        </pre>
      ) : null}
    </Card>
  );
}

/** Nothing gathered yet: a nudge and the one button that fills the bank. */
function EmptyBank() {
  const job = useNoraJob();
  return (
    <div className="flex max-w-[720px] flex-col items-start gap-3 rounded-[14px] border border-dashed border-ink-black/20 bg-paper-white px-6 py-5">
      <p className="text-[19px] leading-[1.4] text-ink-black">
        Nora’s quill is ready. Say the word and she’ll pull your customers’ best lines straight from
        the evidence, word for word.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <PillButton variant="primary" disabled={job.busy} onClick={() => job.start(['language', 'build'])}>
          {job.busy ? 'Gathering…' : 'Gather their words'}
        </PillButton>
        <span className="text-[13px] text-smoke">Uses a little AI credit.</span>
      </div>
      {job.status === 'failed' || job.error ? (
        <pre className="max-h-40 w-full overflow-auto rounded-[12px] bg-ash-mist p-3 text-[12px] whitespace-pre-wrap">
          {job.error ?? job.tail}
        </pre>
      ) : null}
    </div>
  );
}

export default function Scriptorium() {
  const languageQ = useLanguage();
  const conceptsQ = useConcepts();
  const [sentiment, setSentiment] = useState<string>('all');
  const [allPhrases, setAllPhrases] = useState(false);

  const phrases = useMemo(() => languageQ.data ?? [], [languageQ.data]);
  const byId = useMemo(() => new Map(phrases.map((p) => [p.id, p])), [phrases]);
  const sentiments = useMemo(
    () => [...new Set(phrases.map((p) => p.sentiment))].sort(),
    [phrases],
  );
  const concepts = conceptsQ.data ?? [];
  const company = useStatus().data?.company ?? '';
  const brand = company.split(':')[0].trim() || 'yourbrand';
  const [term, setTerm] = useState<string | null>(null);
  const terms = useMemo(() => cloudTerms(phrases, brand), [phrases, brand]);
  const termIds = useMemo(
    () => new Set(terms.find((t) => t.term === term)?.phraseIds ?? []),
    [terms, term],
  );
  const shown = phrases.filter(
    (p) => (sentiment === 'all' || p.sentiment === sentiment) && (!term || termIds.has(p.id)),
  );

  return (
    <PageShell>
      <AskNora />

      <section className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Eyebrow>The language bank</Eyebrow>
          <PageTitle as="h2">In their own words</PageTitle>
          <p className="max-w-[640px] text-[17px] text-graphite">
            Every phrase is copied word for word from a source and checked against it. Nora writes
            only with these.
          </p>
        </div>
        {terms.length ? <WordCloud terms={terms} active={term} onPick={setTerm} /> : null}
        {sentiments.length > 1 || term ? (
          <div className="flex flex-wrap items-center gap-2">
            <FilterPill selected={sentiment === 'all'} onClick={() => setSentiment('all')}>
              All {phrases.length}
            </FilterPill>
            {sentiments.map((s) => (
              <FilterPill key={s} selected={sentiment === s} onClick={() => setSentiment(s)}>
                {capitalize(s)} {phrases.filter((p) => p.sentiment === s).length}
              </FilterPill>
            ))}
            {term ? (
              <button
                type="button"
                onClick={() => setTerm(null)}
                className="inline-flex items-center gap-1.5 rounded-[9px] bg-ink-black px-3 py-1.5 text-[13px] font-medium text-paper-white"
                aria-label={`Clear the word filter "${term}"`}
              >
                Containing “{term}” <X size={13} aria-hidden="true" />
              </button>
            ) : null}
          </div>
        ) : null}
        {languageQ.isLoading ? (
          <Skeleton className="h-40 w-full" radius={22} />
        ) : languageQ.error ? (
          <ErrorState message="The language bank could not be loaded." onRetry={() => void languageQ.refetch()} />
        ) : phrases.length === 0 ? (
          <EmptyBank />
        ) : shown.length === 0 ? (
          <p className="text-[17px] italic text-smoke">No phrases match these filters.</p>
        ) : (
          <div className="columns-1 gap-5 md:columns-2 lg:columns-3 [&>*]:mb-5 [&>*]:break-inside-avoid">
            {(allPhrases ? shown : shown.slice(0, 9)).map((phrase, i) => (
              <div key={phrase.id} style={{ ['--tilt' as string]: `${((i % 5) - 2) * 0.35}deg` }}>
                <PhraseSlip phrase={phrase} />
              </div>
            ))}
          </div>
        )}
        {shown.length > 9 ? (
          <button
            type="button"
            onClick={() => setAllPhrases((v) => !v)}
            className="self-start text-[16px] italic text-signal-blue hover:underline"
          >
            {allPhrases ? 'Show fewer' : `Show all ${shown.length} phrases`}
          </button>
        ) : null}
      </section>

      <section className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Eyebrow>Ideas</Eyebrow>
          <PageTitle as="h2">Ideas for the feed</PageTitle>
          <p className="max-w-[640px] text-[17px] text-graphite">
            Each idea is sketched so you can see it. Found a picture you like? Open the idea, add it,
            and Nora makes it ready to post. You can also tell her what to change.
          </p>
        </div>
        {conceptsQ.isLoading ? (
          <Skeleton className="h-60 w-full" radius={26} />
        ) : conceptsQ.error ? (
          <ErrorState message="Concepts could not be loaded." onRetry={() => void conceptsQ.refetch()} />
        ) : concepts.length === 0 ? (
          <p className="text-[17px] italic text-smoke">No ideas yet. Pick a persona above and ask Nora.</p>
        ) : (
          <div className="flex flex-col gap-5">
            <PostGrid concepts={concepts} brand={brand} phrases={byId} />
            <div className="w-full max-w-[880px]">
              <NoraFeedback />
            </div>
          </div>
        )}
        {concepts.length > 0 ? (
          <div>
            <Link to="/vera" className="text-[17px] italic text-signal-blue hover:underline">
              Take these hooks to Vera’s Observatory →
            </Link>
          </div>
        ) : null}
      </section>

      {/* Not animated in: a pinned corridor can't sit inside a transformed parent. */}
      <section data-no-reveal className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Eyebrow>Influencer collabs</Eyebrow>
          <PageTitle as="h2">Creators to work with</PageTitle>
          <p className="max-w-[640px] text-[17px] text-graphite">
            The kinds of creators worth working with, the top three in each, and a budget split
            across tiers. Open a creator for the full picture.
          </p>
        </div>
        <Collabs />
      </section>
    </PageShell>
  );
}
