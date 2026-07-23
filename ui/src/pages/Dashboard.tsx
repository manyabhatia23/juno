import type { ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { DuskHero } from '../components/DuskHero';
import {
  Badge,
  Card,
  EmptyState,
  PageShell,
  PillButton,
  Skeleton,
  StatCapsule,
  ValidityFrame,
  readinessVariant,
  verdictVariant,
} from '../components/ui';
import { ApiError, type DeliverableSummary, type Validation } from '../lib/api';
import { useBriefLatest, useDeliverables, useStatus, useValidations } from '../lib/queries';
import { humanizeKind } from '../lib/labels';

// Strip common markdown syntax to a plain-text excerpt for the preview card.
function excerpt(markdown: string, max = 200): string {
  const text = markdown
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]*)`/g, '$1')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/[*_~>#|]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return text.length > max ? `${text.slice(0, max).trimEnd()}\u2026` : text;
}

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

// Section label: Inter caption, never serif (serif is display-only at 36px+).
function ColumnLabel({ children }: { children: ReactNode }) {
  return (
    <span className="text-[12px] font-medium uppercase tracking-[-0.24px] text-smoke">
      {children}
    </span>
  );
}

// Editorial error line with a ghost retry pill, per the loading/error canon.
function ErrorRetry({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-start gap-4">
      <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-graphite">
        {message}
      </p>
      <PillButton variant="ghost" onClick={onRetry}>
        Try again
      </PillButton>
    </div>
  );
}

// White-outline ghost pill: canon forbids black text on the gradient, so the
// hero secondary uses a white border/text ghost rather than the black ghost pill.
function HeroGhostPill({ children, onClick }: { children: ReactNode; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center justify-center gap-2 rounded-[50px] border-[1.5px] border-paper-white bg-transparent px-6 py-3 text-[14px] font-medium leading-none tracking-[-0.28px] text-paper-white transition-opacity duration-150 hover:opacity-60"
    >
      {children}
    </button>
  );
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
        <ErrorRetry
          message="The latest brief could not be loaded."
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
            {mode ? <Badge variant="neutral">{mode}</Badge> : null}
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
      <ColumnLabel>Latest brief</ColumnLabel>
      {body}
    </Card>
  );
}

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
            {item.decision_readiness}
          </Badge>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-[12px] tracking-[-0.24px] text-smoke">
        <span>{formatDate(item.created_at)}</span>
        <span className="inline-flex items-center gap-1.5">
          artifact quality
          <Badge variant={verdictVariant(item.verdict)}>{item.verdict}</Badge>
        </span>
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
      <ErrorRetry
        message="Recent deliverables could not be loaded."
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
      <ColumnLabel>Recent deliverables</ColumnLabel>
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
    <Card radius={22}>
      <div className="flex flex-col gap-3">
        <ColumnLabel>Latest real-data check</ColumnLabel>
        <p className="text-[16px] leading-[1.4] tracking-[-0.32px] text-ink-black">
          {validation.question}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral">{verdict}</Badge>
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

export default function Dashboard() {
  const navigate = useNavigate();
  const statusQ = useStatus();
  const status = statusQ.data;
  const validationsQ = useValidations();
  const validations = validationsQ.data;

  const heroTitle = status?.company ?? 'Agora';
  const heroAction = (
    <>
      <PillButton variant="hero" onClick={() => navigate('/run')}>
        Run pipeline
      </PillButton>
      <HeroGhostPill onClick={() => navigate('/brief')}>View latest brief</HeroGhostPill>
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
      <ErrorRetry
        message="The project status could not be loaded. Check that the Agora backend is running."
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
          <StatCapsule label="Active synthetic personas" value={status?.personas.active ?? 0} />
          <StatCapsule label="Synthetic studies" value={status?.studies ?? 0} />
          <StatCapsule label="Synthetic deliverables" value={status?.deliverables ?? 0} />
          <StatCapsule label="Pulses" value={status?.pulses ?? 0} />
        </div>
        {latestValidation ? <LatestValidationCard validation={latestValidation} /> : null}
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <LatestBriefCard />
          <RecentDeliverablesCard />
        </div>
      </>
    );
  }

  return (
    <PageShell>
      <DuskHero
        title={heroTitle}
        subtitle="Synthetic market research studio"
        action={heroAction}
      />
      {content}
    </PageShell>
  );
}
