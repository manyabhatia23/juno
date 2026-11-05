import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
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
  TextArea,
  TextInput,
} from '../components/ui';
import { cn } from '../lib/cn';
import { useABTest, useABTests, usePersonas, useRunABTest } from '../lib/queries';
import type { ABResult, ABVariantResult } from '../lib/api';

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
            <th className="py-2 pr-3 font-medium">Mean</th>
            <th className="py-2 pr-3 font-medium">Spread</th>
            <th className="py-2 pr-3 font-medium">Would share</th>
            <th className="py-2 font-medium">Alienates</th>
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

export default function Vera() {
  const personasQuery = usePersonas('active');
  const testsQuery = useABTests();
  const run = useRunABTest();

  // A hook sent from Nora's posts arrives as ?variant=... and fills the first box.
  const [searchParams] = useSearchParams();
  const [variants, setVariants] = useState<string[]>(() => [searchParams.get('variant') ?? '', '']);
  const [label, setLabel] = useState('');
  const [shownId, setShownId] = useState<string | null>(null);
  const shown = useABTest(shownId);

  const filled = variants.map((v) => v.trim()).filter(Boolean);
  const personaCount = personasQuery.data?.length ?? 0;
  const canRun = !run.isPending && filled.length >= MIN_VARIANTS && personaCount > 0;

  function update(index: number, value: string) {
    setVariants((previous) => previous.map((v, i) => (i === index ? value : v)));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!canRun) return;
    run.mutate(
      { variants: filled, persona_ids: [], label: label.trim() || 'A/B test' },
      { onSuccess: (test) => setShownId(test.id) },
    );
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
          <PageTitle>Vera: A/B test</PageTitle>
          <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            Write 2 to 5 versions of a message. All {personaCount} active personas score each one
            from 1 to 5 and say what puts them off.
          </p>
        </div>

        <Card radius={26}>
          <form onSubmit={submit} className="flex flex-col gap-4">
            <TextInput
              value={label}
              onChange={(event) => setLabel(event.target.value)}
              placeholder="Name this test (optional), e.g. Launch caption"
              disabled={run.isPending}
            />
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
              {variants.map((value, index) => (
                <div key={LETTERS[index]} className="flex flex-col gap-1.5">
                  <div className="flex items-center justify-between">
                    <Eyebrow>Variant {LETTERS[index]}</Eyebrow>
                    {variants.length > MIN_VARIANTS ? (
                      <button
                        type="button"
                        onClick={() => setVariants((prev) => prev.filter((_, i) => i !== index))}
                        disabled={run.isPending}
                        className="text-[12px] tracking-[-0.24px] text-smoke hover:text-ink-black"
                      >
                        Remove
                      </button>
                    ) : null}
                  </div>
                  <TextArea
                    rows={4}
                    value={value}
                    onChange={(event) => update(index, event.target.value)}
                    placeholder="Caption, headline, or ad copy"
                    disabled={run.isPending}
                  />
                </div>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <PillButton
                variant="ghost"
                onClick={() => setVariants((prev) => [...prev, ''])}
                disabled={run.isPending || variants.length >= MAX_VARIANTS}
              >
                Add a variant
              </PillButton>
              <PillButton type="submit" variant="primary" disabled={!canRun}>
                {run.isPending ? 'Personas are scoring...' : `Test ${filled.length} variants`}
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
