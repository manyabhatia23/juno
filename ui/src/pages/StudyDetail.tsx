import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { ChevronDown } from 'lucide-react';
import { cn } from '../lib/cn';
import { humanizeKind } from '../lib/labels';
import { useStudy, useStudyReport, useStudyThemes } from '../lib/queries';
import { ApiError, type ChatTurn, type Study, type Theme, type Transcript } from '../lib/api';
import {
  Badge,
  Card,
  EmptyState,
  Markdown,
  PageShell,
  PillButton,
  Skeleton,
  StatusBadge,
} from '../components/ui';

type Pane = 'transcripts' | 'themes' | 'report';

// A single chat turn. Moderator questions read as smoke italic prefixed with a
// bold Q; persona replies are graphite body copy.
function TurnRow({ turn }: { turn: ChatTurn }) {
  if (turn.role === 'moderator') {
    return (
      <p className="text-[14px] italic leading-[1.4] tracking-[-0.28px] text-smoke">
        <span className="font-semibold not-italic text-ink-black">Q</span> {turn.text}
      </p>
    );
  }
  return (
    <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-graphite">{turn.text}</p>
  );
}

function TranscriptCard({
  transcript,
  open,
  onToggle,
}: {
  transcript: Transcript;
  open: boolean;
  onToggle: () => void;
}) {
  return (
    <Card radius={22}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="-mx-3 flex w-[calc(100%+1.5rem)] items-center justify-between gap-4 rounded-[16px] px-3 py-2 text-left transition-colors hover:bg-ash-mist"
      >
        <span className="text-[16px] font-semibold leading-[1.35] tracking-[-0.32px] text-ink-black">
          {transcript.persona_name}
        </span>
        <span className="flex items-center gap-2 text-[12px] font-medium tracking-[-0.24px] text-smoke">
          {transcript.turns.length} turns
          <ChevronDown size={16} className={cn('transition-transform', open && 'rotate-180')} />
        </span>
      </button>
      {open ? (
        <div className="mt-4 flex flex-col gap-3 border-t border-ash-mist pt-4">
          {transcript.turns.map((turn, index) => (
            <TurnRow key={index} turn={turn} />
          ))}
        </div>
      ) : null}
    </Card>
  );
}

function TranscriptsPane({ transcripts }: { transcripts: Transcript[] }) {
  const [openIds, setOpenIds] = useState<Set<string>>(new Set());

  if (transcripts.length === 0) {
    return (
      <EmptyState
        title="No transcripts"
        body="This study has no recorded interviews yet."
      />
    );
  }

  const toggle = (id: string) => {
    setOpenIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  return (
    <div className="flex flex-col gap-4">
      {transcripts.map((transcript) => (
        <TranscriptCard
          key={transcript.id}
          transcript={transcript}
          open={openIds.has(transcript.id)}
          onToggle={() => toggle(transcript.id)}
        />
      ))}
    </div>
  );
}

function ThemeCard({ theme }: { theme: Theme }) {
  return (
    <Card radius={26}>
      <div className="flex flex-col gap-3">
        <p className="text-[16px] font-semibold leading-[1.35] tracking-[-0.32px] text-ink-black">
          {theme.label}
        </p>
        <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-graphite">
          {theme.description}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral">
            {theme.support} {theme.support === 1 ? 'persona' : 'personas'}
          </Badge>
          <Badge variant="neutral">{Math.round(theme.agreement * 100)}% of runs</Badge>
        </div>
        {theme.quotes.length > 0 ? (
          <div className="mt-1 flex flex-col gap-3">
            {theme.quotes.map((quote, index) => (
              <div key={index} className="rounded-[22px] bg-ash-mist p-4">
                <p className="text-[16px] italic leading-[1.5] tracking-[-0.32px] text-graphite">
                  {quote.text}
                </p>
                {quote.persona_id ? (
                  <p className="mt-2 font-mono text-[12px] tracking-[-0.24px] text-smoke">
                    {quote.persona_id}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </Card>
  );
}

function ThemesPane({ studyId }: { studyId: string }) {
  const { data, isLoading, isError, refetch } = useStudyThemes(studyId);

  if (isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-32 w-full" radius={26} />
        <Skeleton className="h-32 w-full" radius={26} />
      </div>
    );
  }
  if (isError) {
    return <LoadError onRetry={() => void refetch()} />;
  }
  if (!data || data.length === 0) {
    return (
      <EmptyState
        title="No themes yet"
        body="Coded themes appear once the study analysis has run."
      />
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {data.map((theme) => (
        <ThemeCard key={theme.id} theme={theme} />
      ))}
    </div>
  );
}

function ReportPane({ studyId }: { studyId: string }) {
  const { data, isLoading, error, isError, refetch } = useStudyReport(studyId);

  if (isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-10 w-2/3" radius={16} />
        <Skeleton className="h-64 w-full" radius={22} />
      </div>
    );
  }
  if (isError) {
    if (error instanceof ApiError && error.status === 404) {
      return (
        <EmptyState
          title="No report yet"
          body="This study has no written report. Generate one with `agora study report` and it will render here."
        />
      );
    }
    return <LoadError onRetry={() => void refetch()} />;
  }
  if (!data) {
    return (
      <EmptyState
        title="No report yet"
        body="This study has no written report. Generate one with `agora study report` and it will render here."
      />
    );
  }
  return <Markdown>{data.markdown}</Markdown>;
}

function LoadError({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex flex-col items-start gap-4 py-8">
      <h2 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        Something went sideways
      </h2>
      <p className="max-w-[520px] text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
        We could not load this just now. Try again in a moment.
      </p>
      <PillButton variant="ghost" onClick={onRetry}>
        Retry
      </PillButton>
    </div>
  );
}

const TABS: { key: Pane; label: string }[] = [
  { key: 'transcripts', label: 'Transcripts' },
  { key: 'themes', label: 'Themes' },
  { key: 'report', label: 'Report' },
];

function StudyHeader({ study }: { study: Study }) {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="max-w-[820px] font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        {study.goal}
      </h1>
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="neutral">{humanizeKind(study.kind)}</Badge>
        <StatusBadge status={study.status} />
      </div>
    </div>
  );
}

export default function StudyDetail() {
  const { id } = useParams<{ id: string }>();
  const studyId = id ?? '';
  const { data, isLoading, isError, refetch } = useStudy(studyId);
  const [pane, setPane] = useState<Pane>('transcripts');

  return (
    <PageShell>
      {isLoading ? (
        <>
          <Skeleton className="h-12 w-3/4" radius={16} />
          <Skeleton className="h-64 w-full" radius={26} />
        </>
      ) : isError || !data ? (
        <LoadError onRetry={() => void refetch()} />
      ) : (
        <>
          <StudyHeader study={data.study} />

          <div className="flex flex-wrap gap-2">
            {TABS.map((tab) => (
              <PillButton
                key={tab.key}
                variant={pane === tab.key ? 'primary' : 'ghost'}
                onClick={() => setPane(tab.key)}
              >
                {tab.label}
              </PillButton>
            ))}
          </div>

          {pane === 'transcripts' ? (
            <TranscriptsPane transcripts={data.transcripts} />
          ) : pane === 'themes' ? (
            <ThemesPane studyId={studyId} />
          ) : (
            <ReportPane studyId={studyId} />
          )}
        </>
      )}
    </PageShell>
  );
}
