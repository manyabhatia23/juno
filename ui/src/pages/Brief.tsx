import type { ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Badge,
  Card,
  EmptyState,
  Markdown,
  PageShell,
  PillButton,
  Skeleton,
} from '../components/ui';
import { ApiError } from '../lib/api';
import { useBriefLatest } from '../lib/queries';

function formatDate(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });
}

// Coerce an unknown meta value to an array length without assuming element shape.
function metaCount(value: unknown): number {
  return Array.isArray(value) ? value.length : 0;
}

// The deep-brief research trail: perspective/conversation counts, the evidence
// gaps the research could not resolve, and the number of unified sources.
function ResearchTrail({ meta }: { meta: Record<string, unknown> }) {
  const perspectives = metaCount(meta.perspectives);
  const conversations = metaCount(meta.conversations);
  const sources = metaCount(meta.citations);
  const gaps = Array.isArray(meta.evidence_gaps)
    ? meta.evidence_gaps.filter((gap): gap is string => typeof gap === 'string')
    : [];

  return (
    <Card radius={26} className="flex max-w-[720px] flex-col gap-5">
      <span className="text-[12px] font-medium uppercase tracking-[-0.24px] text-smoke">
        Research trail
      </span>
      <div className="flex flex-wrap gap-8">
        <div className="flex flex-col gap-1">
          <span className="text-[12px] uppercase tracking-[-0.24px] text-smoke">Perspectives</span>
          <span className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            {perspectives}
          </span>
        </div>
        <div className="flex flex-col gap-1">
          <span className="text-[12px] uppercase tracking-[-0.24px] text-smoke">Conversations</span>
          <span className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            {conversations}
          </span>
        </div>
        <div className="flex flex-col gap-1">
          <span className="text-[12px] uppercase tracking-[-0.24px] text-smoke">Sources</span>
          <span className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            {sources}
          </span>
        </div>
      </div>
      {gaps.length > 0 ? (
        <div className="flex flex-col gap-2">
          <span className="text-[12px] uppercase tracking-[-0.24px] text-smoke">Evidence gaps</span>
          <div className="flex flex-wrap gap-2">
            {gaps.map((gap) => (
              <Badge key={gap} variant="neutral">
                {gap}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}
    </Card>
  );
}

export default function Brief() {
  const navigate = useNavigate();
  const briefQ = useBriefLatest();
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
      <div className="flex flex-col items-start gap-4">
        <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
          Something went sideways
        </h1>
        <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-graphite">
          The brief could not be loaded. Check that the Agora backend is running, then try again.
        </p>
        <PillButton variant="ghost" onClick={() => void briefQ.refetch()}>
          Try again
        </PillButton>
      </div>
    );
  } else {
    const brief = briefQ.data;
    const mode = typeof brief.meta.mode === 'string' ? brief.meta.mode : '';
    const seedId = typeof brief.meta.seed_id === 'string' ? brief.meta.seed_id : '';
    content = (
      <>
        <header className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-4">
            <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
              {brief.company}
            </h1>
            {mode ? <Badge variant="neutral">{mode}</Badge> : null}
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
        {mode === 'deep' ? <ResearchTrail meta={brief.meta} /> : null}
        <Markdown>{brief.markdown}</Markdown>
      </>
    );
  }

  return <PageShell>{content}</PageShell>;
}
