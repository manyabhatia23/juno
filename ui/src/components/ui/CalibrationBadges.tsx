import { Badge } from './Badge';
import type { Calibration } from '../../lib/api';

interface CalibrationBadgesProps {
  calibration: Calibration | null;
}

// Tooltip copy naming what each internal metric actually measures, mirroring
// the ValidityFrame chips: every number on a synthetic surface explains itself.
const HINTS = {
  adherence:
    'Guideline adherence across calibration probes, 0-1. Internal check, not external validation.',
  consistency:
    'Answer consistency across repeated calibration probes, 0-1. Internal check, not external validation.',
  sycophancy:
    'Passed the sycophancy probe: pushed back on a flawed premise instead of agreeing. Internal check, not external validation.',
} as const;

/**
 * Render persona calibration metrics as canon badges: adherence, consistency,
 * and the honest-objection signal as neutral pills. Blue-tint stays reserved
 * for gate outcomes and live states, so calibration chips never compete with
 * PASS or decision readiness. Metrics that are absent are omitted, and the
 * component renders nothing when no metrics are present.
 */
export function CalibrationBadges({ calibration }: CalibrationBadgesProps) {
  if (!calibration) return null;
  const badges = [];
  if (typeof calibration.adherence === 'number') {
    badges.push(
      <Badge key="adherence" variant="neutral" className="cursor-help">
        <span title={HINTS.adherence}>adherence {calibration.adherence.toFixed(2)}</span>
      </Badge>,
    );
  }
  if (typeof calibration.consistency === 'number') {
    badges.push(
      <Badge key="consistency" variant="neutral" className="cursor-help">
        <span title={HINTS.consistency}>consistency {calibration.consistency.toFixed(2)}</span>
      </Badge>,
    );
  }
  if (calibration.sycophancy_ok === true) {
    badges.push(
      <Badge key="sycophancy" variant="neutral" className="cursor-help">
        <span title={HINTS.sycophancy}>objects honestly</span>
      </Badge>,
    );
  }
  if (badges.length === 0) return null;
  return <div className="flex flex-wrap gap-2">{badges}</div>;
}
