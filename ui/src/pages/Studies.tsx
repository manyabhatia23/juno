import { Link } from 'react-router-dom';
import { useStudies } from '../lib/queries';
import type { StudySummary } from '../lib/api';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  PageShell,
  PageTitle,
  Skeleton,
  StatusBadge,
} from '../components/ui';
import { formatDate } from '../lib/format';
import { humanizeKind } from '../lib/labels';

// List card: kind chip plus a status chip only while something is in flight or
// broken (running/failed). Completed is the steady state and needs no chip; the
// report lives in the detail view, so no "Reported" chip either. Keeps mature
// cards from stacking two blue chips ahead of their own title.
function StudyCard({ study }: { study: StudySummary }) {
  const showStatus = study.status === 'running' || study.status === 'failed';
  return (
    <Link to={`/studies/${study.id}`} className="block">
      <Card radius={26} interactive>
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="neutral">{humanizeKind(study.kind)}</Badge>
            {showStatus ? <StatusBadge status={study.status} /> : null}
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
      <PageTitle>Studies</PageTitle>

      {isLoading ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-40 w-full" radius={26} />
          <Skeleton className="h-40 w-full" radius={26} />
          <Skeleton className="h-40 w-full" radius={26} />
        </div>
      ) : isError ? (
        <ErrorState
          message="Studies could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void refetch()}
        />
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
