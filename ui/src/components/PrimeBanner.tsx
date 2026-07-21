import type { PrimeStatus } from '../lib/api';

// A quiet, app-wide status pill that surfaces background persona priming on any
// route (not just the Personas tab). Shows only while a round is in flight, or
// while the server is still working toward target with auto-prime on; it hides
// itself once the pool is ready, capped, or when there is no brief to prime.
export function PrimeBanner({ status }: { status: PrimeStatus | undefined }) {
  if (!status) return null;
  const working =
    status.state === 'priming' || (status.state === 'needed' && status.auto_prime);
  if (!working) return null;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex justify-center px-4">
      <div className="pointer-events-auto flex items-center gap-3 rounded-full bg-paper-white px-5 py-3 shadow-glow">
        <span className="relative flex h-2.5 w-2.5" aria-hidden>
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-signal-blue opacity-60" />
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-signal-blue" />
        </span>
        <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-ink-black">
          Priming calibrated personas
        </span>
        <span className="text-[14px] leading-[1.3] tracking-[-0.28px] text-smoke">
          {status.active} of {status.target} ready
        </span>
      </div>
    </div>
  );
}
