import { useMemo, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Eye, FileText, Presentation } from 'lucide-react';
import { useDeck, useDeliverables } from '../lib/queries';
import { exportUrls, type DeliverableSummary } from '../lib/api';
import { PersonaReportCard } from '../world/PersonaReportCard';
import { ReportPreview, type PreviewTarget } from '../world/ReportPreview';
import { formatDate } from '../lib/format';
import { humanizeKind } from '../lib/labels';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  FilterPill,
  PageShell,
  PageTitle,
  Skeleton,
  readinessVariant,
} from '../components/ui';

// The eight deliverable kinds, in the internal (stored) form. Filter pills show
// the hyphenated public labels while filtering against the stored kind.
const KINDS = [
  'positioning',
  'messaging',
  'icp',
  'gtm',
  'context_pack',
  'exec_memo',
  'market_sizing',
  'competitive_landscape',
] as const;

// List row: decision readiness leads; artifact quality stays a neutral chip so
// the subordinate signal never carries the only saturated accent in the row.
// The blue verdict treatment is reserved for the detail page, where the gate is
// the subject.
function DeliverableCard({ deliverable }: { deliverable: DeliverableSummary }) {
  return (
    <Link to={`/deliverables/${deliverable.id}`} className="block">
      <Card radius={26} interactive>
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[16px] font-semibold leading-[1.35] tracking-[-0.32px] text-ink-black">
              {humanizeKind(deliverable.kind)}
            </span>
            {deliverable.decision_readiness ? (
              <Badge
                variant={readinessVariant(deliverable.decision_readiness)}
                className="text-[13px] font-semibold px-3 py-1.5"
              >
                {deliverable.decision_readiness}
              </Badge>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] leading-[1.2] tracking-[-0.24px] text-smoke">
            <Badge variant="neutral">quality: {deliverable.verdict}</Badge>
            <span
              className="cursor-help"
              title="Composite of internal gate dimensions, 0-100. Process quality, not market truth."
            >
              process score {deliverable.composite}
            </span>
            <span>{formatDate(deliverable.created_at)}</span>
          </div>
        </div>
      </Card>
    </Link>
  );
}

function ReportRow({
  icon,
  title,
  detail,
  onOpen,
}: {
  icon: ReactNode;
  title: string;
  detail: string;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="group flex items-center gap-4 rounded-[16px] border border-gilt/40 bg-paper-white px-4 py-3 text-left transition-colors hover:border-gilt hover:bg-gilt-soft/30"
    >
      <span className="text-signal-blue">{icon}</span>
      <span className="flex flex-1 flex-col">
        <span className="text-[18px] font-semibold text-ink-black">{title}</span>
        <span className="text-[14px] italic text-smoke">{detail}</span>
      </span>
      <span className="inline-flex items-center gap-1 text-[12px] font-medium tracking-[0.04em] text-signal-blue uppercase">
        <Eye size={13} aria-hidden="true" /> Preview
      </span>
    </button>
  );
}

// Cleo's binding table: the research as a deck, and each document as Word.
// Each opens as a preview first, with the download inside.
function BindForClient({ deliverables }: { deliverables: DeliverableSummary[] }) {
  const deck = useDeck().data;
  const [open, setOpen] = useState<PreviewTarget | null>(null);
  const slides = deck?.slides.length ?? 0;
  if (!slides) return null;
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">Bound for the client</span>
        <p className="text-[17px] text-graphite">
          Open any of them to look through before you download. The deck’s charts stay editable in
          PowerPoint and Keynote.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <ReportRow
          icon={<Presentation size={22} />}
          title="Research deck"
          detail={`${slides} slides with charts · PowerPoint`}
          onOpen={() => setOpen({ kind: 'deck', title: 'Research deck', href: exportUrls.deck })}
        />
        <ReportRow
          icon={<FileText size={22} />}
          title="Market brief"
          detail="Word document"
          onOpen={() => setOpen({ kind: 'brief', title: 'Market brief', href: exportUrls.brief })}
        />
        {deliverables.map((d) => (
          <ReportRow
            key={d.id}
            icon={<FileText size={22} />}
            title={humanizeKind(d.kind)}
            detail={`Word document · ${formatDate(d.created_at)}`}
            onOpen={() =>
              setOpen({
                kind: 'deliverable',
                id: d.id,
                title: humanizeKind(d.kind),
                href: exportUrls.deliverable(d.id),
              })
            }
          />
        ))}
      </div>
      {open ? <ReportPreview target={open} onClose={() => setOpen(null)} /> : null}
    </Card>
  );
}

export default function Deliverables() {
  const { data, isLoading, isError, refetch } = useDeliverables();
  const [searchParams, setSearchParams] = useSearchParams();

  // The ?kind= query param is the source of truth so filters deep-link and the
  // browser back and forward buttons restore prior selections. Unknown values
  // read as no filter.
  const kindParam = searchParams.get('kind');
  const activeKind =
    kindParam && (KINDS as readonly string[]).includes(kindParam) ? kindParam : null;

  function setActiveKind(next: string | null) {
    const params = new URLSearchParams(searchParams);
    if (next === null) params.delete('kind');
    else params.set('kind', next);
    setSearchParams(params);
  }

  const filtered = useMemo(() => {
    if (!data) return [];
    if (activeKind === null) return data;
    return data.filter((deliverable) => deliverable.kind === activeKind);
  }, [data, activeKind]);

  return (
    <PageShell>
      <BindForClient deliverables={data ?? []} />

      <PersonaReportCard />

      <PageTitle>Deliverables</PageTitle>

      <div className="flex flex-wrap gap-2">
        <FilterPill selected={activeKind === null} onClick={() => setActiveKind(null)}>
          All
        </FilterPill>
        {KINDS.map((kind) => (
          <FilterPill
            key={kind}
            selected={activeKind === kind}
            onClick={() => setActiveKind(kind)}
          >
            {humanizeKind(kind)}
          </FilterPill>
        ))}
      </div>

      {isLoading ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-32 w-full" radius={26} />
          <Skeleton className="h-32 w-full" radius={26} />
          <Skeleton className="h-32 w-full" radius={26} />
        </div>
      ) : isError ? (
        <ErrorState
          message="Deliverables could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void refetch()}
        />
      ) : !data || data.length === 0 ? (
        <EmptyState
          title="No deliverables yet"
          body="Generate a positioning, messaging, or strategy artifact and it will appear here with its quality gate verdict."
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="Nothing of this kind"
          body="No deliverables match the selected kind. Clear the filter to see everything."
        />
      ) : (
        <div className="flex flex-col gap-4">
          {filtered.map((deliverable) => (
            <DeliverableCard key={deliverable.id} deliverable={deliverable} />
          ))}
        </div>
      )}
    </PageShell>
  );
}
