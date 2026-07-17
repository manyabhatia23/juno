import { EmptyState, PageShell } from '../components/ui';

export default function Pulse() {
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">Pulse</h1>
      <EmptyState title="Coming in Round 2" body="Social pulse stats and directional charts will render here." />
    </PageShell>
  );
}
