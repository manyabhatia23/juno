import { useMemo, useRef, useState, type DragEvent, type FormEvent } from 'react';
import { ExternalLink, FileUp, Link2, Loader2, Search } from 'lucide-react';
import { PageShell, PageTitle } from '../components/ui';
import { cn } from '../lib/cn';
import { formatDate } from '../lib/format';
import { useAddLink, useSources, useUploadSources } from '../lib/queries';

const TYPE_LABELS: Record<string, string> = {
  web: 'Web page',
  upload: 'Your file',
  reddit: 'Reddit',
  reddit_comment: 'Reddit',
  youtube: 'YouTube',
  youtube_comment: 'YouTube',
  instagram_post: 'Instagram',
  instagram_comment: 'Instagram',
  instagram_message: 'Instagram',
  amazon_review: 'Amazon review',
  shopify_order: 'Shopify',
  shopify_customer: 'Shopify',
  support_ticket: 'Support ticket',
  survey_response: 'Survey',
  meta_post: 'Meta post',
};

// What to bring, in the words a marketer would use.
const IDEAS = [
  'Instagram data download (the ZIP’s JSON files)',
  'Amazon, Trustpilot or other review exports (CSV)',
  'Support tickets from Zendesk or Intercom (CSV)',
  'Survey results from Typeform or Google Forms (CSV)',
  'Shopify customers or orders (CSV, names are removed)',
  'Research reports, decks, briefs (PDF, Word, PowerPoint, Excel)',
];

function DropZone() {
  const upload = useUploadSources();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const accepts = useSources().data?.accepts ?? [];

  function send(list: FileList | null) {
    const files = Array.from(list ?? []);
    if (files.length) upload.mutate(files);
  }
  function onDrop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    send(event.dataTransfer.files);
  }

  return (
    <div className="flex flex-col gap-3">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn(
          'flex min-h-[180px] flex-col items-center justify-center gap-3 rounded-[14px] border-2 border-dashed px-6 py-8 text-center transition-colors',
          over ? 'border-signal-blue bg-signal-blue/5' : 'border-gilt bg-paper-white hover:border-signal-blue/60',
        )}
      >
        {upload.isPending ? (
          <Loader2 size={28} className="animate-spin text-signal-blue" aria-hidden="true" />
        ) : (
          <FileUp size={28} className="text-signal-blue" aria-hidden="true" />
        )}
        <span className="text-[18px] font-semibold text-ink-black">
          {upload.isPending ? 'Reading your files…' : 'Drop files here, or click to choose'}
        </span>
        <span className="text-[14px] text-smoke">
          PDF, Word, PowerPoint, Excel, CSV, JSON, text · up to 25 MB each
        </span>
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept={accepts.join(',')}
        className="hidden"
        onChange={(event) => {
          send(event.target.files);
          event.target.value = '';
        }}
      />
      {upload.error ? <p className="text-[14px] text-signal-blue">{upload.error.message}</p> : null}
      {upload.data ? (
        <ul className="flex flex-col gap-1 text-[14px]">
          {upload.data.files.map((f) => (
            <li key={f.file} className={f.error ? 'text-smoke' : 'text-graphite'}>
              <span className="font-medium text-ink-black">{f.file}</span>:{' '}
              {f.error ? `not added (${f.error})` : `${f.added} new source${f.added === 1 ? '' : 's'} added`}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function LinkForm() {
  const [url, setUrl] = useState('');
  const add = useAddLink();
  function submit(event: FormEvent) {
    event.preventDefault();
    if (url.trim()) add.mutate(url.trim(), { onSuccess: () => setUrl('') });
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <div className="flex items-center gap-2 rounded-[12px] bg-paper-white py-1.5 pr-1.5 pl-4 shadow-hairline">
        <Link2 size={17} className="text-smoke" aria-hidden="true" />
        <input
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="Paste a link to an article, review page or report"
          aria-label="Web page to add as a source"
          className="min-w-0 flex-1 bg-transparent py-2 text-[16px] text-ink-black outline-none placeholder:text-smoke"
        />
        <button
          type="submit"
          disabled={!url.trim() || add.isPending}
          className="inline-flex items-center gap-2 rounded-[9px] bg-ink-black px-4 py-2.5 text-[14px] font-medium text-paper-white hover:opacity-90 disabled:opacity-40"
        >
          {add.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
          Add
        </button>
      </div>
      {add.error ? <p className="text-[14px] text-signal-blue">{add.error.message}</p> : null}
      {add.data ? (
        <p className="text-[14px] text-graphite">
          Added “{add.data.title || add.data.url}” ({add.data.added} new part{add.data.added === 1 ? '' : 's'}).
        </p>
      ) : null}
    </form>
  );
}

export default function Sources() {
  const sources = useSources();
  const [query, setQuery] = useState('');
  const items = useMemo(() => {
    const all = sources.data?.items ?? [];
    const q = query.trim().toLowerCase();
    return q
      ? all.filter((s) => `${s.title} ${s.domain ?? ''} ${s.snippet}`.toLowerCase().includes(q))
      : all;
  }, [sources.data, query]);

  return (
    <PageShell>
      <section className="grid grid-cols-1 gap-8 lg:grid-cols-[1.2fr_1fr]">
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">Add your own sources</span>
            <PageTitle as="h2">Bring what you know</PageTitle>
            <p className="max-w-[560px] text-[16px] text-graphite">
              Files and links you add sit beside the web research. Personas, Nora’s phrases and the
              presentation use them the next time they are built. Names, emails, phones and
              addresses are removed from exports before anything is stored.
            </p>
          </div>
          <DropZone />
          <LinkForm />
        </div>
        <aside className="flex flex-col gap-3 rounded-[14px] bg-paper-white p-5 shadow-hairline">
          <h3 className="text-[16px] font-semibold text-ink-black">Good things to add</h3>
          <ul className="flex list-disc flex-col gap-1.5 pl-5 text-[15px] text-graphite">
            {IDEAS.map((idea) => (
              <li key={idea}>{idea}</li>
            ))}
          </ul>
          <p className="text-[13px] text-smoke">
            Your files stay in this project’s folder on this computer.
          </p>
        </aside>
      </section>

      <section className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-col gap-1">
            <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">Every source</span>
            <PageTitle as="h2">{sources.data ? `${sources.data.total} sources` : 'Sources'}</PageTitle>
          </div>
          <label className="flex items-center gap-2 rounded-[10px] bg-paper-white px-3 py-2 shadow-hairline">
            <Search size={15} className="text-smoke" aria-hidden="true" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search sources"
              aria-label="Search sources"
              className="w-56 bg-transparent text-[15px] text-ink-black outline-none placeholder:text-smoke"
            />
          </label>
        </div>
        <div className="overflow-hidden rounded-[14px] bg-paper-white shadow-hairline">
          <table className="w-full text-left text-[14px]">
            <thead className="border-b border-gilt text-[12px] tracking-[0.03em] text-smoke uppercase">
              <tr>
                <th className="px-4 py-3 font-medium">Source</th>
                <th className="hidden px-4 py-3 font-medium md:table-cell">Type</th>
                <th className="hidden px-4 py-3 font-medium md:table-cell">Quality</th>
                <th className="hidden px-4 py-3 font-medium lg:table-cell">Added</th>
              </tr>
            </thead>
            <tbody>
              {items.map((s) => (
                <tr key={s.id} className="border-b border-gilt/60 last:border-0 align-top">
                  <td className="px-4 py-3">
                    <div className="flex flex-col gap-0.5">
                      {s.url ? (
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-medium text-ink-black hover:text-signal-blue"
                        >
                          {s.title} <ExternalLink size={12} aria-hidden="true" />
                        </a>
                      ) : (
                        <span className="font-medium text-ink-black">{s.title}</span>
                      )}
                      <span className="line-clamp-2 text-[13px] text-smoke">
                        {s.domain ? `${s.domain} · ` : ''}
                        {s.snippet}
                      </span>
                    </div>
                  </td>
                  <td className="hidden px-4 py-3 text-graphite md:table-cell">
                    {TYPE_LABELS[s.source_type] ?? s.source_type}
                  </td>
                  <td className="hidden px-4 py-3 text-graphite md:table-cell">{s.tier}</td>
                  <td className="hidden px-4 py-3 text-smoke lg:table-cell">{formatDate(s.captured_at)}</td>
                </tr>
              ))}
              {!items.length ? (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-smoke">
                    {sources.isLoading ? 'Loading…' : 'No sources match.'}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>
    </PageShell>
  );
}
