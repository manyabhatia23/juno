import { useParams } from 'react-router-dom';
import { EmptyState, PageShell } from '../components/ui';

export default function StudyDetail() {
  const { id } = useParams<{ id: string }>();
  return (
    <PageShell>
      <h1 className="font-display text-[48px] leading-none tracking-[-1px] text-ink-black">
        Study {id}
      </h1>
      <EmptyState title="Coming in Round 2" body="Transcripts, themes, and the study report will render here." />
    </PageShell>
  );
}
