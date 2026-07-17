import { Link } from 'react-router-dom';
import { useStudies } from '../lib/queries';
import type { StudySummary } from '../lib/api';
import { Badge, Card, EmptyState, PageShell, PillButton, Skeleton } from '../components/ui';

// Map a study run status to its canon badge. completed reads as the single
// chromatic accent, running stays neutral but pulses, failed is an outlined
// ghost pill. No red/green semantics anywhere.
function StatusBadge({ status }: { status: string }) {
  switch (status) {
    case 'completed':
      return <Badge variant="blue-tint">completed</Badge>;
    case 'running':
      return (
        <Badge variant="neutral" className="animate-pulse">
          running
        </Badge>
      );
    case 'failed':
      return <Badge variant="outline">failed</Badge>;
    default:
      return <Badge variant="neutral">{status}</Badge>;
  }
}

function formatDate(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

function StudyCard({ study }: { study: StudySummary }) {
  return (
    <Link to={`/studies/${study.id}`} className="block">
      <Card radius={26} className="transition-shadow hover:shadow-hairline">
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="neutral">{study.kind}</Badge>
            <StatusBadge status={study.status} />
            {study.has_report ? <Badge variant="blue-tint">Reported</Badge> : null}
          </div>
          <p className="text-[16px] font-semibold leading-[1.35] tracking-[-0.32px] text-ink-black">
            {study.goal}
          </p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] leading-[1.2] tracking-[-0.24px] text-smoke">
            <span>{formatDate(study.created_at)}</span>
            <span>
              {study.persona_count} {study.persona_count === 1 ? 'persona' : 'personas'}
            </span>
            <span>
              {study.transcript_count}{' '}
              {study.transcript_count === 1 ? 'transcript' : 'transcripts'}
            </span>
          </div>
        </div>
      </Card>
    </Link>
  );
}

export default function Studies() {
  const { data, isLoading, isError, refetch } = useStudies();

  return (
    <PageShell>
      <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        Studies
      </h1>

      {isLoading ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-40 w-full" radius={26} />
          <Skeleton className="h-40 w-full" radius={26} />
          <Skeleton className="h-40 w-full" radius={26} />
        </div>
      ) : isError ? (
        <div className="flex flex-col items-start gap-4 py-8">
          <h2 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            We could not load the studies
          </h2>
          <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            The panel is quiet for a moment. Try the request again.
          </p>
          <PillButton variant="ghost" onClick={() => void refetch()}>
            Retry
          </PillButton>
        </div>
      ) : !data || data.length === 0 ? (
        <EmptyState
          title="No studies yet"
          body="Run a panel study to gather transcripts, themes, and a report. Once a study completes it will appear here."
        />
      ) : (
        <div className="flex flex-col gap-4">
          {data.map((study) => (
            <StudyCard key={study.id} study={study} />
          ))}
        </div>
      )}
    </PageShell>
  );
}
