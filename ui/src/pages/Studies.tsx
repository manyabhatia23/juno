import { EmptyState, PageShell } from '../components/ui';

export default function Studies() {
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">Studies</h1>
      <EmptyState title="Coming in Round 2" body="Study runs, transcripts, and themes will be listed here." />
    </PageShell>
  );
}
