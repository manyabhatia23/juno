import { useParams } from 'react-router-dom';
import { EmptyState, PageShell } from '../components/ui';

export default function PersonaChat() {
  const { id } = useParams<{ id: string }>();
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">
        Persona {id}
      </h1>
      <EmptyState title="Coming in Round 2" body="Interview this persona through the chat interface here." />
    </PageShell>
  );
}
