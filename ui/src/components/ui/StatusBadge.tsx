import { Badge, type BadgeVariant } from './Badge';
import { humanizeCriterion } from '../../lib/labels';

interface StatusBadgeProps {
  status: string;
}

// Map a lifecycle/job status to its canon badge variant. Active and completed
// read as the single chromatic accent; draft and running stay neutral; rejected
// and failed are outlined ghost pills. No red/green/amber semantics. The store
// carries both "complete" (older seeds/fixtures) and "completed" (pipeline).
const STATUS_VARIANTS: Record<string, BadgeVariant> = {
  active: 'blue-tint',
  complete: 'blue-tint',
  completed: 'blue-tint',
  draft: 'neutral',
  running: 'neutral',
  rejected: 'outline',
  failed: 'outline',
};

// Title-case display labels; raw store vocabulary never reaches the screen.
const STATUS_LABELS: Record<string, string> = {
  active: 'Active',
  complete: 'Completed',
  completed: 'Completed',
  draft: 'Draft',
  running: 'Running',
  rejected: 'Rejected',
  failed: 'Failed',
};

/**
 * Render a status string as a canon status badge. Unknown statuses fall back to
 * a neutral pill with a title-cased label. Running pulses to signal in-flight
 * work.
 */
export function StatusBadge({ status }: StatusBadgeProps) {
  const variant = STATUS_VARIANTS[status] ?? 'neutral';
  const label = STATUS_LABELS[status] ?? humanizeCriterion(status);
  return (
    <Badge variant={variant} className={status === 'running' ? 'animate-pulse' : undefined}>
      {label}
    </Badge>
  );
}
