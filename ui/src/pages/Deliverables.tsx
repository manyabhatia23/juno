import { EmptyState, PageShell } from '../components/ui';

export default function Deliverables() {
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">
        Deliverables
      </h1>
      <EmptyState title="Coming in Round 2" body="Gated deliverables with verdict badges will be listed here." />
    </PageShell>
  );
}
