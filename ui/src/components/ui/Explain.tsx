import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Eye, X } from 'lucide-react';
import { cn } from '../../lib/cn';
import { EXPLANATIONS, type Topic } from '../../lib/explanations';

interface ExplainProps {
  topic: Topic;
  /** Lines specific to this experiment, shown under the general explanation. */
  extra?: ReactNode;
  className?: string;
  /** Where the popover opens on wide screens. */
  align?: 'left' | 'right';
}

/**
 * A quiet eye icon that opens a compact explanation: what a number, chart or
 * setting means, how it is worked out, how to read it, and the method behind
 * it for anyone who wants it. On narrow screens it rises as a bottom sheet.
 * Keyboard: Enter or Space opens, Escape closes, focus returns to the icon.
 */
export function Explain({ topic, extra, className, align = 'left' }: ExplainProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const text = EXPLANATIONS[topic];

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpen(false);
        button.current?.focus();
      }
    }
    function onClick(event: MouseEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onClick);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onClick);
    };
  }, [open]);

  return (
    <span ref={root} className={cn('relative inline-flex', className)}>
      <button
        ref={button}
        type="button"
        aria-label={`Explain: ${text.title}`}
        aria-expanded={open}
        aria-controls={id}
        onClick={(event) => {
          event.stopPropagation();
          setOpen((o) => !o);
        }}
        onKeyDown={(event) => event.stopPropagation()}
        className={cn(
          'inline-flex h-6 w-6 items-center justify-center rounded-full text-smoke transition-colors hover:bg-ash-mist hover:text-ink-black focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-signal-blue',
          open && 'bg-ash-mist text-ink-black',
        )}
      >
        <Eye size={15} aria-hidden />
      </button>
      {open ? (
        <div
          id={id}
          role="dialog"
          aria-label={text.title}
          onClick={(event) => event.stopPropagation()}
          className={cn(
            'z-40 flex w-auto flex-col gap-2 rounded-[18px] bg-paper-white p-4 text-left shadow-glow ring-1 ring-ink-black/10',
            'fixed inset-x-3 bottom-3 max-h-[70vh] overflow-y-auto',
            'sm:absolute sm:inset-auto sm:top-8 sm:max-h-none sm:w-[340px]',
            align === 'right' ? 'sm:right-0' : 'sm:left-0',
          )}
        >
          <div className="flex items-start justify-between gap-3">
            <span className="text-[14px] font-semibold tracking-[-0.28px] text-ink-black">{text.title}</span>
            <button
              type="button"
              aria-label="Close"
              onClick={() => {
                setOpen(false);
                button.current?.focus();
              }}
              className="-mr-1 -mt-1 inline-flex h-6 w-6 items-center justify-center rounded-full text-smoke hover:bg-ash-mist hover:text-ink-black"
            >
              <X size={14} aria-hidden />
            </button>
          </div>
          <p className="text-[13px] leading-[1.5] text-graphite">{text.meaning}</p>
          {text.computed ? (
            <p className="text-[13px] leading-[1.5] text-graphite">
              <span className="font-semibold text-ink-black">How it is worked out. </span>
              {text.computed}
            </p>
          ) : null}
          {text.reading ? (
            <p className="text-[13px] leading-[1.5] text-graphite">
              <span className="font-semibold text-ink-black">How to read it. </span>
              {text.reading}
            </p>
          ) : null}
          {extra ? <div className="flex flex-col gap-1.5 border-t border-ash-mist pt-2 text-[13px] leading-[1.5] text-graphite">{extra}</div> : null}
          {text.method ? (
            <details className="text-[12px] leading-[1.5] text-smoke">
              <summary className="cursor-pointer font-medium text-graphite">Method</summary>
              <p className="mt-1">{text.method}</p>
            </details>
          ) : null}
        </div>
      ) : null}
    </span>
  );
}
