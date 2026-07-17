import { EmptyState, PageShell } from '../components/ui';

export default function Personas() {
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">Personas</h1>
      <EmptyState title="Coming in Round 2" body="Synthetic persona cards and calibration badges will appear here." />
    </PageShell>
  );
}
