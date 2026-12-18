import { useMemo, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Eyebrow,
  PageShell,
  PageTitle,
  PillButton,
  Skeleton,
  TextInput,
} from '../components/ui';
import { cn } from '../lib/cn';
import { useABTest, useABTests, useConcepts, useLanguage, usePersonas, useRunABTest, usePanelWall } from '../lib/queries';
import type { ABResult, ABVariantResult, WallResult } from '../lib/api';

const MIN_VARIANTS = 2;
const MAX_VARIANTS = 5;
const LETTERS = ['A', 'B', 'C', 'D', 'E'];
const RECENT_TESTS = 8;

function fmt(value: number | null): string {
  return value === null ? 'n/a' : value.toFixed(2);
}

function RankingTable({ result }: { result: ABResult }) {
  return (
    <Card radius={26} className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-left text-[14px] tracking-[-0.28px]">
        <thead>
          <tr className="text-smoke">
            <th className="py-2 pr-3 font-medium">Rank</th>
            <th className="py-2 pr-3 font-medium">Variant</th>
            <th className="py-2 pr-3 font-medium">Score /5</th>
            <th className="py-2 pr-3 font-medium">Disagreement</th>
            <th className="py-2 pr-3 font-medium">Would share</th>
            <th className="py-2 font-medium">Puts off</th>
          </tr>
        </thead>
        <tbody>
          {result.results.map((row) => (
            <tr key={row.letter} className="border-t border-ash-mist align-top text-ink-black">
              <td className="py-2 pr-3 font-semibold">{row.rank ?? '-'}</td>
              <td className="max-w-[260px] py-2 pr-3">
                <span className="font-semibold">{row.letter}</span>{' '}
                <span className="text-graphite">{row.text}</span>
              </td>
              <td className="py-2 pr-3">{fmt(row.mean)}</td>
              <td className="py-2 pr-3">{fmt(row.spread)}</td>
              <td className="py-2 pr-3">
                {row.share_count} of {row.n}
              </td>
              <td className="py-2">{row.alienates.length ? row.alienates.join(', ') : 'none'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function VariantCard({ row }: { row: ABVariantResult }) {
  const objections = [...row.objections].sort((a, b) => a.score - b.score);
  return (
    <Card radius={22} className={cn('flex flex-col gap-3', row.rank === 1 && 'shadow-glow')}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[16px] font-semibold tracking-[-0.32px] text-ink-black">
          Variant {row.letter}
        </span>
        <Badge variant={row.rank === 1 ? 'blue-tint' : 'neutral'}>
          {row.rank === null ? 'Unranked' : `Rank ${row.rank}`}
        </Badge>
      </div>
      <p className="whitespace-pre-wrap text-[15px] leading-[1.4] tracking-[-0.3px] text-ink-black">
        {row.text}
      </p>
      <p className="text-[13px] leading-[1.4] tracking-[-0.26px] text-graphite">
        Mean {fmt(row.mean)} / 5, spread {fmt(row.spread)}, {row.share_count} of {row.n} would
        share.
      </p>
      {row.alienates.length > 0 ? (
        <p className="text-[13px] leading-[1.4] tracking-[-0.26px] text-ink-black">
          <span className="font-semibold">Alienates: </span>
          {row.alienates.join(', ')}
        </p>
      ) : null}
      {objections.length > 0 ? (
        <div className="flex flex-col gap-1.5">
          <Eyebrow>Objections</Eyebrow>
          <ul className="flex flex-col gap-1.5">
            {objections.map((item) => (
              <li
                key={`${item.persona}-${item.text}`}
                className="text-[13px] leading-[1.4] tracking-[-0.26px] text-graphite"
              >
                <span className="font-semibold text-ink-black">{item.persona}</span> (
                {item.score}): {item.text}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}

function ResultView({ result }: { result: ABResult }) {
  const { readiness } = result;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <PageTitle as="h2">{result.label}</PageTitle>
        <p className="text-[14px] leading-[1.5] tracking-[-0.28px] text-graphite">
          Decision-readiness: <span className="font-semibold">{readiness.label}</span> (
          {readiness.breadth} of {readiness.panel_size} personas gave usable ratings).{' '}
          {readiness.cap_reason}
        </p>
      </div>
      <RankingTable result={result} />
      <p className="text-[13px] leading-[1.5] text-graphite">
        <span className="font-semibold text-ink-black">How to read this: </span>
        Score is how likely customers say they are to act on it, from 1 (puts me off) to 5 (I’d act on it). Disagreement is how split they are: 0 means they all agree, and above 1 means it divides people. Would share is how many would pass it on. Puts off is anyone who scored it 2 or lower.
      </p>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
        {result.results.map((row) => (
          <VariantCard key={row.letter} row={row} />
        ))}
      </div>
      <p className="text-[12px] leading-[1.5] tracking-[-0.24px] text-smoke">
        This is a relative ranking by a synthetic panel of AI personas, not a prediction of how any
        variant will perform in the market. Use it to choose which variants deserve a real test.
      </p>
    </div>
  );
}

interface Option {
  text: string;
  kind: string;
}

/** What the team has already written or heard, ready to click instead of retype. */
function useResearchOptions(): { title: string; items: Option[] }[] {
  const concepts = useConcepts().data ?? [];
  const phrases = useLanguage().data ?? [];
  return useMemo(() => {
    const unique = (texts: string[]) => [...new Set(texts.map((t) => t.trim()).filter(Boolean))];
    const groups = [
      { title: 'Post ideas', kind: 'Hook', texts: unique(concepts.map((c) => c.hook)) },
      { title: 'Captions', kind: 'Caption', texts: unique(concepts.map((c) => c.caption)) },
      { title: 'In customers’ words', kind: 'Phrase', texts: unique(phrases.map((p) => p.text)).slice(0, 12) },
    ];
    return groups
      .filter((g) => g.texts.length)
      .map((g) => ({ title: g.title, items: g.texts.map((text) => ({ text, kind: g.kind })) }));
  }, [concepts, phrases]);
}

/** Click things you've researched to choose them; type anything else below. */
function Picker({
  picked,
  onToggle,
  onAdd,
  full,
  placeholder,
  disabled,
}: {
  picked: string[];
  onToggle: (text: string) => void;
  onAdd: (text: string) => void;
  full: boolean;
  placeholder: string;
  disabled: boolean;
}) {
  const groups = useResearchOptions();
  const [own, setOwn] = useState('');
  return (
    <div className="flex flex-col gap-4">
      {groups.length ? (
        groups.map((group) => (
          <div key={group.title} className="flex flex-col gap-2">
            <Eyebrow>{group.title}</Eyebrow>
            <div className="flex flex-wrap gap-2">
              {group.items.map((item) => {
                const on = picked.includes(item.text);
                return (
                  <button
                    key={item.text}
                    type="button"
                    aria-pressed={on}
                    disabled={disabled || (full && !on)}
                    onClick={() => onToggle(item.text)}
                    className={cn(
                      'max-w-full rounded-[12px] px-3 py-2 text-left text-[14px] leading-[1.35] ring-1 transition-colors disabled:opacity-40',
                      on ? 'bg-ink-black text-paper-white ring-ink-black' : 'bg-paper-white text-ink-black ring-ink-black/15 hover:ring-ink-black/40',
                    )}
                  >
                    {item.text}
                  </button>
                );
              })}
            </div>
          </div>
        ))
      ) : (
        <p className="text-[14px] text-smoke">Nothing to pick yet. Once Nora writes post ideas they’ll appear here.</p>
      )}
      <div className="flex flex-col gap-2">
        <Eyebrow>Or write your own</Eyebrow>
        <div className="flex gap-2">
          <TextInput value={own} onChange={(event) => setOwn(event.target.value)} placeholder={placeholder} disabled={disabled || full} />
          <PillButton
            variant="ghost"
            disabled={disabled || full || !own.trim()}
            onClick={() => {
              onAdd(own.trim());
              setOwn('');
            }}
          >
            Add
          </PillButton>
        </div>
      </div>
    </div>
  );
}

function WallView({ result }: { result: WallResult }) {
  return (
    <div className="flex flex-col gap-3">
      <PageTitle as="h2">How it landed</PageTitle>
      <p className="text-[15px] text-graphite">“{result.concept}”</p>
      <p className="text-[15px] font-medium text-ink-black">
        {result.summary.would_share} of {result.summary.responded} would share it.
      </p>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {result.reactions.map((reaction) => (
          <Card key={reaction.persona_id} radius={22} className="flex flex-col gap-1.5">
            <span className="text-[15px] font-semibold text-ink-black">{reaction.persona_name}</span>
            {reaction.reaction ? <p className="text-[14px] leading-[1.45] text-graphite">{reaction.reaction}</p> : null}
            {reaction.objection ? (
              <p className="text-[14px] leading-[1.45] text-graphite">
                <span className="font-semibold text-ink-black">What puts them off: </span>
                {reaction.objection}
              </p>
            ) : null}
          </Card>
        ))}
      </div>
      <p className="text-[12px] leading-[1.5] text-smoke">
        These are AI customers built from the research. Use this to sharpen an idea before testing it on real people.
      </p>
    </div>
  );
}

function IdeaTester() {
  const wall = usePanelWall();
  const [idea, setIdea] = useState('');
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <p className="text-[15px] leading-[1.45] text-graphite">
        Got one idea, not a choice between options? Pick or write it, and each customer tells you honestly what they think.
      </p>
      <Picker
        picked={idea ? [idea] : []}
        onToggle={(text) => setIdea((now) => (now === text ? '' : text))}
        onAdd={setIdea}
        full={false}
        placeholder="Describe your idea, e.g. A bundle for gifting"
        disabled={wall.isPending}
      />
      {idea ? (
        <p className="rounded-[12px] bg-ash-mist px-3 py-2 text-[14px] text-ink-black">
          <span className="font-semibold">Testing: </span>
          {idea}
        </p>
      ) : null}
      <div className="flex items-center justify-end gap-3">
        <span className="text-[12px] text-smoke">Uses AI credits.</span>
        <PillButton variant="primary" disabled={!idea || wall.isPending} onClick={() => wall.mutate({ concept: idea, persona_ids: [] })}>
          {wall.isPending ? 'Asking your customers...' : 'Test this idea'}
        </PillButton>
      </div>
      {wall.isError ? <ErrorState className="py-0" message={`The test did not finish: ${wall.error.message}`} /> : null}
      {wall.isPending ? <Skeleton className="h-48 w-full" radius={22} /> : null}
      {!wall.isPending && wall.data?.kind === 'wall' ? <WallView result={wall.data.result} /> : null}
    </Card>
  );
}

export default function Vera() {
  const personasQuery = usePersonas('active');
  const testsQuery = useABTests();
  const run = useRunABTest();

  // A hook sent from Nora's posts arrives as ?variant=... and starts picked.
  const [searchParams] = useSearchParams();
  const [mode, setMode] = useState<'compare' | 'idea'>('compare');
  const [picked, setPicked] = useState<string[]>(() => {
    const sent = searchParams.get('variant');
    return sent ? [sent] : [];
  });
  const [shownId, setShownId] = useState<string | null>(null);
  const shown = useABTest(shownId);

  const personaCount = personasQuery.data?.length ?? 0;
  const canRun = !run.isPending && picked.length >= MIN_VARIANTS && personaCount > 0;

  function toggle(text: string) {
    setPicked((now) => (now.includes(text) ? now.filter((t) => t !== text) : now.length < MAX_VARIANTS ? [...now, text] : now));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!canRun) return;
    run.mutate({ variants: picked, persona_ids: [], label: 'A/B test' }, { onSuccess: (test) => setShownId(test.id) });
  }

  if (personasQuery.isLoading) {
    return (
      <PageShell>
        <Skeleton className="h-48 w-full" radius={26} />
      </PageShell>
    );
  }

  if (personasQuery.isError) {
    return (
      <PageShell>
        <ErrorState
          message="Personas could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void personasQuery.refetch()}
        />
      </PageShell>
    );
  }

  if (personaCount === 0) {
    return (
      <PageShell>
        <EmptyState
          title="No active personas yet"
          body="Generate personas first (agora personas generate), then test your variants here."
        />
      </PageShell>
    );
  }

  const tests = testsQuery.data ?? [];

  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[1040px] flex-col gap-5">
        <div className="flex flex-col gap-2">
          <PageTitle>Vera’s testing room</PageTitle>
          <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            Try your ideas on your {personaCount} AI customers before you spend anything on them.{' '}
            <Link to="/vera/experiments/sample" className="font-medium text-signal-blue">
              View a sample experiment
            </Link>
          </p>
        </div>

        <div className="flex flex-wrap gap-2" role="group" aria-label="What to test">
          {(
            [
              ['compare', 'Compare options'],
              ['idea', 'Test one idea'],
            ] as const
          ).map(([id, text]) => (
            <button
              key={id}
              type="button"
              aria-pressed={mode === id}
              onClick={() => setMode(id)}
              className={cn(
                'rounded-full px-4 py-1.5 text-[14px] transition-colors',
                mode === id ? 'bg-ink-black text-paper-white' : 'bg-paper-white text-graphite shadow-hairline hover:text-ink-black',
              )}
            >
              {text}
            </button>
          ))}
        </div>

        {mode === 'idea' ? (
          <IdeaTester />
        ) : (
          <>
        <Card radius={26}>
          <form onSubmit={submit} className="flex flex-col gap-4">
            <p className="text-[15px] leading-[1.45] text-graphite">
              Click 2 to 5 things to put head to head. Every customer scores each one from 1 to 5 and says what puts them off.
            </p>
            <Picker
              picked={picked}
              onToggle={toggle}
              onAdd={(text) => setPicked((now) => (now.includes(text) || now.length >= MAX_VARIANTS ? now : [...now, text]))}
              full={picked.length >= MAX_VARIANTS}
              placeholder="A caption, headline or ad line"
              disabled={run.isPending}
            />
            {picked.length ? (
              <ol className="flex flex-col gap-1.5 rounded-[14px] bg-ash-mist p-3">
                {picked.map((text, index) => (
                  <li key={text} className="flex items-start gap-2.5 text-[14px] leading-[1.35] text-ink-black">
                    <span className="font-semibold">{LETTERS[index]}</span>
                    <span className="min-w-0 flex-1">{text}</span>
                    <button type="button" onClick={() => toggle(text)} className="shrink-0 text-[12px] text-smoke hover:text-ink-black">
                      Remove
                    </button>
                  </li>
                ))}
              </ol>
            ) : null}
            <div className="flex flex-wrap items-center justify-end gap-3">
              <span className="text-[12px] text-smoke">Uses AI credits.</span>
              <PillButton type="submit" variant="primary" disabled={!canRun}>
                {run.isPending ? 'Your customers are scoring...' : picked.length >= MIN_VARIANTS ? `Test ${picked.length} options` : 'Pick at least 2'}
              </PillButton>
            </div>
          </form>
          {run.isError ? (
            <ErrorState className="py-0" message={`The test did not finish: ${run.error.message}`} />
          ) : null}
        </Card>

        {run.isPending || (shownId && shown.isLoading) ? (
          <Skeleton className="h-64 w-full" radius={26} />
        ) : null}
        {!run.isPending && shown.data ? <ResultView result={shown.data.result} /> : null}
          </>
        )}

        {tests.length > 0 ? (
          <div className="flex flex-col gap-2">
            <Eyebrow>Earlier tests</Eyebrow>
            {tests.slice(0, RECENT_TESTS).map((test) => (
              <Card
                key={test.id}
                radius={22}
                interactive
                role="button"
                tabIndex={0}
                onClick={() => setShownId(test.id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') setShownId(test.id);
                }}
                className={cn(
                  'flex items-center justify-between gap-3 py-3',
                  test.id === shownId && 'shadow-glow',
                )}
              >
                <span className="truncate text-[14px] tracking-[-0.28px] text-ink-black">
                  {test.label}
                </span>
                <Badge variant="neutral">{test.variants.length} variants</Badge>
              </Card>
            ))}
          </div>
        ) : null}
      </div>
    </PageShell>
  );
}
