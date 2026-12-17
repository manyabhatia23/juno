import { useEffect, useState, type FormEvent } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Phone } from 'lucide-react';
import {
  Badge,
  Card,
  ErrorState,
  Eyebrow,
  PageShell,
  PageTitle,
  PillButton,
  Skeleton,
  TextInput,
} from '../components/ui';
import { usePersona, useChat, usePersonaHistory, useSavedChat, useSetPanel } from '../lib/queries';
import { HistoryList } from './Personas';
import type { ChatResponse, ChatTurn, Persona } from '../lib/api';
import { PersonaCall } from '../world/PersonaCall';
import { PersonaPortrait } from '../world/PersonaPortrait';
import { PersonaPoster } from '../world/PersonaPoster';

// How many evidence chips to show under a reply before collapsing to "+N".
const MAX_EVIDENCE_CHIPS = 6;

// The server returns plain {role, text} turns plus the evidence for the newest
// reply only. Keep the evidence already attached to earlier turns and pin the
// new evidence to the final persona turn.
function mergeTurns(previous: ChatTurn[], res: ChatResponse): ChatTurn[] {
  const merged = res.turns.map((turn, i) => ({
    ...turn,
    evidence_ids: previous[i]?.evidence_ids ?? turn.evidence_ids,
  }));
  const last = merged[merged.length - 1];
  if (last && last.role === 'persona') {
    merged[merged.length - 1] = { ...last, evidence_ids: res.evidence_ids };
  }
  return merged;
}

// "Based on" line: the evidence rows this reply rests on, as small chips.
function EvidenceChips({ ids }: { ids: string[] }) {
  if (ids.length === 0) return null;
  const shown = ids.slice(0, MAX_EVIDENCE_CHIPS);
  const extra = ids.length - shown.length;
  return (
    <div className="flex flex-wrap items-center gap-1.5 pl-8">
      <span className="text-[12px] leading-none tracking-[-0.24px] text-smoke">Based on</span>
      {shown.map((id) => (
        <Badge key={id} variant="neutral" className="font-mono text-[11px]">
          {id}
        </Badge>
      ))}
      {extra > 0 ? (
        <span className="text-[12px] leading-none tracking-[-0.24px] text-smoke">+{extra} more</span>
      ) : null}
    </div>
  );
}

function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '?';
  const letters = words.slice(0, 2).map((w) => w[0]?.toUpperCase() ?? '');
  return letters.join('') || '?';
}

// Persona avatar disc on the dusk gradient (the hero-only accent, reused at
// mark scale via the shared class). Sized for the header or beside bubbles.
function AvatarDisc({ name, size }: { name: string; size: 'sm' | 'lg' }) {
  return (
    <span
      aria-hidden="true"
      className={
        size === 'lg'
          ? 'bg-dusk-mark flex h-14 w-14 flex-none items-center justify-center rounded-full text-[16px] font-semibold text-paper-white'
          : 'bg-dusk-mark flex h-6 w-6 flex-none items-center justify-center rounded-full text-[10px] font-semibold text-paper-white'
      }
    >
      {initials(name)}
    </span>
  );
}

function HeaderCard({ persona, onCall, startOpen }: { persona: Persona; onCall: () => void; startOpen: boolean }) {
  const [open, setOpen] = useState(startOpen);
  const setPanel = useSetPanel();
  const meta: string[] = [];
  if (persona.occupation) meta.push(persona.occupation);
  if (typeof persona.age === 'number') meta.push(String(persona.age));
  if (persona.segment_name) meta.push(persona.segment_name);
  // Respondents built for experiments are not in the square. The switch here
  // adds them to the interactive panel (chats, calls and round tables) or,
  // for a promoted respondent, takes them back out. Calls are only offered
  // to people in the panel, the same rule the square follows.
  const inPanel = persona.in_panel ?? persona.status === 'active';
  const respondent = persona.role === 'respondent';
  const eligible = persona.status !== 'rejected' && persona.status !== 'retired';
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <div className="flex items-start gap-4">
        {open ? null : <PersonaPortrait persona={persona} size={56} />}
        {open ? null : (
          <div className="flex min-w-0 flex-col gap-1">
            <span className="text-[18px] font-semibold leading-[1.2] tracking-[-0.36px] text-ink-black">{persona.name}</span>
            {meta.length > 0 ? <span className="text-[14px] leading-[1.3] text-smoke">{meta.join(', ')}</span> : null}
            {respondent ? (
              <span className="text-[12px] leading-[1.3] text-smoke">{inPanel ? 'Built for experiments, now in the panel' : 'Built for experiments, not in the square'}</span>
            ) : null}
          </div>
        )}
        <div className="ml-auto flex shrink-0 flex-wrap items-center justify-end gap-2">
          <PillButton variant="ghost" onClick={() => setOpen(!open)}>
            {open ? 'Hide profile' : 'Show profile'}
          </PillButton>
          {eligible && !inPanel ? (
            <PillButton variant="ghost" disabled={setPanel.isPending} onClick={() => setPanel.mutate({ id: persona.id, panel: true })}>
              Add to interactive panel
            </PillButton>
          ) : null}
          {eligible && inPanel && respondent ? (
            <PillButton variant="ghost" disabled={setPanel.isPending} onClick={() => setPanel.mutate({ id: persona.id, panel: false })}>
              Remove from panel
            </PillButton>
          ) : null}
          {inPanel ? (
            <PillButton variant="primary" onClick={onCall}>
              <Phone size={14} aria-hidden="true" /> Call
            </PillButton>
          ) : null}
        </div>
      </div>
      {setPanel.isError ? <ErrorState className="py-0" message={setPanel.error.message} /> : null}
      {open ? <PersonaPoster personaId={persona.id} portrait={<PersonaPortrait persona={persona} size={120} />} /> : null}
    </Card>
  );
}

// What this person took part in, for the interviewer's reference. The server
// never feeds any of it back into the persona's prompt.
function HistoryCard({ personaId }: { personaId: string }) {
  const [open, setOpen] = useState(false);
  const history = usePersonaHistory(open ? personaId : null);
  return (
    <Card radius={22} className="flex flex-col gap-3">
      <button type="button" className="flex w-full items-center justify-between text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="text-[14px] font-semibold tracking-[-0.28px] text-ink-black">Took part in</span>
        <span className="text-[12px] text-smoke">{open ? 'Hide' : 'Show'}</span>
      </button>
      {open ? <HistoryList history={history.data} /> : null}
    </Card>
  );
}

// Opening prompts offered on the intro card. Selecting one fills the input draft
// so the interviewer can edit before sending; it never auto-sends.
const SUGGESTED_QUESTIONS = [
  'What problem are you solving?',
  'What do you use today?',
  'What would make you switch?',
  'How do you decide what to buy?',
];

function IntroCard({ name, onPick }: { name: string; onPick: (question: string) => void }) {
  return (
    <Card radius={26} className="flex flex-col gap-4">
      <PageTitle as="h2">Interview {name}</PageTitle>
      <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
        Ask a question to begin. This persona answers in character, drawing on its synthesized
        profile, beliefs, and backstory.
      </p>
      <div className="flex flex-col gap-2">
        <Eyebrow>Try asking</Eyebrow>
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((question) => (
            <PillButton key={question} variant="ghost" onClick={() => onPick(question)}>
              {question}
            </PillButton>
          ))}
        </div>
      </div>
    </Card>
  );
}

// Persona replies sit left as white glow-ring cards with a small speaker disc
// so transcripts stay legible in screenshots; the interviewer's own turns sit
// right with a signal-blue tint and ink text.
function MessageBubble({ turn, personaName }: { turn: ChatTurn; personaName: string }) {
  const isPersona = turn.role === 'persona';
  if (!isPersona) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-[14px] bg-signal-blue/[0.07] p-4">
          <p className="whitespace-pre-wrap text-[16px] leading-[1.35] tracking-[-0.32px] text-ink-black">
            {turn.text}
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-end justify-start gap-2">
        <AvatarDisc name={personaName} size="sm" />
        <div className="max-w-[85%] rounded-[14px] bg-paper-white p-4 shadow-glow">
          <p className="whitespace-pre-wrap text-[16px] leading-[1.35] tracking-[-0.32px] text-ink-black">
            {turn.text}
          </p>
        </div>
      </div>
      <EvidenceChips ids={turn.evidence_ids ?? []} />
    </div>
  );
}

// While the persona reply is in flight: a left-aligned typing bubble, which
// reads far better on stage than a pulsing button label.
function TypingBubble({ personaName }: { personaName: string }) {
  return (
    <div className="flex items-end justify-start gap-2">
      <AvatarDisc name={personaName} size="sm" />
      <div
        className="rounded-[14px] bg-paper-white px-4 py-3 shadow-glow"
        role="status"
        aria-label={`${personaName} is thinking`}
      >
        <span className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-smoke" />
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-smoke [animation-delay:150ms]" />
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-smoke [animation-delay:300ms]" />
        </span>
      </div>
    </div>
  );
}

export default function PersonaChat() {
  const { id = '' } = useParams<{ id: string }>();
  const personaQuery = usePersona(id);
  const savedChat = useSavedChat(id);
  const chat = useChat(id);

  // Local canonical turns: the API returns the full updated history on every
  // exchange, so we replace state with the server's array on success. The
  // conversation is saved server-side; chatId continues it on the next send.
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [chatId, setChatId] = useState<string | null>(null);
  const [resumed, setResumed] = useState(false);
  const [draft, setDraft] = useState('');
  // ?call=1 (from the phone button on a persona card) opens the call at once.
  const [searchParams, setSearchParams] = useSearchParams();
  const [onCall, setOnCall] = useState(searchParams.get('call') === '1');

  function endCall() {
    setOnCall(false);
    if (searchParams.has('call')) {
      const next = new URLSearchParams(searchParams);
      next.delete('call');
      setSearchParams(next, { replace: true });
    }
  }

  // Resume the latest saved conversation once, when it first loads.
  useEffect(() => {
    if (resumed || !savedChat.data) return;
    setResumed(true);
    if (savedChat.data.chat_id && savedChat.data.turns.length > 0) {
      setChatId(savedChat.data.chat_id);
      setTurns(savedChat.data.turns);
    }
  }, [resumed, savedChat.data]);

  function onReply(res: ChatResponse) {
    setChatId(res.chat_id);
    setTurns((previous) => mergeTurns(previous, res));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || chat.isPending) return;
    setDraft('');
    chat.mutate({ turns, message, chat_id: chatId }, { onSuccess: onReply });
  }

  function retry() {
    const last = chat.variables;
    if (!last) return;
    chat.mutate(last, { onSuccess: onReply });
  }

  function startOver() {
    if (chat.isPending) return;
    setChatId(null);
    setTurns([]);
  }

  // While a turn is in flight, show the just-sent interviewer message
  // optimistically ahead of the persona's reply.
  const pending =
    chat.isPending && chat.variables
      ? ([{ role: 'moderator', text: chat.variables.message }] as ChatTurn[])
      : [];
  const visible = [...turns, ...pending];

  if (personaQuery.isLoading) {
    return (
      <PageShell>
        <Skeleton className="mx-auto h-28 w-full max-w-[720px]" radius={26} />
        <Skeleton className="mx-auto h-64 w-full max-w-[720px]" radius={22} />
      </PageShell>
    );
  }

  if (personaQuery.isError || !personaQuery.data) {
    return (
      <PageShell>
        <ErrorState
          message="This persona could not be loaded. Check that the Agora backend is running, then try again."
          onRetry={() => void personaQuery.refetch()}
        />
      </PageShell>
    );
  }

  const persona = personaQuery.data;
  // Respondents built for experiments wait outside the panel: no interview
  // or call until they are promoted (the server refuses them too).
  const respondentOnly = persona.status === 'sample';

  return (
    <PageShell>
      <div className="mx-auto flex w-full max-w-[720px] flex-col gap-4">
        <HeaderCard persona={persona} onCall={() => setOnCall(true)} startOpen={turns.length === 0} />
        <HistoryCard personaId={persona.id} />
        {turns.length > 0 ? (
          <div className="flex items-center justify-between gap-3">
            <span className="text-[13px] leading-none tracking-[-0.26px] text-smoke">
              Saved conversation. It resumes when you come back.
            </span>
            <PillButton variant="ghost" onClick={startOver} disabled={chat.isPending}>
              New conversation
            </PillButton>
          </div>
        ) : null}
        {respondentOnly ? (
          <Card radius={26} className="flex flex-col gap-3">
            <PageTitle as="h2">Not in the panel yet</PageTitle>
            <p className="text-[16px] leading-[1.5] tracking-[-0.32px] text-smoke">
              {persona.name} was built as an experiment respondent. Interviews and calls open once they are added to the interactive panel, using the button above. Their part in any finished experiment stays frozen either way.
            </p>
          </Card>
        ) : visible.length === 0 ? (
          <IntroCard name={persona.name} onPick={setDraft} />
        ) : (
          visible.map((turn, i) => (
            <MessageBubble key={i} turn={turn} personaName={persona.name} />
          ))
        )}
        {chat.isPending ? <TypingBubble personaName={persona.name} /> : null}

        {chat.isError ? (
          <Card radius={22} className="shadow-hairline">
            <ErrorState
              className="py-0"
              message="That message did not go through. The persona service may be busy."
              onRetry={retry}
            />
          </Card>
        ) : null}

        {respondentOnly ? null : (
        <form onSubmit={submit} className="flex items-center gap-3">
          <TextInput
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={`Ask ${persona.name} a question`}
            disabled={chat.isPending}
            className="min-w-0 flex-1"
          />
          <PillButton type="submit" variant="primary" disabled={chat.isPending || !draft.trim()}>
            Send
          </PillButton>
        </form>
        )}
      </div>
      {onCall ? (
        <PersonaCall
          persona={persona}
          turns={turns}
          chatId={chatId}
          onReply={onReply}
          onClose={endCall}
        />
      ) : null}
    </PageShell>
  );
}
