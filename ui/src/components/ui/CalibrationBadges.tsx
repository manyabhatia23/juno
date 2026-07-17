import { Badge } from './Badge';
import type { Calibration } from '../../lib/api';

interface CalibrationBadgesProps {
  calibration: Calibration | null;
}

/**
 * Render persona calibration metrics as canon badges: adherence and consistency
 * as neutral pills (two decimals), and an honest-objection signal as a blue-tint
 * pill when the sycophancy check passed. Metrics that are absent are omitted, and
 * the component renders nothing when no metrics are present.
 */
export function CalibrationBadges({ calibration }: CalibrationBadgesProps) {
  if (!calibration) return null;
  const badges = [];
  if (typeof calibration.adherence === 'number') {
    badges.push(
      <Badge key="adherence" variant="neutral">
        adherence {calibration.adherence.toFixed(2)}
      </Badge>,
    );
  }
  if (typeof calibration.consistency === 'number') {
    badges.push(
      <Badge key="consistency" variant="neutral">
        consistency {calibration.consistency.toFixed(2)}
      </Badge>,
    );
  }
  if (calibration.sycophancy_ok === true) {
    badges.push(
      <Badge key="sycophancy" variant="blue-tint">
        objects honestly
      </Badge>,
    );
  }
  if (badges.length === 0) return null;
  return <div className="flex flex-wrap gap-2">{badges}</div>;
}
