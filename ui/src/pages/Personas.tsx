import { useNavigate, useSearchParams } from 'react-router-dom';
import { Phone } from 'lucide-react';
import {
  CalibrationBadges,
  Card,
  EmptyState,
  ErrorState,
  FilterPill,
  PageShell,
  PageTitle,
  PrimingPill,
  Skeleton,
  StatusBadge,
  ValidityFrame,
} from '../components/ui';
import { usePersona, usePersonas, usePrimeStatus, useStatus } from '../lib/queries';
import { AgoraSquare } from '../world/AgoraSquare';
import { PersonaPortrait } from '../world/PersonaPortrait';
import type { PersonaStatus, PersonaSummary } from '../lib/api';

// Filter row: "All" plus the three persona lifecycle states, rendered as quiet
// selected-state chips (never the primary CTA pill).
type Filter = 'all' | PersonaStatus;

const FILTERS: ReadonlyArray<{ key: Filter; label: string }> = [
  { key: 'all', label: 'All' },
  { key: 'active', label: 'Active' },
  { key: 'draft', label: 'Draft' },
  { key: 'rejected', label: 'Rejected' },
];

function metaLine(persona: PersonaSummary): string | null {
  const parts: string[] = [];
  if (persona.occupation) parts.push(persona.occupation);
  if (typeof persona.age === 'number') parts.push(String(persona.age));
  return parts.length > 0 ? parts.join(', ') : null;
}

// Active and draft cards are the click target themselves, carrying a quiet
// signal-blue "Interview" link. Rejected personas failed calibration: they get
// no interview affordance at all (badge plus reduced opacity says enough), so
// the gate story is never contradicted by a live CTA.
function PersonaCard({ persona }: { persona: PersonaSummary }) {
  const navigate = useNavigate();
  const meta = metaLine(persona);
  const rejected = persona.status === 'rejected';
  const profile = usePersona(persona.id).data?.profile;

  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <PersonaPortrait persona={{ ...persona, profile }} size={56} />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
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
        <StatusBadge status={persona.status} />
      </div>

      <CalibrationBadges calibration={persona.calibration} />

      {persona.sources && persona.sources.total > 0 ? (
        <div className="flex flex-col gap-0.5 text-[12px] leading-[1.3] tracking-[-0.24px] text-smoke">
          <span>Built from: {persona.sources.built_from}</span>
          <span>Source quality: {persona.sources.tier_mix}</span>
        </div>
      ) : null}
    </>
  );

  if (rejected) {
    return (
      <Card radius={22} className="flex flex-col gap-4 opacity-60">
        {body}
      </Card>
    );
  }

  return (
    <Card
      radius={22}
      interactive
      role="button"
      tabIndex={0}
      onClick={() => navigate(`/personas/${persona.id}`)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          navigate(`/personas/${persona.id}`);
        }
      }}
      className="flex flex-col gap-4"
    >
      {body}
      <div className="mt-auto flex items-center justify-between pt-2">
        <span className="text-[14px] font-medium tracking-[-0.28px] text-signal-blue">
          Interview {'\u2192'}
        </span>
        <button
          type="button"
          aria-label={`Call ${persona.name}`}
          title={`Call ${persona.name}`}
          onClick={(event) => {
            event.stopPropagation();
            navigate(`/personas/${persona.id}?call=1`);
          }}
          onKeyDown={(event) => event.stopPropagation()}
          className="flex h-9 w-9 items-center justify-center rounded-full bg-ink-black hover:bg-signal-blue text-paper-white shadow-button "
        >
          <Phone size={15} aria-hidden="true" />
        </button>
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
  // The square always shows everyone present, whatever the list filter.
  const { data: allPersonas } = usePersonas();
  const statusQ = useStatus();
  const counts = statusQ.data?.personas;
  const { data: prime } = usePrimeStatus();
  const priming =
    prime?.state === 'priming' || (prime?.state === 'needed' && Boolean(prime.auto_prime));

  // Honesty chip: the calibration gate proves itself by what it rejected. With
  // no rejections yet, an active pool reads as "passed".
  const calibrationStatus = counts
    ? counts.rejected > 0
      ? `${counts.rejected} rejected`
      : counts.active > 0
        ? 'passed'
        : undefined
    : undefined;

  function setFilter(next: Filter) {
    const params = new URLSearchParams(searchParams);
    if (next === 'all') params.delete('status');
    else params.set('status', next);
    setSearchParams(params);
  }

  return (
    <PageShell>
      {allPersonas && allPersonas.length > 0 ? <AgoraSquare personas={allPersonas} /> : null}

      <PageTitle>All personas</PageTitle>

      <ValidityFrame
        variant="banner"
        headline="Synthetic panelists simulated from the brief"
        body="Profiles, backstories, and interview answers are LLM simulations. No real people are represented."
        personaCount={counts?.active}
        calibrationStatus={calibrationStatus}
      />

      <div className="flex flex-wrap gap-3">
        {FILTERS.map((f) => (
          <FilterPill key={f.key} selected={filter === f.key} onClick={() => setFilter(f.key)}>
            {f.label}
          </FilterPill>
        ))}
      </div>

      {priming ? (
        <Card radius={22}>
          <PrimingPill
            active={prime?.active ?? 0}
            target={prime?.target ?? 0}
            note="New personas appear here automatically."
          />
        </Card>
      ) : null}

      {isLoading ? (
        <CardGridSkeleton />
      ) : isError ? (
        <ErrorState
          message="Personas could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void refetch()}
        />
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
