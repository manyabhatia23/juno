import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Badge,
  CalibrationBadges,
  Card,
  EmptyState,
  PageShell,
  PillButton,
  Skeleton,
} from '../components/ui';
import type { BadgeVariant } from '../components/ui';
import { usePersonas, usePrimeStatus } from '../lib/queries';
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

      <CalibrationBadges calibration={persona.calibration} />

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
  const [searchParams, setSearchParams] = useSearchParams();

  // The ?status= query param is the source of truth so filters deep-link and the
  // browser back and forward buttons restore prior selections. Unknown values
  // read as the "all" filter.
  const statusParam = searchParams.get('status');
  const filter: Filter =
    statusParam === 'active' || statusParam === 'draft' || statusParam === 'rejected'
      ? statusParam
      : 'all';
  const status = filter === 'all' ? undefined : filter;
  const { data, isLoading, isError, refetch } = usePersonas(status);
  const { data: prime } = usePrimeStatus();
  const priming =
    prime?.state === 'priming' || (prime?.state === 'needed' && Boolean(prime.auto_prime));

  function setFilter(next: Filter) {
    const params = new URLSearchParams(searchParams);
    if (next === 'all') params.delete('status');
    else params.set('status', next);
    setSearchParams(params);
  }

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

      {priming ? (
        <Card radius={22} className="flex items-center gap-3">
          <span className="relative flex h-2.5 w-2.5" aria-hidden>
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-signal-blue opacity-60" />
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-signal-blue" />
          </span>
          <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-graphite">
            Priming a calibrated persona pool in the background. {prime?.active} of {prime?.target}{' '}
            ready. New personas appear here automatically.
          </span>
        </Card>
      ) : null}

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
          title={priming ? 'Priming personas' : 'No personas yet'}
          body={
            priming
              ? 'Calibrated personas are being generated in the background and will appear here automatically.'
              : filter === 'all'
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
