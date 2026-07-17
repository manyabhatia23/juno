import { useParams } from 'react-router-dom';
import { EmptyState, PageShell } from '../components/ui';

export default function DeliverableDetail() {
  const { id } = useParams<{ id: string }>();
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">
        Deliverable {id}
      </h1>
      <EmptyState title="Coming in Round 2" body="The deliverable markdown and gate detail will render here." />
    </PageShell>
  );
}
