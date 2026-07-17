import { useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { Badge, Card, EmptyState, PageShell, PillButton, Skeleton } from '../components/ui';
import type { BadgeVariant } from '../components/ui';
import { usePersonas } from '../lib/queries';
import type { PersonaStatus, PersonaSummary } from '../lib/api';

// Filter row: "All" plus the three persona lifecycle states. The active filter
// renders as the single primary pill; the rest are ghost pills.
type Filter = 'all' | PersonaStatus;

const FILTERS: ReadonlyArray<{ key: Filter; label: string }> = [
  { key: 'all', label: 'All' },
  { key: 'active', label: 'Active' },
  { key: 'draft', label: 'Draft' },
  { key: 'rejected', label: 'Rejected' },
];

// Canon status mapping: active reads as the chromatic accent (blue tint), draft
// stays neutral, rejected is an outlined ghost pill. No red/green semantics.
const STATUS_VARIANT: Record<PersonaStatus, BadgeVariant> = {
  active: 'blue-tint',
  draft: 'neutral',
  rejected: 'outline',
};

// The live backend serializes `calibration` as an object with these fields
// (agora.pipeline.calibration.calibrate). The shared api.ts types it as
// `string | null`, which is frozen, so we parse defensively here: an object is
// used directly, a JSON string is parsed, anything else yields no badges.
interface Calibration {
  adherence?: number;
  consistency?: number;
  sycophancy_ok?: boolean;
  passed?: boolean;
  notes?: string;
}

function parseCalibration(raw: unknown): Calibration | null {
  if (!raw) return null;
  if (typeof raw === 'string') {
    try {
      const parsed: unknown = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? (parsed as Calibration) : null;
    } catch {
      return null;
    }
  }
  if (typeof raw === 'object') return raw as Calibration;
  return null;
}

function CalibrationBadges({ raw }: { raw: unknown }) {
  const cal = parseCalibration(raw);
  if (!cal) return null;
  const badges: ReactNode[] = [];
  if (typeof cal.adherence === 'number') {
    badges.push(
      <Badge key="adh" variant="neutral">
        adherence {cal.adherence.toFixed(2)}
      </Badge>,
    );
  }
  if (typeof cal.consistency === 'number') {
    badges.push(
      <Badge key="con" variant="neutral">
        consistency {cal.consistency.toFixed(2)}
      </Badge>,
    );
  }
  if (cal.sycophancy_ok === true) {
    badges.push(
      <Badge key="syc" variant="blue-tint">
        objects honestly
      </Badge>,
    );
  }
  if (badges.length === 0) return null;
  return <div className="flex flex-wrap gap-2">{badges}</div>;
}

function metaLine(persona: PersonaSummary): string | null {
  const parts: string[] = [];
  if (persona.occupation) parts.push(persona.occupation);
  if (typeof persona.age === 'number') parts.push(String(persona.age));
  return parts.length > 0 ? parts.join(', ') : null;
}

function PersonaCard({ persona }: { persona: PersonaSummary }) {
  const navigate = useNavigate();
  const meta = metaLine(persona);
  return (
    <Card
      radius={22}
      className={persona.status === 'rejected' ? 'flex flex-col gap-4 opacity-60' : 'flex flex-col gap-4'}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <span className="text-[16px] font-semibold leading-[1.2] tracking-[-0.32px] text-ink-black">
            {persona.name}
          </span>
          {meta ? (
            <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-smoke">{meta}</span>
          ) : null}
          {persona.segment_name ? (
            <span className="text-[12px] leading-[1.2] tracking-[-0.24px] text-smoke">
              {persona.segment_name}
            </span>
          ) : null}
        </div>
        <Badge variant={STATUS_VARIANT[persona.status]}>{persona.status}</Badge>
      </div>

      <CalibrationBadges raw={persona.calibration} />

      <div className="mt-auto pt-2">
        <PillButton variant="primary" onClick={() => navigate(`/personas/${persona.id}`)}>
          Interview
        </PillButton>
      </div>
    </Card>
  );
}

function CardGridSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <Skeleton key={i} className="h-52 w-full" radius={22} />
      ))}
    </div>
  );
}

export default function Personas() {
  const [filter, setFilter] = useState<Filter>('all');
  const status = filter === 'all' ? undefined : filter;
  const { data, isLoading, isError, refetch } = usePersonas(status);

  return (
    <PageShell>
      <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        Personas
      </h1>

      <div className="flex flex-wrap gap-3">
        {FILTERS.map((f) => (
          <PillButton
            key={f.key}
            variant={filter === f.key ? 'primary' : 'ghost'}
            onClick={() => setFilter(f.key)}
          >
            {f.label}
          </PillButton>
        ))}
      </div>

      {isLoading ? (
        <CardGridSkeleton />
      ) : isError ? (
        <Card radius={26} className="flex flex-col items-start gap-4">
          <h2 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
            We could not load the personas
          </h2>
          <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            The persona service did not respond. Check that the backend is running and try again.
          </p>
          <PillButton variant="ghost" onClick={() => refetch()}>
            Retry
          </PillButton>
        </Card>
      ) : !data || data.length === 0 ? (
        <EmptyState
          title="No personas yet"
          body={
            filter === 'all'
              ? 'Synthesize a persona pool from the brief to begin interviewing.'
              : `No ${filter} personas in the pool right now.`
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {data.map((persona) => (
            <PersonaCard key={persona.id} persona={persona} />
          ))}
        </div>
      )}
    </PageShell>
  );
}
