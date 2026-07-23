import { useParams } from 'react-router-dom';
import { useDeliverable, useValidations } from '../lib/queries';
import { ApiError, type Deliverable } from '../lib/api';
import { humanizeCriterion, humanizeKind } from '../lib/labels';
import {
  Badge,
  Card,
  EmptyState,
  Markdown,
  PageShell,
  PillButton,
  Skeleton,
  ValidityFrame,
  readinessVariant,
  verdictVariant,
} from '../components/ui';

interface DimensionRow {
  name: string;
  score: number | null;
}

interface VetoRow {
  dimension: string;
  reason: string;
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

// The gate is stored as a free-form record. A dimension entry is either a
// {score, note, veto, veto_reason} object or a bare score, and a score may be
// the string "unknown" when the model omitted it. Pull just the numeric score.
function parseDimensions(gate: Record<string, unknown>): DimensionRow[] {
  const raw = gate.dimensions;
  if (!raw || typeof raw !== 'object') return [];
  const rows: DimensionRow[] = [];
  for (const [name, entry] of Object.entries(raw as Record<string, unknown>)) {
    const scoreValue =
      entry && typeof entry === 'object' ? (entry as Record<string, unknown>).score : entry;
    rows.push({ name, score: typeof scoreValue === 'number' ? scoreValue : null });
  }
  return rows;
}

// Vetoes come back as {dimension, reason} objects, or occasionally bare strings.
function parseVetoes(gate: Record<string, unknown>): VetoRow[] {
  const raw = gate.vetoes;
  if (!Array.isArray(raw)) return [];
  return raw.map((veto) => {
    if (veto && typeof veto === 'object') {
      const record = veto as Record<string, unknown>;
      return {
        dimension: typeof record.dimension === 'string' ? record.dimension : 'veto',
        reason: typeof record.reason === 'string' ? record.reason : '',
      };
    }
    return { dimension: 'veto', reason: String(veto) };
  });
}

function DimensionBar({ row }: { row: DimensionRow }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-4">
        <span className="text-[14px] font-medium tracking-[-0.28px] text-graphite">
          {humanizeCriterion(row.name)}
        </span>
        <span className="text-[14px] font-medium tracking-[-0.28px] text-ink-black">
          {row.score === null ? 'unknown' : row.score}
        </span>
      </div>
      {row.score !== null ? (
        <div className="h-2 w-full overflow-hidden rounded-[50px] bg-ash-mist">
          <div
            className="h-full rounded-[50px] bg-signal-blue"
            style={{ width: `${Math.max(0, Math.min(100, row.score))}%` }}
          />
        </div>
      ) : null}
    </div>
  );
}

function Scorecard({ gate }: { gate: Record<string, unknown> }) {
  const dimensions = parseDimensions(gate);
  const vetoes = parseVetoes(gate);
  if (dimensions.length === 0 && vetoes.length === 0) return null;

  return (
    <Card radius={26}>
      <div className="flex flex-col gap-5">
        <h2 className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
          Internal grounding gate
        </h2>
        {dimensions.length > 0 ? (
          <div className="flex flex-col gap-4">
            {dimensions.map((row) => (
              <DimensionBar key={row.name} row={row} />
            ))}
          </div>
        ) : null}
        {vetoes.length > 0 ? (
          <div className="flex flex-col gap-3 border-t border-ash-mist pt-4">
            {vetoes.map((veto, index) => (
              <div key={index} className="flex flex-col gap-1.5">
                <div>
                  <Badge variant="outline">{humanizeCriterion(veto.dimension)}</Badge>
                </div>
                {veto.reason ? (
                  <p className="text-[14px] leading-[1.4] tracking-[-0.28px] text-graphite">
                    {veto.reason}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </Card>
  );
}

function DeliverableHeader({ deliverable }: { deliverable: Deliverable }) {
  const title = humanizeKind(deliverable.kind);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        {title}
      </h1>
      {deliverable.decision_readiness ? (
        <div className="flex items-center gap-3">
          <span className="text-[12px] font-medium uppercase tracking-[0.4px] text-smoke">
            Decision readiness
          </span>
          <Badge
            variant={readinessVariant(deliverable.decision_readiness)}
            className="text-[14px] font-semibold px-3.5 py-1.5"
          >
            {deliverable.decision_readiness}
          </Badge>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex items-center gap-2">
          <span className="text-[12px] font-medium tracking-[-0.24px] text-smoke">
            artifact quality
          </span>
          <Badge variant={verdictVariant(deliverable.verdict)}>{deliverable.verdict}</Badge>
          <span className="text-[12px] font-medium tracking-[-0.24px] text-smoke">
            process score {deliverable.composite}
          </span>
        </div>
        <span className="text-[12px] font-medium tracking-[-0.24px] text-smoke">
          {formatDate(deliverable.created_at)}
        </span>
      </div>
    </div>
  );
}

// Decision readiness is the headline gate: this panel names why the artifact
// landed at NOT USABLE or HYPOTHESIS ONLY so the reader never treats an
// artifact-quality PASS as permission to act. Hidden only for legacy gates that
// predate the readiness signal (no tier and no reasons).
function ReadinessReasons({ deliverable }: { deliverable: Deliverable }) {
  const readiness = deliverable.decision_readiness;
  const reasons = deliverable.decision_readiness_reasons ?? [];
  if (!readiness && reasons.length === 0) return null;

  return (
    <Card radius={26}>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
            Decision readiness
          </h2>
          {readiness ? (
            <Badge
              variant={readinessVariant(readiness)}
              className="text-[13px] font-semibold px-3 py-1.5"
            >
              {readiness}
            </Badge>
          ) : null}
        </div>
        {reasons.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {reasons.map((reason, index) => (
              <li
                key={index}
                className="flex gap-2 text-[14px] leading-[1.4] tracking-[-0.28px] text-graphite"
              >
                <span aria-hidden className="text-smoke">
                  -
                </span>
                <span>{reason}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-[14px] leading-[1.4] tracking-[-0.28px] text-smoke">
            No blocking reasons recorded.
          </p>
        )}
      </div>
    </Card>
  );
}

export default function DeliverableDetail() {
  const { id } = useParams<{ id: string }>();
  const { data, isLoading, error, isError, refetch } = useDeliverable(id ?? '');
  const { data: validations } = useValidations();

  if (isLoading) {
    return (
      <PageShell>
        <Skeleton className="h-12 w-1/2" radius={16} />
        <Skeleton className="h-40 w-full" radius={26} />
        <Skeleton className="h-64 w-full" radius={22} />
      </PageShell>
    );
  }

  if (isError || !data) {
    if (error instanceof ApiError && error.status === 404) {
      return (
        <PageShell>
          <EmptyState
            title="Deliverable not found"
            body="This artifact does not exist or has been removed."
          />
        </PageShell>
      );
    }
    return (
      <PageShell>
        <div className="flex flex-col items-start gap-4 py-8">
          <h2 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            Something went sideways
          </h2>
          <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            We could not load this deliverable just now. Try again in a moment.
          </p>
          <PillButton variant="ghost" onClick={() => void refetch()}>
            Retry
          </PillButton>
        </div>
      </PageShell>
    );
  }

  return (
    <PageShell>
      <DeliverableHeader deliverable={data} />
      <ValidityFrame
        body="Generated from your brief, synthetic personas, and coded themes. A PASS verdict means internal grounding checks passed, not that the market has been validated."
        validationCount={validations?.length ?? 0}
      />
      <ReadinessReasons deliverable={data} />
      <Scorecard gate={data.gate} />
      <Markdown>{data.markdown}</Markdown>
    </PageShell>
  );
}
