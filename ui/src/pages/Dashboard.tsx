import type { ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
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
  StatCapsule,
  ValidityFrame,
  readinessVariant,
} from '../components/ui';
import { cn } from '../lib/cn';
import { ApiError, type DeliverableSummary, type Validation } from '../lib/api';
import { formatDate } from '../lib/format';
import { useBriefLatest, useDeliverables, useStatus, useValidations } from '../lib/queries';
import { humanizeBriefMode, humanizeKind, humanTier } from '../lib/labels';

// Strip common markdown syntax to a plain-text excerpt for the preview card.
// Heading lines are dropped wholesale: gluing "Market Brief" into the body
// produced garbled lead-ins like "Market Brief Pricing pressure".
function excerpt(markdown: string, max = 200): string {
  const text = markdown
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/^#{1,6}\s.*$/gm, ' ')
    .replace(/`([^`]*)`/g, '$1')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*_~>#|]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return text.length > max ? `${text.slice(0, max).trimEnd()}\u2026` : text;
}

function LatestBriefCard() {
  const navigate = useNavigate();
  const briefQ = useBriefLatest();
  const notFound = briefQ.error instanceof ApiError && briefQ.error.status === 404;

  let body: ReactNode;
  if (briefQ.isLoading) {
    body = (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-6 w-40" radius={8} />
        <Skeleton className="h-20 w-full" radius={12} />
        <Skeleton className="h-10 w-24" radius={50} />
      </div>
    );
  } else if (notFound || !briefQ.data) {
    if (briefQ.error && !notFound) {
      body = (
        <ErrorState
          message="The latest brief could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void briefQ.refetch()}
        />
      );
    } else {
      body = (
        <div className="flex flex-col items-start gap-4">
          <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            No brief yet.
          </p>
          <PillButton variant="primary" onClick={() => navigate('/run')}>
            Run pipeline
          </PillButton>
        </div>
      );
    }
  } else {
    const brief = briefQ.data;
    const mode = typeof brief.meta.mode === 'string' ? brief.meta.mode : '';
    body = (
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
              {brief.company}
            </h3>
            {mode ? <Badge variant="neutral">{humanizeBriefMode(mode)}</Badge> : null}
          </div>
          <span className="text-[12px] tracking-[-0.24px] text-smoke">
            {formatDate(brief.created_at)}
          </span>
        </div>
        <p className="text-[16px] leading-[1.6] tracking-[-0.32px] text-graphite">
          {excerpt(brief.markdown)}
        </p>
        <div>
          <PillButton variant="primary" onClick={() => navigate('/brief')}>
            Read
          </PillButton>
        </div>
      </div>
    );
  }

  return (
    <Card radius={26} className="flex flex-col gap-4">
      <Eyebrow>Latest brief</Eyebrow>
      {body}
    </Card>
  );
}

// Summary row: decision readiness leads; artifact quality is the subordinate
// signal and stays neutral here so readiness keeps the eye. The blue verdict
// treatment is reserved for detail pages where the gate is the subject.
function DeliverableRow({ item }: { item: DeliverableSummary }) {
  return (
    <Link
      to={`/deliverables/${item.id}`}
      className="flex flex-col gap-1.5 rounded-[16px] py-2.5 transition-opacity hover:opacity-60"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[16px] font-semibold leading-[1.2] tracking-[-0.32px] text-ink-black">
          {humanizeKind(item.kind)}
        </span>
        {item.decision_readiness ? (
          <Badge
            variant={readinessVariant(item.decision_readiness)}
            className="text-[13px] font-semibold px-3 py-1.5"
          >
            {humanTier(item.decision_readiness)}
          </Badge>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-[12px] tracking-[-0.24px] text-smoke">
        <span>{formatDate(item.created_at)}</span>
        <Badge variant="neutral">Quality: {humanTier(item.verdict)}</Badge>
      </div>
    </Link>
  );
}

function RecentDeliverablesCard() {
  const deliverablesQ = useDeliverables();

  let body: ReactNode;
  if (deliverablesQ.isLoading) {
    body = (
      <div className="flex flex-col gap-3">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-12 w-full" radius={12} />
        ))}
      </div>
    );
  } else if (deliverablesQ.error) {
    body = (
      <ErrorState
        message="Recent deliverables could not be loaded. Check that the Agora backend is running, then try again."
        onRetry={() => void deliverablesQ.refetch()}
      />
    );
  } else if (!deliverablesQ.data || deliverablesQ.data.length === 0) {
    body = (
      <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
        No deliverables yet.
      </p>
    );
  } else {
    body = (
      <div className="flex flex-col divide-y divide-ash-mist">
        {deliverablesQ.data.slice(0, 5).map((item) => (
          <DeliverableRow key={item.id} item={item} />
        ))}
      </div>
    );
  }

  return (
    <Card radius={26} className="flex flex-col gap-4">
      <Eyebrow>Recent deliverables</Eyebrow>
      {body}
    </Card>
  );
}

// Surface the most recent synthetic-vs-real fidelity check. Framed per the
// statistical guard: a non-significant result at small n is absence of
// evidence, never a claim that the simulation is validated.
function validationVerdictLabel(validation: Validation): string {
  switch (validation.verdict) {
    case 'insufficient_power':
      return 'Insufficient power, directional only';
    case 'match':
      return 'Distribution not distinguishable at validation size';
    case 'mismatch':
      return 'Differs from real data';
    default:
      return validation.same_distribution
        ? 'Comparison complete, read interpretation'
        : 'Differs from real data';
  }
}

function LatestValidationCard({ validation }: { validation: Validation }) {
  const verdict = validationVerdictLabel(validation);
  const interpretation =
    validation.interpretation ??
    (validation.verdict === 'insufficient_power'
      ? 'Insufficient statistical power: read this as directional only, not as a match.'
      : null);
  return (
    <Card radius={26}>
      <div className="flex flex-col gap-3">
        <Eyebrow>Latest real-data check</Eyebrow>
        <p className="text-[16px] leading-[1.4] tracking-[-0.32px] text-ink-black">
          {validation.question}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral">{humanTier(verdict)}</Badge>
          <Badge variant="neutral">
            n={validation.n_simulated} sim / {validation.n_real} real
          </Badge>
        </div>
        {interpretation ? (
          <p className="text-[12px] leading-[1.4] tracking-[-0.24px] text-smoke">
            {interpretation}
          </p>
        ) : null}
      </div>
    </Card>
  );
}

// Stat capsules that navigate to their pages read as quiet links; Evidence has
// no surface anywhere (count-only field) and stays plain.
function StatLink({ to, label, value }: { to: string; label: string; value: ReactNode }) {
  return (
    <Link
      to={to}
      className="rounded-[16px] transition-opacity hover:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-signal-blue"
    >
      <StatCapsule label={label} value={value} />
    </Link>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const statusQ = useStatus();
  const status = statusQ.data;
  const validationsQ = useValidations();
  const validations = validationsQ.data;

  const company = status?.company ?? null;
  const heroAction = (
    <>
      <PillButton variant="primary" onClick={() => navigate('/run')}>
        Set the agents to work
      </PillButton>
      <PillButton variant="ghost" onClick={() => navigate('/brief')}>
        Read the brief
      </PillButton>
    </>
  );

  const isEmpty =
    status !== undefined &&
    status.evidence === 0 &&
    status.briefs === 0 &&
    status.studies === 0 &&
    status.deliverables === 0 &&
    status.pulses === 0 &&
    status.personas.active === 0 &&
    status.personas.draft === 0;

  let content: ReactNode;
  if (statusQ.isLoading) {
    content = (
      <>
        <Skeleton className="h-24 w-full" radius={22} />
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <Skeleton className="h-56 w-full" radius={26} />
          <Skeleton className="h-56 w-full" radius={26} />
        </div>
      </>
    );
  } else if (statusQ.error) {
    content = (
      <ErrorState
        message="The project status could not be loaded. Check that the Agora backend is running, then try again."
        onRetry={() => void statusQ.refetch()}
      />
    );
  } else if (isEmpty) {
    content = (
      <EmptyState
        title="Nothing here yet"
        body="This project has no evidence, personas, or briefs. Run the pipeline to synthesize your first market study."
        cta={{ label: 'Run pipeline', onClick: () => navigate('/run') }}
      />
    );
  } else {
    const latestValidation =
      validations && validations.length > 0
        ? [...validations].sort((a, b) => b.created_at.localeCompare(a.created_at))[0]
        : null;
    const validationCount = status?.validation_count ?? validations?.length ?? 0;
    content = (
      <>
        <ValidityFrame
          headline="Research mode: synthetic hypothesis generation"
          body="Everything below is generated by LLM personas from your brief. Use it to prioritize real research, not to replace it."
          personaCount={status?.personas.active ?? 0}
          validationCount={validationCount}
        />
        <div className="grid grid-cols-2 gap-8 md:grid-cols-3 lg:grid-cols-5">
          <StatCapsule label="Evidence" value={status?.evidence ?? 0} />
          <StatLink to="/personas" label="Active personas" value={status?.personas.active ?? 0} />
          <StatLink to="/studies" label="Studies" value={status?.studies ?? 0} />
          <StatLink to="/deliverables" label="Deliverables" value={status?.deliverables ?? 0} />
          <StatLink to="/pulse" label="Pulses" value={status?.pulses ?? 0} />
        </div>
        <div
          className={cn(
            'grid grid-cols-1 gap-6 md:grid-cols-2',
            latestValidation && 'lg:grid-cols-3',
          )}
        >
          <LatestBriefCard />
          <RecentDeliverablesCard />
          {latestValidation ? <LatestValidationCard validation={latestValidation} /> : null}
        </div>
      </>
    );
  }

  // A company field like "QuickHearth: a 15-minute meal kit for ..." splits into
  // a short display name (hero title) and its descriptor (subtitle), so the hero
  // never repeats one long sentence twice.
  const colonAt = company ? company.indexOf(':') : -1;
  const projectName = company && colonAt > 0 ? company.slice(0, colonAt).trim() : company;
  const descriptor = company && colonAt > 0 ? company.slice(colonAt + 1).trim() : null;

  return (
    <PageShell>
      <section className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div className="flex flex-col gap-2">
          <Eyebrow>{company ? 'Project ledger' : 'Ledger'}</Eyebrow>
          <PageTitle>{projectName ?? 'No project yet'}</PageTitle>
          <p className="max-w-[640px] text-[18px] leading-[1.4] text-graphite">
            {descriptor
              ? `Synthetic market research: ${descriptor}`
              : company
                ? `Everything the agents know and have made for ${company}.`
                : 'Set the agents to work to begin.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">{heroAction}</div>
      </section>
      {content}
    </PageShell>
  );
}
