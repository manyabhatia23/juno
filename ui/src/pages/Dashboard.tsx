import { DuskHero } from '../components/DuskHero';
import { EmptyState, PageShell, PillButton } from '../components/ui';

export default function Dashboard() {
  return (
    <PageShell>
      <DuskHero
        title="Agora"
        subtitle="Synthetic market research studio"
        action={<PillButton variant="hero">Run pipeline</PillButton>}
      />
      <EmptyState
        title="Dashboard"
        body="Coming in Round 2. Live status, briefs, and pipeline runs will land here."
      />
    </PageShell>
  );
}
