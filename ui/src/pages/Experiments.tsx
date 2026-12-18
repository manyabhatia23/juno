import { useNavigate } from 'react-router-dom';
import { ArrowRight, FlaskConical } from 'lucide-react';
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
  StatusBadge,
} from '../components/ui';
import { formatDate } from '../lib/format';
import { useExperimentCatalogue, useExperiments } from '../lib/queries';
import type { ExperimentSummary } from '../lib/api';

function ExperimentCard({ experiment, objective }: { experiment: ExperimentSummary; objective: string }) {
  const navigate = useNavigate();
  const to =
    experiment.status === 'draft'
      ? `/vera/experiments/${experiment.id}/edit`
      : `/vera/experiments/${experiment.id}`;
  const variants = experiment.design.variants.length;
  const respondents = experiment.execution?.respondents ?? experiment.audience.size;
  return (
    <Card
      radius={22}
      interactive
      role="link"
      tabIndex={0}
      onClick={() => navigate(to)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          navigate(to);
        }
      }}
      className="flex flex-col gap-3"
    >
      <div className="flex items-start justify-between gap-3">
        <span className="text-[16px] font-semibold tracking-[-0.32px] text-ink-black">
          {experiment.name || 'Untitled experiment'}
        </span>
        <StatusBadge status={experiment.status} />
      </div>
      <p className="text-[13px] tracking-[-0.26px] text-graphite">
        {objective} · {variants} variant{variants === 1 ? '' : 's'} ·{' '}
        {experiment.design.kind === 'paired' ? 'everyone sees every variant' : 'one variant each'} ·{' '}
        {respondents} respondents
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {experiment.problems.length && experiment.status === 'draft' ? (
          <Badge variant="outline">{experiment.problems.length} to fix</Badge>
        ) : null}
        <span className="text-[12px] text-smoke">Updated {formatDate(experiment.updated_at)}</span>
      </div>
    </Card>
  );
}

export default function Experiments() {
  const navigate = useNavigate();
  const experiments = useExperiments();
  const catalogue = useExperimentCatalogue();
  const labels = Object.fromEntries((catalogue.data?.objectives ?? []).map((o) => [o.key, o.label]));

  if (experiments.isLoading) {
    return (
      <PageShell>
        <Skeleton className="h-48 w-full" radius={26} />
      </PageShell>
    );
  }
  if (experiments.isError) {
    return (
      <PageShell>
        <ErrorState
          message="Experiments could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void experiments.refetch()}
        />
      </PageShell>
    );
  }
  const rows = experiments.data ?? [];
  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[1040px] flex-col gap-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-2">
            <PageTitle>Experiments</PageTitle>
            <p className="max-w-[640px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
              State the objective, build the variants, pick a synthetic audience, and let every
              respondent judge each variant on its own. The numbers are computed in code and read
              three ways: what they said, whether it could be chance, and whether it matters.
            </p>
          </div>
          <PillButton variant="primary" onClick={() => navigate('/vera/experiments/new')}>
            New experiment
          </PillButton>
        </div>
        <Card
          radius={22}
          interactive
          glow={false}
          role="link"
          tabIndex={0}
          onClick={() => navigate('/vera/experiments/sample')}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              navigate('/vera/experiments/sample');
            }
          }}
          className="flex flex-wrap items-center justify-between gap-4 bg-ash-mist"
        >
          <div className="flex items-center gap-3">
            <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-paper-white text-ink-black shadow-hairline">
              <FlaskConical size={18} aria-hidden />
            </span>
            <div className="flex flex-col">
              <span className="text-[15px] font-semibold tracking-[-0.3px] text-ink-black">View sample experiment</span>
              <span className="text-[13px] text-graphite">A finished run on demonstration data: the same dashboard, filters and statistics, nothing saved, no credits.</span>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 text-[13px] font-medium text-signal-blue">
            Open <ArrowRight size={14} aria-hidden />
          </span>
        </Card>
        {rows.length === 0 ? (
          <EmptyState
            title="No experiments yet"
            body="Start one to compare two or more creatives with a proper design, statistics and a cost comparison against a real panel."
            cta={{ label: 'Start an experiment', onClick: () => navigate('/vera/experiments/new') }}
          />
        ) : (
          <div className="flex flex-col gap-3">
            <Eyebrow>{rows.length} experiment{rows.length === 1 ? '' : 's'}</Eyebrow>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {rows.map((experiment) => (
                <ExperimentCard
                  key={experiment.id}
                  experiment={experiment}
                  objective={labels[experiment.objective] ?? experiment.objective}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </PageShell>
  );
}
