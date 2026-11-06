import { useState, type ReactNode } from 'react';
import { Download } from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Eyebrow,
  FilterPill,
  PageShell,
  PageTitle,
  Skeleton,
  StatCapsule,
} from '../components/ui';
import { ApiError, exportUrls } from '../lib/api';
import { formatDate } from '../lib/format';
import { humanizeBriefMode } from '../lib/labels';
import { useBriefLatest, useDeck } from '../lib/queries';
import { DeckViewer } from '../world/Deck';
import { DraftMissing, RedrawMap } from '../world/DeckFrameworks';
import { BriefReader } from '../world/BriefReader';

// Coerce an unknown meta value to an array length without assuming element shape.
function metaCount(value: unknown): number {
  return Array.isArray(value) ? value.length : 0;
}

// The deep-brief research trail: perspective/conversation counts, the evidence
// gaps the research could not resolve, and the number of unified sources.
// Renders nothing when the meta carries no provenance at all: a wall of serif
// zeros on the evidence page would announce "no evidence".
function ResearchTrail({ meta }: { meta: Record<string, unknown> }) {
  const perspectives = metaCount(meta.perspectives);
  const conversations = metaCount(meta.conversations);
  const sources = metaCount(meta.citations);
  const gaps = Array.isArray(meta.evidence_gaps)
    ? meta.evidence_gaps.filter((gap): gap is string => typeof gap === 'string')
    : [];

  if (perspectives === 0 && conversations === 0 && sources === 0 && gaps.length === 0) {
    return null;
  }

  return (
    <Card radius={26} className="flex max-w-[720px] flex-col gap-5">
      <Eyebrow>Research trail</Eyebrow>
      <div className="flex flex-wrap gap-8">
        <StatCapsule label="Perspectives" value={perspectives} />
        <StatCapsule label="Conversations" value={conversations} />
        <StatCapsule label="Sources" value={sources} />
      </div>
      {gaps.length > 0 ? (
        <div className="flex flex-col gap-2">
          <Eyebrow>Evidence gaps</Eyebrow>
          <ul className="flex list-disc flex-col gap-2 pl-5 text-[16px] leading-[1.4] text-graphite marker:text-smoke">
            {gaps.map((gap) => (
              <li key={gap}>{gap}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}

export default function Brief() {
  const navigate = useNavigate();
  const briefQ = useBriefLatest();
  const deckQ = useDeck();
  const [params] = useSearchParams();
  const [view, setView] = useState<'deck' | 'text'>(params.get('view') === 'text' ? 'text' : 'deck');
  const notFound = briefQ.error instanceof ApiError && briefQ.error.status === 404;

  let content: ReactNode;
  if (briefQ.isLoading) {
    content = (
      <>
        <Skeleton className="h-12 w-80" radius={12} />
        <Skeleton className="h-[480px] w-full max-w-[720px]" radius={22} />
      </>
    );
  } else if (notFound) {
    content = (
      <EmptyState
        title="No brief yet"
        body="Run the pipeline to synthesize the first market brief for this project."
        cta={{ label: 'Run pipeline', onClick: () => navigate('/run') }}
      />
    );
  } else if (briefQ.error || !briefQ.data) {
    content = (
      <ErrorState
        message="The brief could not be loaded. Check that the Agora backend is running, then try again."
        onRetry={() => void briefQ.refetch()}
      />
    );
  } else {
    const brief = briefQ.data;
    const mode = typeof brief.meta.mode === 'string' ? brief.meta.mode : '';
    const seedId = typeof brief.meta.seed_id === 'string' ? brief.meta.seed_id : '';
    content = (
      <>
        <header className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-4">
            <PageTitle>{brief.company}</PageTitle>
            {mode ? <Badge variant="neutral">{humanizeBriefMode(mode)}</Badge> : null}
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-[12px] tracking-[-0.24px] text-smoke">
              {formatDate(brief.created_at)}
            </span>
            {seedId ? (
              <span className="text-[12px] tracking-[-0.24px] text-smoke">
                deepened from {seedId}
              </span>
            ) : null}
          </div>
        </header>
        <div className="flex flex-wrap items-center gap-2">
          <FilterPill selected={view === 'deck'} onClick={() => setView('deck')}>
            Presentation
          </FilterPill>
          <FilterPill selected={view === 'text'} onClick={() => setView('text')}>
            Full brief
          </FilterPill>
          <a
            href={exportUrls.brief}
            className="ml-auto inline-flex items-center gap-1.5 text-[15px] italic text-signal-blue hover:underline"
          >
            <Download size={14} aria-hidden="true" /> Word document
          </a>
        </div>
        {view === 'deck' ? (
          deckQ.data && deckQ.data.slides.length > 0 ? (
            <>
              <DraftMissing
                missing={deckQ.data.missing_frameworks ?? []}
                product={deckQ.data.company ?? brief.company}
              />
              <RedrawMap deck={deckQ.data} product={deckQ.data.company ?? brief.company} />
              <DeckViewer deck={deckQ.data} />
            </>
          ) : deckQ.isLoading ? (
            <Skeleton className="aspect-video w-full" radius={24} />
          ) : (
            <ErrorState message="The presentation could not be built." onRetry={() => void deckQ.refetch()} />
          )
        ) : (
          <div className="flex flex-col gap-10">
            <BriefReader markdown={brief.markdown} deck={deckQ.data} />
            {mode === 'deep' ? <ResearchTrail meta={brief.meta} /> : null}
          </div>
        )}
      </>
    );
  }

  return <PageShell>{content}</PageShell>;
}
