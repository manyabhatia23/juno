import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { Check, Minus } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from 'recharts';
import {
  Badge,
  Card,
  EmptyState,
  Markdown,
  PageShell,
  PillButton,
  Skeleton,
  StatCapsule,
} from '../components/ui';
import { usePulse, usePulses } from '../lib/queries';
import { cn } from '../lib/cn';

// Chart palette: the single chromatic accent plus grayscale neutrals only. No
// second hue anywhere, per the Portal hard rules.
const SIGNAL_BLUE = '#007aff';
const SMOKE = '#636363';
const ASH = '#f7f7f7';

// The pulse `stats` payload is typed as Record<string, unknown> in the frozen
// API client. These local shapes mirror the deterministic aggregation written
// by agora.pipeline.social_pulse.compute_pulse_stats.
interface BucketPoint {
  bucket_start: string;
  bucket_end: string;
  count: number;
}

interface SourceStat {
  reachable: boolean;
  fetched: number;
  total_mentions: number;
  off_topic: number;
  mentions_by_bucket?: BucketPoint[];
}

interface PulseStats {
  total_mentions_deduped?: number;
  cross_source_duplicates_removed?: number;
  sources?: Record<string, SourceStat>;
}

function readStats(stats: Record<string, unknown> | undefined): PulseStats {
  return (stats ?? {}) as unknown as PulseStats;
}

function formatDay(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

// Time-of-day for the pulse selector captions. Two pulses of the same query on
// the same day are told apart by their creation time.
function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}

// Editorial error block: a plain-spoken sentence and a ghost retry pill.
function ErrorBlock({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col items-start gap-4 py-8">
      <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
        {message}
      </p>
      <PillButton variant="ghost" onClick={onRetry}>
        Try again
      </PillButton>
    </div>
  );
}

function ChartTooltip({ active, payload, label }: TooltipProps<number, string>) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="rounded-[16px] bg-paper-white px-3 py-2 shadow-glow">
      <div className="text-[12px] tracking-[-0.24px] text-smoke">{label}</div>
      <div className="text-[14px] font-semibold tracking-[-0.28px] text-ink-black">
        {payload[0]?.value} mentions
      </div>
    </div>
  );
}

function PulseDetail({ id }: { id: string }) {
  const pulse = usePulse(id);
  const [showDigest, setShowDigest] = useState(false);

  const chartData = useMemo(() => {
    const sources = readStats(pulse.data?.stats).sources ?? {};
    const byBucket = new Map<string, number>();
    for (const source of Object.values(sources)) {
      for (const bucket of source.mentions_by_bucket ?? []) {
        byBucket.set(
          bucket.bucket_start,
          (byBucket.get(bucket.bucket_start) ?? 0) + bucket.count,
        );
      }
    }
    return [...byBucket.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([start, count]) => ({ label: formatDay(start), count }));
  }, [pulse.data]);

  if (pulse.isLoading) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-28 w-full" radius={22} />
        <Skeleton className="h-[220px] w-full" radius={22} />
        <Skeleton className="h-40 w-full" radius={22} />
      </div>
    );
  }

  if (pulse.isError || !pulse.data) {
    return (
      <ErrorBlock
        message="This pulse could not be loaded. The digest may still be generating."
        onRetry={() => void pulse.refetch()}
      />
    );
  }

  const data = pulse.data;
  const stats = readStats(data.stats);
  const sources = stats.sources ?? {};
  const sourceRows = Object.entries(sources);
  const reachableCount = sourceRows.filter(([, source]) => source.reachable).length;
  const relevant = stats.total_mentions_deduped ?? data.total_relevant;
  const dupes = stats.cross_source_duplicates_removed ?? 0;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
          {data.query}
        </h2>
        <p className="mt-1 text-[12px] tracking-[-0.24px] text-smoke">
          last {data.window_days}d &middot; {formatDate(data.created_at)}
        </p>
      </div>

      <Card radius={22}>
        <div className="grid grid-cols-3 gap-4">
          <StatCapsule label="relevant mentions" value={relevant.toLocaleString()} />
          <StatCapsule label="dupes removed" value={dupes.toLocaleString()} />
          <StatCapsule
            label="sources reachable"
            value={`${reachableCount}/${sourceRows.length}`}
          />
        </div>
      </Card>

      <Card radius={22} className="flex flex-col gap-4">
        <span className="text-[12px] font-medium uppercase tracking-[-0.24px] text-smoke">
          Mentions over time
        </span>
        {chartData.length === 0 ? (
          <p className="text-[14px] tracking-[-0.28px] text-smoke">
            No mentions bucketed in this window.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={ASH} />
              <XAxis
                dataKey="label"
                tick={{ fill: SMOKE, fontSize: 12 }}
                tickLine={false}
                axisLine={{ stroke: ASH }}
              />
              <YAxis
                allowDecimals={false}
                width={32}
                tick={{ fill: SMOKE, fontSize: 12 }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: ASH }} />
              <Bar dataKey="count" fill={SIGNAL_BLUE} radius={[6, 6, 0, 0]} maxBarSize={40} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </Card>

      <Card radius={22} className="flex flex-col gap-4">
        <span className="text-[12px] font-medium uppercase tracking-[-0.24px] text-smoke">
          By source
        </span>
        {sourceRows.length === 0 ? (
          <p className="text-[14px] tracking-[-0.28px] text-smoke">No sources recorded.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[14px] text-graphite">
              <thead>
                <tr>
                  <th className="border-b border-ash-mist px-3 py-2 text-left font-semibold text-ink-black">
                    Source
                  </th>
                  <th className="border-b border-ash-mist px-3 py-2 text-right font-semibold text-ink-black">
                    Fetched
                  </th>
                  <th className="border-b border-ash-mist px-3 py-2 text-right font-semibold text-ink-black">
                    In window
                  </th>
                  <th className="border-b border-ash-mist px-3 py-2 text-right font-semibold text-ink-black">
                    Off topic
                  </th>
                  <th className="border-b border-ash-mist px-3 py-2 text-center font-semibold text-ink-black">
                    Reachable
                  </th>
                </tr>
              </thead>
              <tbody>
                {sourceRows.map(([name, source]) => (
                  <tr key={name}>
                    <td className="border-b border-ash-mist px-3 py-2 align-top">{name}</td>
                    <td className="border-b border-ash-mist px-3 py-2 text-right align-top tabular-nums">
                      {source.fetched}
                    </td>
                    <td className="border-b border-ash-mist px-3 py-2 text-right align-top tabular-nums">
                      {source.total_mentions}
                    </td>
                    <td className="border-b border-ash-mist px-3 py-2 text-right align-top tabular-nums">
                      {source.off_topic}
                    </td>
                    <td className="border-b border-ash-mist px-3 py-2 text-center align-top">
                      {source.reachable ? (
                        <Check size={16} className="inline text-signal-blue" aria-label="reachable" />
                      ) : (
                        <Minus size={16} className="inline text-smoke" aria-label="unreachable" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {data.markdown ? (
        <div className="flex flex-col gap-4">
          <PillButton variant="ghost" onClick={() => setShowDigest((open) => !open)}>
            {showDigest ? 'Hide digest' : 'Full digest'}
          </PillButton>
          {showDigest ? (
            <Card radius={22}>
              <Markdown>{data.markdown}</Markdown>
            </Card>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export default function Pulse() {
  const navigate = useNavigate();
  const pulses = usePulses();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const list = pulses.data;
  useEffect(() => {
    if (!selectedId && list && list.length > 0) {
      // Default selection is the latest pulse (the API returns newest first).
      setSelectedId(list[0].id);
    }
  }, [list, selectedId]);

  let body: ReactNode;
  if (pulses.isLoading) {
    body = (
      <div className="grid gap-6 lg:grid-cols-[minmax(0,360px)_1fr]">
        <div className="flex flex-col gap-4">
          <Skeleton className="h-40 w-full" radius={22} />
          <Skeleton className="h-40 w-full" radius={22} />
        </div>
        <Skeleton className="h-96 w-full" radius={22} />
      </div>
    );
  } else if (pulses.isError) {
    body = (
      <ErrorBlock
        message="Social pulses could not be loaded right now."
        onRetry={() => void pulses.refetch()}
      />
    );
  } else if (!list || list.length === 0) {
    body = (
      <EmptyState
        title="No pulses yet"
        body="Run a social pulse to track mentions of a company or product across communities."
        cta={{ label: 'Run a pulse', onClick: () => navigate('/run') }}
      />
    );
  } else {
    body = (
      <div className="grid gap-6 lg:grid-cols-[minmax(0,360px)_1fr]">
        <div className="flex flex-col gap-4">
          {list.map((pulse) => {
            const active = pulse.id === selectedId;
            return (
              <Card
                key={pulse.id}
                interactive
                radius={22}
                role="button"
                tabIndex={0}
                aria-pressed={active}
                onClick={() => setSelectedId(pulse.id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    setSelectedId(pulse.id);
                  }
                }}
                className={cn(
                  'flex flex-col gap-3',
                  active && 'outline outline-1 outline-signal-blue',
                )}
              >
                <div className="flex items-start justify-between gap-3">
                  <span className="text-[16px] font-semibold leading-tight tracking-[-0.32px] text-ink-black">
                    {pulse.query}
                  </span>
                  {pulse.directional ? <Badge variant="neutral">directional</Badge> : null}
                </div>
                <span className="text-[12px] tracking-[-0.24px] text-smoke">
                  last {pulse.window_days}d &middot; {formatDate(pulse.created_at)} &middot;{' '}
                  {formatTime(pulse.created_at)}
                </span>
                <StatCapsule label="total relevant" value={pulse.total_relevant.toLocaleString()} />
              </Card>
            );
          })}
        </div>
        <div>{selectedId ? <PulseDetail id={selectedId} /> : null}</div>
      </div>
    );
  }

  return (
    <PageShell>
      <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        Pulse
      </h1>
      {body}
    </PageShell>
  );
}
