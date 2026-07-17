import { Badge, type BadgeVariant } from './Badge';

interface StatusBadgeProps {
  status: string;
}

// Map a lifecycle/job status to its canon badge variant. Active and completed
// read as the single chromatic accent; draft and running stay neutral; rejected
// and failed are outlined ghost pills. No red/green/amber semantics.
const STATUS_VARIANTS: Record<string, BadgeVariant> = {
  active: 'blue-tint',
  completed: 'blue-tint',
  draft: 'neutral',
  running: 'neutral',
  rejected: 'outline',
  failed: 'outline',
};

/**
 * Render a status string as a canon status badge. Unknown statuses fall back to
 * a neutral pill showing the raw value. Running pulses to signal in-flight work.
 */
export function StatusBadge({ status }: StatusBadgeProps) {
  const variant = STATUS_VARIANTS[status] ?? 'neutral';
  return (
    <Badge variant={variant} className={status === 'running' ? 'animate-pulse' : undefined}>
      {status}
    </Badge>
  );
}
