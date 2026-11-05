import { useEffect, useMemo, useState, type FormEvent } from 'react';
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  Eyebrow,
  FilterPill,
  PageShell,
  PageTitle,
  PillButton,
  SelectInput,
  Skeleton,
  TextArea,
} from '../components/ui';
import { cn } from '../lib/cn';
import { usePanels, usePanelTable, usePanelWall, usePersonas } from '../lib/queries';
import type { Panel as PanelSession, PanelKind, PanelTurn, PersonaSummary, WallResult } from '../lib/api';

const MODES: ReadonlyArray<{ key: PanelKind; label: string; hint: string }> = [
  {
    key: 'table',
    label: 'Round table',
    hint: 'Personas answer one after another, each hearing what the others said.',
  },
  {
    key: 'wall',
    label: 'Reaction wall',
    hint: 'Each persona reacts to your concept on its own: reaction, objection, would share.',
  },
];

const ROUND_OPTIONS = [1, 2, 3];
const RECENT_SESSIONS = 8;

function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters = words.slice(0, 2).map((w) => w[0]?.toUpperCase() ?? '');
  return letters.join('') || '?';
}

function Avatar({ name }: { name: string }) {
  return (
    <span
      aria-hidden="true"
      className="bg-dusk-mark flex h-8 w-8 flex-none items-center justify-center rounded-full text-[11px] font-semibold text-paper-white"
    >
      {initials(name)}
    </span>
  );
}

// Persona strip: every active persona as a toggle. All start selected.
function PersonaStrip({
  personas,
  selected,
  onToggle,
}: {
  personas: PersonaSummary[];
  selected: Set<string>;
  onToggle: (id: string) => void;
}) {
  return (
    <div className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]">
      {personas.map((persona) => {
        const on = selected.has(persona.id);
        return (
          <button
            key={persona.id}
            type="button"
            aria-pressed={on}
            onClick={() => onToggle(persona.id)}
            className={cn(
              'flex shrink-0 items-center gap-2 rounded-[50px] py-1.5 pl-1.5 pr-4 transition-colors',
              'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-blue',
              on
                ? 'bg-[rgba(201,162,92,0.12)] text-signal-blue'
                : 'bg-paper-white text-smoke shadow-hairline opacity-70',
            )}
          >
            <Avatar name={persona.name} />
            <span className="flex flex-col items-start">
              <span className="text-[14px] font-semibold leading-[1.1] tracking-[-0.28px]">
                {persona.name}
              </span>
              {persona.occupation ? (
                <span className="text-[12px] leading-[1.2] tracking-[-0.24px] text-smoke">
                  {persona.occupation}
                </span>
              ) : null}
            </span>
          </button>
        );
      })}
    </div>
  );
}

function TableTranscript({ prompt, turns }: { prompt: string; turns: PanelTurn[] }) {
  const multiRound = turns.some((turn) => turn.round > 1);
  return (
    <div className="flex flex-col gap-3">
      <Card radius={22} glow={false} className="bg-[rgba(201,162,92,0.06)]">
        <Eyebrow>Moderator</Eyebrow>
        <p className="mt-1 whitespace-pre-wrap text-[16px] leading-[1.4] tracking-[-0.32px] text-ink-black">
          {prompt}
        </p>
      </Card>
      {turns.map((turn, i) => (
        <div key={`${turn.round}-${turn.position}`} className="flex flex-col gap-2">
          {multiRound && (i === 0 || turns[i - 1]?.round !== turn.round) ? (
            <Eyebrow>Round {turn.round}</Eyebrow>
          ) : null}
          <div className="flex items-start gap-3">
            <Avatar name={turn.persona_name} />
            <Card radius={22} className="flex-1">
              <span className="text-[14px] font-semibold tracking-[-0.28px] text-ink-black">
                {turn.persona_name}
              </span>
              <p className="mt-1 whitespace-pre-wrap text-[16px] leading-[1.4] tracking-[-0.32px] text-ink-black">
                {turn.text}
              </p>
            </Card>
          </div>
        </div>
      ))}
    </div>
  );
}

function ReactionWall({ wall }: { wall: WallResult }) {
  const { summary } = wall;
  return (
    <div className="flex flex-col gap-3">
      <Card radius={22} glow={false} className="flex flex-col gap-1">
        <Eyebrow>Concept</Eyebrow>
        <p className="whitespace-pre-wrap text-[16px] leading-[1.4] tracking-[-0.32px] text-ink-black">
          {wall.concept}
        </p>
        <p className="mt-2 text-[14px] leading-[1.4] tracking-[-0.28px] text-graphite">
          {summary.responded > 0 && summary.share_rate !== null
            ? `Would share: ${summary.would_share} of ${summary.responded} (${Math.round(
                summary.share_rate * 100,
              )}%).`
            : 'No persona gave a usable answer.'}
          {summary.failed > 0 ? ` ${summary.failed} unreadable answer(s) not counted.` : ''}
        </p>
        <p className="text-[12px] leading-[1.4] tracking-[-0.24px] text-smoke">
          Synthetic panel: a hypothesis to test, not a forecast.
        </p>
      </Card>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {wall.reactions.map((item) => (
          <Card key={item.persona_id} radius={22} className="flex flex-col gap-2">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2">
                <Avatar name={item.persona_name} />
                <span className="text-[14px] font-semibold tracking-[-0.28px] text-ink-black">
                  {item.persona_name}
                </span>
              </span>
              {item.error ? (
                <Badge variant="outline">No answer</Badge>
              ) : (
                <Badge variant={item.would_share ? 'blue-tint' : 'neutral'}>
                  {item.would_share ? 'Would share' : 'Would not share'}
                </Badge>
              )}
            </div>
            {item.error ? (
              <p className="text-[14px] leading-[1.4] text-smoke">{item.error}</p>
            ) : (
              <>
                <p className="text-[15px] leading-[1.4] tracking-[-0.3px] text-ink-black">
                  {item.reaction}
                </p>
                <p className="text-[14px] leading-[1.4] tracking-[-0.28px] text-graphite">
                  <span className="font-semibold">Objection: </span>
                  {item.objection}
                </p>
              </>
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}

function SessionView({ session }: { session: PanelSession }) {
  return session.kind === 'table' ? (
    <TableTranscript prompt={session.prompt} turns={session.result} />
  ) : (
    <ReactionWall wall={session.result} />
  );
}

export default function Panel() {
  const personasQuery = usePersonas('active');
  const panelsQuery = usePanels();
  const table = usePanelTable();
  const wall = usePanelWall();

  const [mode, setMode] = useState<PanelKind>('wall');
  const [text, setText] = useState('');
  const [rounds, setRounds] = useState(1);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [initialised, setInitialised] = useState(false);
  const [shownId, setShownId] = useState<string | null>(null);

  const personas = useMemo(() => personasQuery.data ?? [], [personasQuery.data]);

  // Select every active persona once they first load.
  useEffect(() => {
    if (initialised || personas.length === 0) return;
    setInitialised(true);
    setSelected(new Set(personas.map((persona) => persona.id)));
  }, [initialised, personas]);

  const running = table.isPending || wall.isPending;
  const error = mode === 'table' ? table.error : wall.error;
  const sessions = panelsQuery.data ?? [];
  const shown = sessions.find((session) => session.id === shownId) ?? null;

  function toggle(id: string) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = text.trim();
    if (!value || running || selected.size === 0) return;
    // Keep the strip's order so the round table speaks left to right.
    const ids = personas.filter((p) => selected.has(p.id)).map((p) => p.id);
    const onSuccess = (session: PanelSession) => setShownId(session.id);
    if (mode === 'table') {
      table.mutate({ prompt: value, persona_ids: ids, rounds }, { onSuccess });
    } else {
      wall.mutate({ concept: value, persona_ids: ids }, { onSuccess });
    }
  }

  if (personasQuery.isLoading) {
    return (
      <PageShell>
        <Skeleton className="h-16 w-full" radius={22} />
        <Skeleton className="h-48 w-full" radius={26} />
      </PageShell>
    );
  }

  if (personasQuery.isError) {
    return (
      <PageShell>
        <ErrorState
          message="Personas could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void personasQuery.refetch()}
        />
      </PageShell>
    );
  }

  if (personas.length === 0) {
    return (
      <PageShell>
        <EmptyState
          title="No active personas yet"
          body="Generate personas first (agora personas generate), then bring them into the room here."
        />
      </PageShell>
    );
  }

  const activeMode = MODES.find((m) => m.key === mode) ?? MODES[0];

  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[880px] flex-col gap-5">
        <div className="flex flex-col gap-2">
          <PageTitle>Panel</PageTitle>
          <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
            Put your personas in a room together. Tap a persona to leave them out.
          </p>
        </div>

        <PersonaStrip personas={personas} selected={selected} onToggle={toggle} />

        <Card radius={26} className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-2">
            {MODES.map((m) => (
              <FilterPill key={m.key} selected={mode === m.key} onClick={() => setMode(m.key)}>
                {m.label}
              </FilterPill>
            ))}
          </div>
          <p className="text-[14px] leading-[1.4] tracking-[-0.28px] text-smoke">{activeMode.hint}</p>
          <form onSubmit={submit} className="flex flex-col gap-3">
            <TextArea
              rows={3}
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder={
                mode === 'table'
                  ? 'What should the group discuss? e.g. What makes you trust a beauty brand?'
                  : 'Paste the caption or concept to test'
              }
              disabled={running}
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              {mode === 'table' ? (
                <SelectInput
                  value={String(rounds)}
                  onChange={(event) => setRounds(Number(event.target.value))}
                  disabled={running}
                  className="w-[160px]"
                >
                  {ROUND_OPTIONS.map((n) => (
                    <option key={n} value={n}>
                      {n} round{n > 1 ? 's' : ''}
                    </option>
                  ))}
                </SelectInput>
              ) : (
                <span />
              )}
              <PillButton
                type="submit"
                variant="primary"
                disabled={running || !text.trim() || selected.size === 0}
              >
                {running
                  ? 'Listening to the panel...'
                  : `Ask ${selected.size} persona${selected.size === 1 ? '' : 's'}`}
              </PillButton>
            </div>
          </form>
          {error ? (
            <ErrorState
              className="py-0"
              message={`The panel did not finish: ${error.message}`}
            />
          ) : null}
        </Card>

        {running ? <Skeleton className="h-48 w-full" radius={22} /> : null}
        {!running && shown ? <SessionView session={shown} /> : null}

        {sessions.length > 0 ? (
          <div className="flex flex-col gap-2">
            <Eyebrow>Earlier sessions</Eyebrow>
            <div className="flex flex-col gap-2">
              {sessions.slice(0, RECENT_SESSIONS).map((session) => (
                <Card
                  key={session.id}
                  radius={22}
                  interactive
                  role="button"
                  tabIndex={0}
                  onClick={() => setShownId(session.id)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') setShownId(session.id);
                  }}
                  className={cn(
                    'flex items-center justify-between gap-3 py-3',
                    session.id === shownId && 'shadow-glow',
                  )}
                >
                  <span className="truncate text-[14px] tracking-[-0.28px] text-ink-black">
                    {session.prompt}
                  </span>
                  <Badge variant="neutral">
                    {session.kind === 'table' ? 'Round table' : 'Reaction wall'}
                  </Badge>
                </Card>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </PageShell>
  );
}
