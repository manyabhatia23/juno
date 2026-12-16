// Charts for the experiment dashboard. Palette is the Portal canon: the single
// signal-blue accent marks the highlighted variant, everything else is ink,
// graphite, smoke and ash. No red or green anywhere; verdicts are words.

import { useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ErrorBar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from 'recharts';
import type { MetricAnalysis, Profitability, RespondentRow } from '../../lib/api';
import { formatEstimate, formatMoney } from '../../lib/explain';
import { cn } from '../../lib/cn';

export const BLUE = 'var(--color-signal-blue)';
export const GRAPHITE = 'var(--color-graphite)';
export const SMOKE = 'var(--color-smoke)';
export const ASH = 'var(--color-ash-mist)';
const SERIES = [GRAPHITE, SMOKE, '#9a9a9a', '#b8b8b8', '#d2d2d2'];

/** Short name for a variant: its letter and, when there is one, its name. */
export function variantLabel(letter: string, names: Record<string, string>): string {
  const name = names[letter];
  return name && name !== letter ? `${letter}: ${name}` : letter;
}

function TooltipBox({ title, lines }: { title: string; lines: string[] }) {
  return (
    <div className="rounded-[14px] bg-paper-white px-3 py-2 shadow-glow">
      <div className="text-[12px] tracking-[-0.24px] text-smoke">{title}</div>
      {lines.map((line) => (
        <div key={line} className="text-[13px] font-medium tracking-[-0.26px] text-ink-black">
          {line}
        </div>
      ))}
    </div>
  );
}

// ------------------------------------------------------------ bars with CI

interface BarDatum {
  letter: string;
  label: string;
  estimate: number;
  error: [number, number];
  ci: [number, number] | null;
  n: number;
  highlight: boolean;
}

export function BarsWithCi({
  metric,
  names,
  highlight,
  height = 240,
}: {
  metric: MetricAnalysis;
  names: Record<string, string>;
  highlight: string | null;
  height?: number;
}) {
  const binary = metric.type === 'binary';
  const data = useMemo<BarDatum[]>(() => {
    const rows = metric.comparison?.variants ?? [];
    return [...rows]
      .sort((a, b) => a.letter.localeCompare(b.letter))
      .filter((row) => row.estimate !== null)
      .map((row) => {
        const estimate = row.estimate ?? 0;
        const ci = row.ci;
        return {
          letter: row.letter,
          label: variantLabel(row.letter, names),
          estimate,
          error: ci ? [Math.max(0, estimate - ci[0]), Math.max(0, ci[1] - estimate)] : [0, 0],
          ci,
          n: row.n,
          highlight: row.letter === highlight,
        };
      });
  }, [metric, names, highlight]);
  const domain: [number, number] = binary
    ? [0, 1]
    : [metric.scale?.[0] ?? 0, metric.scale?.[1] ?? 'auto' as unknown as number];
  if (!data.length) return <ChartEmpty />;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 12, right: 12, left: -12, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={ASH} />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: SMOKE }} />
        <YAxis
          domain={domain}
          tickLine={false}
          axisLine={false}
          width={44}
          tick={{ fontSize: 12, fill: SMOKE }}
          tickFormatter={(value: number) => formatEstimate(value, binary, 1)}
        />
        <Tooltip
          cursor={{ fill: ASH }}
          content={({ active, payload }: TooltipProps<number, string>) => {
            const item = payload?.[0]?.payload as BarDatum | undefined;
            if (!active || !item) return null;
            return (
              <TooltipBox
                title={item.label}
                lines={[
                  `${binary ? 'Rate' : 'Mean'} ${formatEstimate(item.estimate, binary)}`,
                  `95% CI ${item.ci ? `${formatEstimate(item.ci[0], binary)} to ${formatEstimate(item.ci[1], binary)}` : 'n/a'}`,
                  `n = ${item.n}`,
                ]}
              />
            );
          }}
        />
        <Bar dataKey="estimate" radius={[8, 8, 0, 0]} maxBarSize={56} isAnimationActive={false}>
          {data.map((item) => (
            <Cell key={item.letter} fill={item.highlight ? BLUE : GRAPHITE} />
          ))}
          <ErrorBar dataKey="error" width={8} strokeWidth={1.5} stroke="var(--color-ink-black)" direction="y" />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

// ------------------------------------------------------------- paired plot

/** One line per respondent from their score on the first variant to the second. */
export function PairedSlope({
  metric,
  respondents,
  letters,
  names,
  onPick,
}: {
  metric: MetricAnalysis;
  respondents: RespondentRow[];
  letters: [string, string];
  names: Record<string, string>;
  onPick?: (personaId: string) => void;
}) {
  const [left, right] = letters;
  const scale = metric.scale ?? [0, 1];
  const rows = useMemo(
    () =>
      respondents
        .map((row) => {
          const a = row.variants[left]?.measures[metric.key];
          const b = row.variants[right]?.measures[metric.key];
          if (!a?.length || !b?.length) return null;
          const mean = (values: number[]) => values.reduce((s, v) => s + v, 0) / values.length;
          return { id: row.persona_id, name: row.name, a: mean(a), b: mean(b) };
        })
        .filter((row): row is { id: string; name: string; a: number; b: number } => row !== null),
    [respondents, left, right, metric.key],
  );
  if (!rows.length) return <ChartEmpty />;
  const width = 560;
  const height = 240;
  const pad = { top: 16, bottom: 28, left: 56, right: 56 };
  const y = (value: number) =>
    pad.top + (height - pad.top - pad.bottom) * (1 - (value - scale[0]) / (scale[1] - scale[0] || 1));
  const up = rows.filter((r) => r.b > r.a).length;
  const down = rows.filter((r) => r.b < r.a).length;
  const same = rows.length - up - down;
  return (
    <div className="flex flex-col gap-2">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full" role="img" aria-label="Paired scores">
        {[scale[0], (scale[0] + scale[1]) / 2, scale[1]].map((tick) => (
          <g key={tick}>
            <line x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} stroke={ASH} />
            <text x={pad.left - 8} y={y(tick) + 4} textAnchor="end" fontSize={11} fill={SMOKE}>
              {tick}
            </text>
          </g>
        ))}
        {rows.map((row) => {
          const stroke = row.b > row.a ? BLUE : row.b < row.a ? GRAPHITE : SMOKE;
          return (
            <g
              key={row.id}
              className={cn(onPick && 'cursor-pointer')}
              onClick={() => onPick?.(row.id)}
              opacity={0.75}
            >
              <title>{`${row.name}: ${left} ${row.a.toFixed(1)}, ${right} ${row.b.toFixed(1)}`}</title>
              <line x1={pad.left} y1={y(row.a)} x2={width - pad.right} y2={y(row.b)} stroke={stroke} strokeWidth={1.25} />
              <circle cx={pad.left} cy={y(row.a)} r={3} fill={stroke} />
              <circle cx={width - pad.right} cy={y(row.b)} r={3} fill={stroke} />
            </g>
          );
        })}
        <text x={pad.left} y={height - 8} textAnchor="middle" fontSize={12} fill={SMOKE}>
          {variantLabel(left, names)}
        </text>
        <text x={width - pad.right} y={height - 8} textAnchor="middle" fontSize={12} fill={SMOKE}>
          {variantLabel(right, names)}
        </text>
      </svg>
      <p className="text-[12px] tracking-[-0.24px] text-smoke">
        Each line is one respondent. {up} scored {right} higher, {down} scored {left} higher, {same} gave the same score.
      </p>
    </div>
  );
}

// ------------------------------------------------------------ distribution

export function DistributionBars({
  metric,
  names,
  highlight,
  height = 220,
}: {
  metric: MetricAnalysis;
  names: Record<string, string>;
  highlight: string | null;
  height?: number;
}) {
  const letters = Object.keys(metric.distribution).sort();
  const data = useMemo(() => {
    const first = metric.distribution[letters[0]] ?? [];
    return first.map((point, index) => {
      const row: Record<string, number | string> = { label: point.label };
      letters.forEach((letter) => {
        row[letter] = metric.distribution[letter]?.[index]?.count ?? 0;
      });
      return row;
    });
  }, [metric, letters]);
  if (!letters.length || !data.length) return <ChartEmpty />;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 12, right: 12, left: -12, bottom: 0 }} barGap={2}>
        <CartesianGrid vertical={false} stroke={ASH} />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: SMOKE }} />
        <YAxis tickLine={false} axisLine={false} width={40} allowDecimals={false} tick={{ fontSize: 12, fill: SMOKE }} />
        <Tooltip
          cursor={{ fill: ASH }}
          content={({ active, payload, label }: TooltipProps<number, string>) => {
            if (!active || !payload?.length) return null;
            return (
              <TooltipBox
                title={`Answer: ${String(label)}`}
                lines={payload.map((p) => `${variantLabel(String(p.dataKey), names)}: ${p.value} respondents`)}
              />
            );
          }}
        />
        {letters.map((letter, index) => (
          <Bar
            key={letter}
            dataKey={letter}
            fill={letter === highlight ? BLUE : SERIES[index % SERIES.length]}
            radius={[6, 6, 0, 0]}
            maxBarSize={32}
            isAnimationActive={false}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

// ----------------------------------------------------------------- heatmap

/** Mean or rate per segment and variant, shaded by value in the single accent. */
export function SegmentHeatmap({
  metric,
  names,
  onPick,
}: {
  metric: MetricAnalysis;
  names: Record<string, string>;
  onPick?: (segmentId: string) => void;
}) {
  const binary = metric.type === 'binary';
  const letters = Object.keys(metric.distribution).sort();
  const values = metric.by_segment.flatMap((row) =>
    letters.map((l) => row.cells[l]?.estimate).filter((v): v is number => v !== null && v !== undefined),
  );
  if (!values.length) return <ChartEmpty />;
  const low = binary ? 0 : Math.min(...values);
  const high = binary ? 1 : Math.max(...values);
  const shade = (value: number | null | undefined) => {
    if (value === null || value === undefined) return 'transparent';
    const t = high === low ? 0.5 : (value - low) / (high - low);
    return `color-mix(in srgb, var(--color-signal-blue) ${Math.round(8 + t * 72)}%, var(--color-paper-white))`;
  };
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[420px] border-separate border-spacing-1 text-[13px] tracking-[-0.26px]">
        <thead>
          <tr className="text-smoke">
            <th className="px-2 py-1 text-left font-medium">Segment</th>
            {letters.map((letter) => (
              <th key={letter} className="px-2 py-1 text-center font-medium">
                {variantLabel(letter, names)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {metric.by_segment.map((row) => (
            <tr key={row.segment_id}>
              <td className="px-2 py-1 text-ink-black">
                {onPick ? (
                  <button type="button" className="text-left hover:text-signal-blue" onClick={() => onPick(row.segment_id)}>
                    {row.segment}
                  </button>
                ) : (
                  row.segment
                )}
              </td>
              {letters.map((letter) => {
                const cell = row.cells[letter];
                return (
                  <td
                    key={letter}
                    className="rounded-[8px] px-2 py-2 text-center text-ink-black tabular-nums"
                    style={{ background: shade(cell?.estimate) }}
                    title={`${row.segment}, ${variantLabel(letter, names)}: ${formatEstimate(cell?.estimate, binary)} (n = ${cell?.n ?? 0})`}
                  >
                    {formatEstimate(cell?.estimate, binary)}
                    <span className="ml-1 text-[11px] text-smoke">n={cell?.n ?? 0}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-[12px] text-smoke">Darker is higher. Segment reads are exploratory: small groups swing easily.</p>
    </div>
  );
}

// ------------------------------------------------------------ profitability

export function ProfitBars({
  profitability,
  names,
  height = 220,
}: {
  profitability: Profitability;
  names: Record<string, string>;
  height?: number;
}) {
  const data = profitability.variants
    .filter((row) => row.net_per_mille !== null)
    .map((row) => {
      const net = row.net_per_mille ?? 0;
      return {
        letter: row.letter,
        label: variantLabel(row.letter, names),
        net,
        error: row.ci ? [Math.max(0, net - row.ci[0]), Math.max(0, row.ci[1] - net)] : [0, 0],
        ci: row.ci,
        cost: row.cost_per_mille,
        gross: row.gross_per_mille,
        best: row.letter === profitability.best,
      };
    });
  if (!data.length) return <ChartEmpty />;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={ASH} />
        <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: SMOKE }} />
        <YAxis tickLine={false} axisLine={false} width={56} tick={{ fontSize: 12, fill: SMOKE }} tickFormatter={(v: number) => formatMoney(v)} />
        <Tooltip
          cursor={{ fill: ASH }}
          content={({ active, payload }: TooltipProps<number, string>) => {
            const item = payload?.[0]?.payload as (typeof data)[number] | undefined;
            if (!active || !item) return null;
            return (
              <TooltipBox
                title={item.label}
                lines={[
                  `Net per 1,000: ${formatMoney(item.net)}`,
                  `Gross ${formatMoney(item.gross)} minus cost ${formatMoney(item.cost)}`,
                  `95% CI ${item.ci ? `${formatMoney(item.ci[0])} to ${formatMoney(item.ci[1])}` : 'n/a'}`,
                ]}
              />
            );
          }}
        />
        <Bar dataKey="net" radius={[8, 8, 0, 0]} maxBarSize={56} isAnimationActive={false}>
          {data.map((item) => (
            <Cell key={item.letter} fill={item.best ? BLUE : GRAPHITE} />
          ))}
          <ErrorBar dataKey="error" width={8} strokeWidth={1.5} stroke="var(--color-ink-black)" direction="y" />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function ChartEmpty() {
  return (
    <div className="flex h-40 items-center justify-center rounded-[14px] bg-ash-mist text-[13px] text-smoke">
      Nothing to chart for this view.
    </div>
  );
}
