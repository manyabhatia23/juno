// Cleo shows before she sends: a report opens as a preview (the deck's slides,
// or the document itself) with the download one click away.

import { useEffect, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Download, Loader2, X } from 'lucide-react';
import { Markdown } from '../components/ui';
import { useBriefLatest, useDeck, useDeliverable } from '../lib/queries';
import { DeckViewer } from './Deck';

export type PreviewTarget =
  | { kind: 'deck'; title: string; href: string }
  | { kind: 'brief'; title: string; href: string }
  | { kind: 'deliverable'; id: string; title: string; href: string };

function Loading() {
  return (
    <div className="flex items-center justify-center gap-2 py-24 text-[14px] text-smoke">
      <Loader2 size={16} className="animate-spin" aria-hidden="true" /> Opening…
    </div>
  );
}

function Document({ markdown }: { markdown: string | undefined }) {
  if (markdown === undefined) return <Loading />;
  return (
    <article className="mx-auto max-w-[760px] rounded-[12px] bg-paper-white px-6 py-8 shadow-hairline md:px-12 md:py-12">
      {/* Evidence tags are for the Word copy's reviewers; the preview reads clean. */}
      <Markdown demoteHeadings>{markdown.replace(/\s*\[E:[^\]]*\]/g, '')}</Markdown>
    </article>
  );
}

function DeckBody() {
  const deck = useDeck().data;
  return deck ? <DeckViewer deck={deck} /> : <Loading />;
}

function BriefBody() {
  return <Document markdown={useBriefLatest().data?.markdown} />;
}

function DeliverableBody({ id }: { id: string }) {
  return <Document markdown={useDeliverable(id).data?.markdown} />;
}

export function ReportPreview({ target, onClose }: { target: PreviewTarget; onClose: () => void }) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    const { overflow } = document.body.style;
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
    };
  }, [onClose]);

  let body: ReactNode;
  if (target.kind === 'deck') body = <DeckBody />;
  else if (target.kind === 'brief') body = <BriefBody />;
  else body = <DeliverableBody id={target.id} />;

  // Portalled to <body>: the page's entrance transforms would otherwise trap
  // the fixed overlay inside the card.
  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex items-stretch justify-center bg-ink-black/40 p-0 backdrop-blur-sm sm:p-6"
      onClick={onClose}
      role="presentation"
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-label={`Preview: ${target.title}`}
        onClick={(event) => event.stopPropagation()}
        className="room-enter flex w-full max-w-[1100px] flex-col overflow-hidden bg-ash-mist shadow-glow sm:rounded-[18px]"
      >
        <header className="flex items-center gap-3 border-b border-gilt bg-paper-white px-4 py-3 md:px-6">
          <div className="flex min-w-0 flex-1 flex-col">
            <span className="text-[11px] font-medium tracking-[0.04em] text-smoke uppercase">Preview</span>
            <span className="truncate text-[16px] font-semibold text-ink-black">{target.title}</span>
          </div>
          <a
            href={target.href}
            className="inline-flex items-center gap-2 rounded-[10px] bg-ink-black px-4 py-2 text-[14px] font-medium text-paper-white hover:opacity-90"
          >
            <Download size={14} aria-hidden="true" />
            {target.kind === 'deck' ? 'Download PowerPoint' : 'Download Word'}
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close preview"
            className="flex h-9 w-9 items-center justify-center rounded-full text-smoke hover:bg-ash-mist hover:text-ink-black"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto px-3 py-6 md:px-8" data-lenis-prevent>
          {body}
        </div>
      </section>
    </div>,
    document.body,
  );
}
