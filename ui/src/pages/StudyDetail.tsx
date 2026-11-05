import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useParams } from 'react-router-dom';
import { ChevronDown } from 'lucide-react';
import { cn } from '../lib/cn';
import { humanizeKind } from '../lib/labels';
import { useStudy, useStudyReport, useStudyThemes, useValidations } from '../lib/queries';
import {
  ApiError,
  type ChatTurn,
  type Study,
  type Theme,
  type ThemeQuote,
  type Transcript,
} from '../lib/api';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  FilterPill,
  Markdown,
  PageShell,
  PageTitle,
  Skeleton,
  StatusBadge,
  ValidityFrame,
} from '../components/ui';

type Pane = 'transcripts' | 'themes' | 'questions' | 'report';

// Tooltip caveat carried on every decision-readiness badge. Read verbatim from
// the research-question spine contract: readiness is evidential strength across
// the synthetic panel, never a claim of market validity.
const READINESS_CAVEAT =
  'Decision-readiness is synthetic-panel evidential strength (breadth across ' +
  'personas and coding stability), not market validity. Validate with real ' +
  'people before deciding.';

// Page-level framing: the banner body carries the readiness legend, so no
// floating fine print is needed near the findings list.
const VALIDITY_BODY =
  'Transcripts, themes, and coverage below are LLM simulations from your ' +
  'brief. Decision-readiness reflects synthetic-panel evidential strength ' +
  '(breadth across personas and coding stability), not market validity. ' +
  'Validate with real people before deciding.';

// A single chat turn. Moderator questions read as smoke italic prefixed with a
// bold Q; persona replies are graphite body copy.
function TurnRow({ turn, highlighted }: { turn: ChatTurn; highlighted?: boolean }) {
  const content =
    turn.role === 'moderator' ? (
      <p className="text-[14px] italic leading-[1.4] tracking-[-0.28px] text-smoke">
        <span className="font-semibold not-italic text-ink-black">Q</span> {turn.text}
      </p>
    ) : (
      <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-graphite">{turn.text}</p>
    );
  if (!highlighted) return content;
  return (
    <div className="-mx-3 rounded-[12px] bg-[rgba(201,162,92,0.08)] px-3 py-2 ring-1 ring-signal-blue">
      {content}
    </div>
  );
}

function TranscriptCard({
  transcript,
  open,
  onToggle,
  highlightTurn,
}: {
  transcript: Transcript;
  open: boolean;
  onToggle: () => void;
  highlightTurn?: number;
}) {
  const turnRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (open && highlightTurn != null && turnRef.current) {
      turnRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [open, highlightTurn]);
  return (
    <Card radius={26}>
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
            <div key={index} ref={index === highlightTurn ? turnRef : undefined}>
              <TurnRow turn={turn} highlighted={index === highlightTurn} />
            </div>
          ))}
        </div>
      ) : null}
    </Card>
  );
}

type QuoteFocus = { transcriptId: string; turnIdx: number };

function TranscriptsPane({
  transcripts,
  focus,
}: {
  transcripts: Transcript[];
  focus: QuoteFocus | null;
}) {
  const [openIds, setOpenIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (focus) {
      setOpenIds((prev) => new Set(prev).add(focus.transcriptId));
    }
  }, [focus]);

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
          highlightTurn={focus?.transcriptId === transcript.id ? focus.turnIdx : undefined}
        />
      ))}
    </div>
  );
}

function ThemeCard({
  theme,
  personaCount,
  personaNames,
  researchQuestions,
  onQuoteClick,
}: {
  theme: Theme;
  personaCount: number;
  personaNames: Record<string, string>;
  researchQuestions: string[];
  onQuoteClick: (quote: ThemeQuote) => void;
}) {
  const reliabilityPct = Math.round(theme.agreement * 100);
  const breadthLabel =
    personaCount > 0
      ? `Breadth: ${theme.support} of ${personaCount} interviewed personas`
      : `Breadth: ${theme.support} ${theme.support === 1 ? 'persona' : 'personas'}`;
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
          {/* Readiness leads: the product's headline signal takes the canon
              caution treatment so it never blends into the process metrics. */}
          <Badge variant="outline" className="cursor-help font-semibold">
            <span title={READINESS_CAVEAT}>
              Decision-readiness: {theme.decision_readiness_label}
            </span>
          </Badge>
          <Badge variant="neutral" className="cursor-help">
            <span title="How many distinct interviewed personas voiced this theme (k of N interviewed). Breadth across the panel, not market prevalence.">
              {breadthLabel}
            </span>
          </Badge>
          <Badge variant="neutral" className="cursor-help">
            <span title="Share of independent re-coding passes over the same transcripts in which this theme reappeared. Measures coding stability, not market agreement.">
              Coder reliability: {reliabilityPct}% of coding passes
            </span>
          </Badge>
        </div>
        {theme.research_question_ids.length > 0 ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[12px] font-medium tracking-[-0.24px] text-smoke">
              Maps to:
            </span>
            {theme.research_question_ids.map((qid) => (
              <Badge key={qid} variant="neutral" className="cursor-help">
                <span title={researchQuestions[qid] ?? `Question ${qid + 1}`}>
                  Q{qid + 1}
                </span>
              </Badge>
            ))}
          </div>
        ) : null}
        {theme.quotes.length > 0 ? (
          <div className="mt-1 flex flex-col gap-3">
            {theme.quotes.map((quote, index) => (
              <button
                type="button"
                key={index}
                onClick={() => onQuoteClick(quote)}
                className="group rounded-[22px] bg-ash-mist p-4 text-left transition-colors hover:bg-[rgba(201,162,92,0.06)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-blue"
              >
                <p className="text-[16px] italic leading-[1.5] tracking-[-0.32px] text-graphite">
                  {quote.text}
                </p>
                <span className="mt-2 flex items-center gap-2 text-[12px] tracking-[-0.24px] text-smoke">
                  {quote.persona_id ? (
                    personaNames[quote.persona_id] ? (
                      <span title={quote.persona_id}>{personaNames[quote.persona_id]}</span>
                    ) : (
                      <span className="font-mono">{quote.persona_id}</span>
                    )
                  ) : null}
                  <span className="text-signal-blue opacity-0 transition-opacity group-hover:opacity-100">
                    View in transcript &rarr;
                  </span>
                </span>
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </Card>
  );
}

function ThemesPane({
  studyId,
  personaCount,
  personaNames,
  researchQuestions,
  onQuoteClick,
}: {
  studyId: string;
  personaCount: number;
  personaNames: Record<string, string>;
  researchQuestions: string[];
  onQuoteClick: (quote: ThemeQuote) => void;
}) {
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
    return <ErrorState message="Themes could not be loaded. Check that the Agora backend is running, then try again." onRetry={() => void refetch()} />;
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
        <ThemeCard
          key={theme.id}
          theme={theme}
          personaCount={personaCount}
          personaNames={personaNames}
          researchQuestions={researchQuestions}
          onQuoteClick={onQuoteClick}
        />
      ))}
    </div>
  );
}

function QuestionCard({
  question,
  index,
  children,
}: {
  question: string;
  index: number;
  children?: ReactNode;
}) {
  return (
    <Card radius={26}>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline gap-2">
          <span className="text-[12px] font-semibold tracking-[-0.24px] text-signal-blue">
            Q{index + 1}
          </span>
          <p className="text-[16px] font-semibold leading-[1.35] tracking-[-0.32px] text-ink-black">
            {question}
          </p>
        </div>
        {children}
      </div>
    </Card>
  );
}

function QuestionsPane({ study, studyId }: { study: Study; studyId: string }) {
  const { data: themes } = useStudyThemes(studyId);
  const questions = study.research_questions;
  const total = questions.length;
  const unanswered = study.unanswered_research_questions;
  const mappingComplete =
    study.research_question_mapping === 'complete' && unanswered !== null;

  // No research questions on this study at all: gentle empty state.
  if (study.research_question_mapping === 'none' || total === 0) {
    return (
      <EmptyState
        title="No research questions"
        body="This study did not declare explicit research questions."
      />
    );
  }

  // Mapping not computed yet: list the questions but never mark anything a gap.
  if (!mappingComplete) {
    return (
      <div className="flex flex-col gap-4">
        <Card radius={22} glow={false}>
          <p className="text-[14px] leading-[1.4] tracking-[-0.28px] text-graphite">
            Question coverage unavailable - re-run the report to map findings to
            questions.
          </p>
        </Card>
        {questions.map((question, index) => (
          <QuestionCard key={index} question={question} index={index} />
        ))}
      </div>
    );
  }

  const unansweredSet = new Set(unanswered);
  const answeredCount = total - unansweredSet.size;
  const coverageByIndex = new Map(
    study.research_question_coverage.map((entry) => [entry.index, entry]),
  );

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[14px] font-medium leading-[1.4] tracking-[-0.28px] text-graphite">
        {answeredCount} of {total} questions drew at least one synthetic finding.
      </p>
      {questions.map((question, index) => {
        const isGap = unansweredSet.has(index);
        const themeCount = coverageByIndex.get(index)?.theme_count ?? 0;
        const mapped = (themes ?? []).filter((theme) =>
          theme.research_question_ids.includes(index),
        );
        return (
          <QuestionCard key={index} question={question} index={index}>
            {isGap ? (
              <div className="flex flex-col gap-2">
                <Badge variant="outline">Evidence gap: no synthetic findings</Badge>
                <p className="text-[14px] leading-[1.4] tracking-[-0.28px] text-smoke">
                  No coded theme mapped to this question. Treat it as an open
                  question for real-world research.
                </p>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                <Badge variant="neutral">
                  {themeCount} synthetic {themeCount === 1 ? 'finding' : 'findings'}
                </Badge>
                {mapped.length > 0 ? (
                  <ul className="flex flex-col gap-2">
                    {mapped.map((theme) => (
                      <li
                        key={theme.id}
                        className="flex flex-wrap items-center gap-2 rounded-[16px] bg-ash-mist px-3 py-2"
                      >
                        <span className="text-[14px] font-medium leading-[1.35] tracking-[-0.28px] text-ink-black">
                          {theme.label}
                        </span>
                        <Badge variant="neutral" className="cursor-help">
                          <span title={READINESS_CAVEAT}>
                            {theme.decision_readiness_label}
                          </span>
                        </Badge>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            )}
          </QuestionCard>
        );
      })}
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
    return (
      <ErrorState
        message="The report could not be loaded. Check that the Agora backend is running, then try again."
        onRetry={() => void refetch()}
      />
    );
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

// Findings first, provenance one click away: quote-click already jumps into
// the matching transcript.
const TABS: { key: Pane; label: string }[] = [
  { key: 'themes', label: 'Themes' },
  { key: 'questions', label: 'Questions' },
  { key: 'transcripts', label: 'Transcripts' },
  { key: 'report', label: 'Report' },
];

function StudyHeader({ study }: { study: Study }) {
  return (
    <div className="flex flex-col gap-4">
      <PageTitle className="max-w-[820px]">{study.goal}</PageTitle>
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
  const { data: validations } = useValidations();
  const [pane, setPane] = useState<Pane>('themes');
  const [focus, setFocus] = useState<QuoteFocus | null>(null);

  const handleQuoteClick = (quote: ThemeQuote) => {
    setFocus({ transcriptId: quote.transcript_id, turnIdx: quote.turn_idx });
    setPane('transcripts');
  };

  return (
    <PageShell>
      {isLoading ? (
        <>
          <Skeleton className="h-12 w-3/4" radius={16} />
          <Skeleton className="h-64 w-full" radius={26} />
        </>
      ) : isError || !data ? (
        <ErrorState
          message="This study could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void refetch()}
        />
      ) : (
        <>
          <StudyHeader study={data.study} />

          <ValidityFrame
            variant="banner"
            body={VALIDITY_BODY}
            personaCount={data.study.persona_count}
            validationCount={validations?.length ?? 0}
          />

          <div className="flex flex-wrap gap-2">
            {TABS.map((tab) => (
              <FilterPill
                key={tab.key}
                selected={pane === tab.key}
                onClick={() => setPane(tab.key)}
              >
                {tab.label}
              </FilterPill>
            ))}
          </div>

          {pane === 'transcripts' ? (
            <TranscriptsPane transcripts={data.transcripts} focus={focus} />
          ) : pane === 'themes' ? (
            <ThemesPane
              studyId={studyId}
              personaCount={data.study.interviewed_persona_count}
              personaNames={Object.fromEntries(
                data.transcripts.map((t) => [t.persona_id, t.persona_name]),
              )}
              researchQuestions={data.study.research_questions}
              onQuoteClick={handleQuoteClick}
            />
          ) : pane === 'questions' ? (
            <QuestionsPane study={data.study} studyId={studyId} />
          ) : (
            <ReportPane studyId={studyId} />
          )}
        </>
      )}
    </PageShell>
  );
}
