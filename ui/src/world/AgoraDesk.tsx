// The Agora's desk, under the square: tell the Agora what angle to look at
// (it rebuilds the customers around it), or add your own research and rebuild
// with it. Both run in the background; the square refreshes when they finish.

import { useRef, useState, type FormEvent } from 'react';
import { FileUp, Loader2, RefreshCw, Sparkles } from 'lucide-react';
import { useReworkJob, useReworkPersonas } from '../lib/agora';
import { useSources, useUploadSources } from '../lib/queries';

const ANGLES = ['Students on a tight budget', 'Parents feeding a family', 'People who stopped coming', 'Health-conscious regulars'];

export function AgoraDesk() {
  const rework = useReworkPersonas();
  const [jobId, setJobId] = useState('');
  const job = useReworkJob(jobId);
  const [angle, setAngle] = useState('');
  const [asked, setAsked] = useState('');
  const upload = useUploadSources();
  const accepts = useSources().data?.accepts ?? [];
  const input = useRef<HTMLInputElement>(null);
  const added = upload.data?.files.reduce((sum, f) => sum + (f.added ?? 0), 0) ?? 0;

  function start(withAngle: string) {
    setAsked(withAngle);
    rework.mutate(
      { angle: withAngle || undefined },
      { onSuccess: (res) => setJobId(res.job_id) },
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (angle.trim()) start(angle.trim());
  }

  const busy = rework.isPending || job.running;
  return (
    <div className="flex flex-col gap-3 rounded-[14px] bg-paper-white p-4 shadow-hairline">
      <form onSubmit={submit} className="flex flex-col gap-2">
        <label htmlFor="agora-angle" className="text-[14px] font-semibold text-ink-black">
          Tell the Agora what angle to look at{' '}
          <span className="font-normal text-smoke">(rebuilds the customers; uses AI credits)</span>
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <input
            id="agora-angle"
            value={angle}
            onChange={(event) => setAngle(event.target.value)}
            maxLength={400}
            disabled={busy}
            placeholder="e.g. night-shift workers who eat on the go"
            className="min-w-[240px] flex-1 rounded-[10px] bg-ash-mist/60 px-3 py-2 text-[15px] text-ink-black outline-none ring-1 ring-black/10 placeholder:text-smoke focus:ring-signal-blue/50"
          />
          <button
            type="submit"
            disabled={!angle.trim() || busy}
            className="inline-flex items-center gap-1.5 rounded-[10px] bg-ink-black px-4 py-2 text-[14px] font-medium text-paper-white hover:opacity-90 disabled:opacity-40"
          >
            <Sparkles size={14} aria-hidden="true" /> Rework the customers
          </button>
        </div>
        {!busy ? (
          <div className="flex flex-wrap gap-1.5">
            {ANGLES.map((a) => (
              <button
                key={a}
                type="button"
                onClick={() => setAngle(a)}
                className="rounded-[8px] bg-black/[0.04] px-2 py-1 text-[12.5px] text-graphite hover:bg-black/[0.08] hover:text-ink-black"
              >
                {a}
              </button>
            ))}
          </div>
        ) : null}
      </form>

      <div className="flex flex-wrap items-center gap-2 border-t border-gilt pt-3">
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={upload.isPending || busy}
          className="inline-flex items-center gap-1.5 rounded-[10px] px-3 py-1.5 text-[13.5px] font-medium text-ink-black ring-1 ring-black/15 hover:ring-black/30 disabled:opacity-40"
        >
          {upload.isPending ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <FileUp size={14} aria-hidden="true" />}
          Add your research
        </button>
        <input
          ref={input}
          type="file"
          multiple
          accept={accepts.join(',')}
          className="hidden"
          onChange={(event) => {
            const files = Array.from(event.target.files ?? []);
            if (files.length) upload.mutate(files);
            event.target.value = '';
          }}
        />
        <span className="text-[12.5px] text-smoke">
          {upload.data
            ? added
              ? `${added} new source${added === 1 ? '' : 's'} added.`
              : `Nothing new added${upload.data.files.find((f) => f.error) ? `: ${upload.data.files.find((f) => f.error)?.error}` : '.'}`
            : 'Surveys, reviews, interview notes or reports make the customers sharper.'}
        </span>
        {upload.error ? <span className="text-[12.5px] text-signal-blue">{upload.error.message}</span> : null}
        {added > 0 && !busy && !job.done ? (
          <button
            type="button"
            onClick={() => start(angle.trim())}
            className="ml-auto inline-flex items-center gap-1.5 rounded-[10px] bg-signal-blue px-3 py-1.5 text-[13.5px] font-medium text-white hover:opacity-90"
          >
            <RefreshCw size={14} aria-hidden="true" /> Rebuild customers with this
          </button>
        ) : null}
      </div>

      {busy ? (
        <p className="flex items-center gap-2 text-[13.5px] text-graphite">
          <Loader2 size={14} className="animate-spin" aria-hidden="true" />
          The Agora is rebuilding the customers{asked ? ` around “${asked}”` : ' with your research'}. This takes a few minutes; the
          current people stay until the new ones pass their checks.
        </p>
      ) : null}
      {job.done ? <p className="text-[13.5px] text-graphite">Done. The square now shows the new customers.</p> : null}
      {job.failed ? <p className="text-[13.5px] text-signal-blue">The rebuild stopped: {job.error ?? 'see Jobs for details'}.</p> : null}
      {rework.error ? <p className="text-[13.5px] text-signal-blue">{rework.error.message}</p> : null}
    </div>
  );
}
