import { useEffect, useId, useRef, useState } from 'react';
import { Check, ChevronDown, X } from 'lucide-react';
import { cn } from '../../lib/cn';

export interface FilterOption {
  key: string;
  label: string;
  count?: number;
}

interface FilterMenuProps {
  label: string;
  options: FilterOption[];
  picked: string[];
  onToggle: (key: string) => void;
  onClear?: () => void;
  /** Pick one value at a time; choosing another replaces it. */
  single?: boolean;
  className?: string;
}

/**
 * A filter folded into one button: "Age", or "Age · 18 to 24" once something
 * is picked. Clicking opens a short menu of options with counts; ticks mark
 * what is on. Escape or a click outside closes it and focus returns to the
 * button. On narrow screens the menu rises as a bottom sheet.
 */
export function FilterMenu({ label, options, picked, onToggle, onClear, single = false, className }: FilterMenuProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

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

  if (!options.length) return null;
  const active = picked.length > 0;
  const summary = picked.length === 1 ? options.find((o) => o.key === picked[0])?.label ?? '1' : String(picked.length);

  return (
    <div ref={root} className={cn('relative inline-flex', className)}>
      <button
        ref={button}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className={cn(
          'inline-flex max-w-[260px] items-center gap-1.5 rounded-[50px] px-4 py-2 text-[13px] font-medium leading-none tracking-[-0.01em] transition-colors duration-150',
          active ? 'bg-ink-black text-paper-white' : 'bg-paper-white text-graphite shadow-hairline hover:text-ink-black',
        )}
      >
        <span className="truncate">
          {label}
          {active ? <span className="opacity-80"> · {summary}</span> : null}
        </span>
        <ChevronDown size={14} className={cn('shrink-0 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {open ? (
        <div
          id={id}
          role="menu"
          aria-label={label}
          className={cn(
            'z-40 flex flex-col gap-0.5 rounded-[18px] bg-paper-white p-2 shadow-glow ring-1 ring-ink-black/10',
            'fixed inset-x-3 bottom-3 max-h-[60vh] overflow-y-auto',
            'sm:absolute sm:inset-auto sm:left-0 sm:top-10 sm:max-h-[360px] sm:min-w-[220px]',
          )}
        >
          <div className="flex items-center justify-between px-2 pb-1 pt-1">
            <span className="text-[12px] font-semibold uppercase tracking-[0.06em] text-smoke">{label}</span>
            {active && onClear ? (
              <button type="button" onClick={onClear} className="inline-flex items-center gap-1 text-[12px] font-medium text-signal-blue">
                <X size={12} aria-hidden /> Clear
              </button>
            ) : null}
          </div>
          {options.map((o) => {
            const on = picked.includes(o.key);
            return (
              <button
                key={o.key}
                type="button"
                role={single ? 'menuitemradio' : 'menuitemcheckbox'}
                aria-checked={on}
                onClick={() => {
                  onToggle(o.key);
                  if (single) setOpen(false);
                }}
                className={cn(
                  'flex items-center justify-between gap-3 rounded-[10px] px-2.5 py-2 text-left text-[13px] leading-[1.3] transition-colors hover:bg-ash-mist',
                  on ? 'font-medium text-ink-black' : 'text-graphite',
                )}
              >
                <span className="flex items-center gap-2">
                  <span className={cn('inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[5px] ring-1', on ? 'bg-ink-black text-paper-white ring-ink-black' : 'ring-ink-black/20')}>
                    {on ? <Check size={11} aria-hidden /> : null}
                  </span>
                  {o.label}
                </span>
                {typeof o.count === 'number' ? <span className="text-[12px] tabular-nums text-smoke">{o.count}</span> : null}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
