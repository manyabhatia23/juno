import { EmptyState, PageShell } from '../components/ui';

export default function Brief() {
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">Brief</h1>
      <EmptyState title="Coming in Round 2" body="The latest market brief will render here as an editorial column." />
    </PageShell>
  );
}
