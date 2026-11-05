import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { PillButton } from '../components/ui';
import { cn } from '../lib/cn';
import { AgentSeal } from './AgentSeal';
import { setGuide } from './guide';
import { roomById, ROOMS, type Room, type SceneKind } from './rooms';
import { Scene } from './Scene';

interface Choice {
  text: string;
  room: SceneKind;
}

interface Question {
  ask: string;
  choices: Choice[];
}

const QUESTIONS: Question[] = [
  {
    ask: 'It is the night before a launch. What keeps you awake?',
    choices: [
      { text: 'Not knowing whether the facts hold up', room: 'library' },
      { text: 'Wondering what customers will really say', room: 'agora' },
      { text: 'The words still do not sound like them', room: 'scriptorium' },
      { text: 'Two good ideas, and no way to choose', room: 'observatory' },
      { text: 'Too many moving parts to keep in my head', room: 'atrium' },
    ],
  },
  {
    ask: 'Which would you rather be handed?',
    choices: [
      { text: 'A brief where every claim has a source', room: 'library' },
      { text: 'An hour across the table from your customer', room: 'agora' },
      { text: 'A page of phrases lifted from real reviews', room: 'scriptorium' },
      { text: 'A scorecard ranking your options', room: 'observatory' },
      { text: 'A finished deck, bound and ready', room: 'archive' },
    ],
  },
  {
    ask: 'Choose a light to work by.',
    choices: [
      { text: 'Lamplight between tall shelves', room: 'library' },
      { text: 'Sun on a crowded square', room: 'agora' },
      { text: 'A candle on a writing desk', room: 'scriptorium' },
      { text: 'Starlight through a telescope', room: 'observatory' },
      { text: 'A lantern in a stone vault', room: 'archive' },
      { text: 'Gold at the end of the afternoon', room: 'atrium' },
    ],
  },
];

// Most-chosen room wins; a tie goes to the most recent answer among the tied.
function decide(answers: SceneKind[]): Room {
  const counts = new Map<SceneKind, number>();
  answers.forEach((id) => counts.set(id, (counts.get(id) ?? 0) + 1));
  const best = Math.max(...counts.values());
  const winner = [...answers].reverse().find((id) => counts.get(id) === best) ?? 'atrium';
  return roomById(winner) ?? ROOMS[0];
}

interface OracleProps {
  onClose: () => void;
  onGo: (room: Room) => void;
}

/**
 * The oracle: three questions under the night sky, then your guide steps out
 * of the light. The match is remembered in this browser.
 */
export function Oracle({ onClose, onGo }: OracleProps) {
  const [answers, setAnswers] = useState<SceneKind[]>([]);
  const step = answers.length;
  const done = step >= QUESTIONS.length;
  const guide = done ? decide(answers) : null;

  useEffect(() => {
    if (guide) setGuide(guide.id);
  }, [guide]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Seek your guide"
      className="veil fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <Scene kind="observatory" className="absolute inset-0 h-full w-full" />
      <div className="absolute inset-0 bg-[rgba(10,10,30,0.55)]" aria-hidden="true" />
      <button
        type="button"
        onClick={onClose}
        aria-label="Close"
        className="absolute top-5 right-5 rounded-full p-2 text-paper-white/80 hover:bg-paper-white/10"
      >
        <X size={22} />
      </button>

      <div className="relative flex w-full max-w-[640px] flex-col items-center gap-7 text-center">
        {!done ? (
          <div key={step} className="room-enter flex w-full flex-col items-center gap-7">
            <span className="font-display text-[11px] tracking-[0.3em] text-gilt-soft uppercase">
              Question {step + 1} of {QUESTIONS.length}
            </span>
            <h2 className="font-display text-[26px] leading-[1.25] tracking-[0.03em] text-paper-white md:text-[32px]">
              {QUESTIONS[step].ask}
            </h2>
            <ul className="flex w-full flex-col gap-3">
              {QUESTIONS[step].choices.map((choice) => (
                <li key={choice.text}>
                  <button
                    type="button"
                    onClick={() => setAnswers([...answers, choice.room])}
                    className={cn(
                      'w-full rounded-[18px] border border-gilt/50 bg-[rgba(20,18,45,0.55)] px-5 py-3.5',
                      'text-[19px] italic text-paper-white backdrop-blur-sm transition-colors',
                      'hover:border-gilt hover:bg-[rgba(201,162,92,0.18)]',
                    )}
                  >
                    {choice.text}
                  </button>
                </li>
              ))}
            </ul>
            <div className="flex gap-2" aria-hidden="true">
              {QUESTIONS.map((q, i) => (
                <span
                  key={q.ask}
                  className={cn('h-1.5 w-8 rounded-full', i <= step ? 'bg-gilt' : 'bg-paper-white/25')}
                />
              ))}
            </div>
          </div>
        ) : guide ? (
          <div className="flex flex-col items-center gap-6">
            <div className="reveal-glow relative">
              <span
                className="absolute inset-[-60px] rounded-full bg-[radial-gradient(circle,rgba(255,226,150,0.65),transparent_65%)]"
                aria-hidden="true"
              />
              <AgentSeal room={guide} size={132} className="relative" />
            </div>
            <span className="font-display text-[11px] tracking-[0.3em] text-gilt-soft uppercase">
              Your guide is
            </span>
            <h2 className="font-display text-[44px] leading-none tracking-[0.06em] text-paper-white">
              {guide.agent}
            </h2>
            <p className="text-[15px] font-display tracking-[0.14em] text-gilt-soft uppercase">
              {guide.role} · {guide.name}
            </p>
            <p className="max-w-[460px] text-[20px] italic text-paper-white/90">“{guide.greeting}”</p>
            <div className="flex flex-wrap justify-center gap-3">
              <PillButton variant="primary" onClick={() => onGo(guide)}>
                Follow {guide.agent}
              </PillButton>
              <PillButton variant="heroGhost" onClick={() => setAnswers([])}>
                Ask again
              </PillButton>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
