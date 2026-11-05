import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { Feather, Film, GalleryHorizontal, Image as ImageIcon } from 'lucide-react';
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
import type { Concept, LanguagePhrase } from '../lib/api';
import { formatDate } from '../lib/format';
import {
  keys,
  useConcepts,
  useCreateJob,
  useJob,
  useLanguage,
  usePersonas,
} from '../lib/queries';

const FORMAT_ICON: Record<string, ReactNode> = {
  reel: <Film size={14} aria-hidden="true" />,
  carousel: <GalleryHorizontal size={14} aria-hidden="true" />,
};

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

function ConceptCard({ concept, phrases }: { concept: Concept; phrases: Map<string, LanguagePhrase> }) {
  const used = concept.phrase_ids.map((id) => phrases.get(id)).filter(Boolean) as LanguagePhrase[];
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="blue-tint" className="inline-flex items-center gap-1.5">
          {FORMAT_ICON[concept.format] ?? <ImageIcon size={14} aria-hidden="true" />}
          {capitalize(concept.format)}
        </Badge>
        {concept.persona_name ? (
          <Link to={`/personas/${concept.persona_id}`} className="text-[15px] italic text-signal-blue hover:underline">
            for {concept.persona_name}
          </Link>
        ) : null}
        <span className="ml-auto text-[13px] text-smoke">{formatDate(concept.created_at)}</span>
      </div>
      <h3 className="font-display text-[22px] leading-[1.25] tracking-[0.02em] text-ink-black">
        {concept.hook}
      </h3>
      <p className="whitespace-pre-line text-[17px] leading-[1.45] text-graphite">{concept.caption}</p>
      {concept.visual ? (
        <div className="rounded-[14px] bg-ash-mist px-4 py-3 text-[15px] leading-[1.4] text-graphite">
          <Eyebrow>The picture</Eyebrow>
          <p className="mt-1">{concept.visual}</p>
        </div>
      ) : null}
      {used.length > 0 ? (
        <div className="flex flex-col gap-1.5">
          <Eyebrow>Customer words it reuses</Eyebrow>
          <ul className="flex flex-wrap gap-2">
            {used.map((p) => (
              <li key={p.id} className="rounded-full border border-gilt/60 px-3 py-1 text-[14px] italic">
                “{p.text}”
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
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
        Nora reads your evidence for phrases customers actually used, then drafts Instagram ideas
        aimed at one person. Each run uses AI credits and takes a minute or two.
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
          Draft 3 concepts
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

export default function Scriptorium() {
  const languageQ = useLanguage();
  const conceptsQ = useConcepts();
  const [sentiment, setSentiment] = useState<string>('all');

  const phrases = useMemo(() => languageQ.data ?? [], [languageQ.data]);
  const byId = useMemo(() => new Map(phrases.map((p) => [p.id, p])), [phrases]);
  const sentiments = useMemo(
    () => [...new Set(phrases.map((p) => p.sentiment))].sort(),
    [phrases],
  );
  const shown = sentiment === 'all' ? phrases : phrases.filter((p) => p.sentiment === sentiment);
  const concepts = conceptsQ.data ?? [];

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
        {sentiments.length > 1 ? (
          <div className="flex flex-wrap gap-2">
            <FilterPill selected={sentiment === 'all'} onClick={() => setSentiment('all')}>
              All {phrases.length}
            </FilterPill>
            {sentiments.map((s) => (
              <FilterPill key={s} selected={sentiment === s} onClick={() => setSentiment(s)}>
                {capitalize(s)} {phrases.filter((p) => p.sentiment === s).length}
              </FilterPill>
            ))}
          </div>
        ) : null}
        {languageQ.isLoading ? (
          <Skeleton className="h-40 w-full" radius={22} />
        ) : languageQ.error ? (
          <ErrorState message="The language bank could not be loaded." onRetry={() => void languageQ.refetch()} />
        ) : shown.length === 0 ? (
          <p className="text-[17px] italic text-smoke">
            No phrases yet. Ask Nora to gather them from your evidence.
          </p>
        ) : (
          <div className="columns-1 gap-5 md:columns-2 lg:columns-3 [&>*]:mb-5 [&>*]:break-inside-avoid">
            {shown.map((phrase, i) => (
              <div key={phrase.id} style={{ ['--tilt' as string]: `${((i % 5) - 2) * 0.35}deg` }}>
                <PhraseSlip phrase={phrase} />
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Eyebrow>Concepts</Eyebrow>
          <PageTitle as="h2">Ideas for the feed</PageTitle>
          <p className="max-w-[640px] text-[17px] text-graphite">
            Instagram ideas aimed at one persona each. Test the hooks in Vera’s Observatory before
            you shoot anything.
          </p>
        </div>
        {conceptsQ.isLoading ? (
          <Skeleton className="h-60 w-full" radius={26} />
        ) : conceptsQ.error ? (
          <ErrorState message="Concepts could not be loaded." onRetry={() => void conceptsQ.refetch()} />
        ) : concepts.length === 0 ? (
          <p className="text-[17px] italic text-smoke">No concepts yet. Pick a persona above and ask Nora.</p>
        ) : (
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            {concepts.map((concept) => (
              <ConceptCard key={concept.id} concept={concept} phrases={byId} />
            ))}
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
    </PageShell>
  );
}
