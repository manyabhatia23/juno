import { useLocation } from 'react-router-dom';
import type { PrimeStatus } from '../lib/api';
import { PrimingPill } from './ui';

// A quiet, app-wide status pill that surfaces background persona priming on any
// route. Shows only while a round is in flight, or while the server is still
// working toward target with auto-prime on; it hides itself once the pool is
// ready, capped, or when there is no brief to prime. Suppressed on /personas,
// where the page renders its own inline PrimingPill card.
export function PrimeBanner({ status }: { status: PrimeStatus | undefined }) {
  const { pathname } = useLocation();
  if (!status) return null;
  const working =
    status.state === 'priming' || (status.state === 'needed' && status.auto_prime);
  if (!working || pathname === '/personas') return null;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex justify-center px-4">
      <div className="pointer-events-auto rounded-full bg-paper-white px-5 py-3 shadow-glow">
        <PrimingPill active={status.active} target={status.target} />
      </div>
    </div>
  );
}
