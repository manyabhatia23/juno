// Cleo's persona report: what each persona said across chats and calls,
// drafted on request from the saved conversations, with a Word copy.

import { Link } from 'react-router-dom';
import { Download, Loader2 } from 'lucide-react';
import { exportUrls } from '../lib/api';
import { useDraftPersonaReport, usePersonaReport } from '../lib/queries';
import { formatDate } from '../lib/format';

export function PersonaReportCard() {
  const state = usePersonaReport().data;
  const draft = useDraftPersonaReport();
  const report = state?.report;
  const talked = state?.personas_interviewed ?? 0;
  return (
    <section className="flex flex-col gap-5 rounded-[16px] bg-paper-white p-6 shadow-hairline">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <span className="text-[12px] font-medium tracking-[0.04em] text-smoke uppercase">
            Persona interview report
          </span>
          <h2 className="font-display text-[26px] text-ink-black">What your personas told you</h2>
          <p className="text-[15px] text-graphite">
            {talked
              ? `From ${state?.exchanges} answers across ${talked} persona${talked === 1 ? '' : 's'} you have talked to or called.`
              : 'Talk to or call a persona in the Agora, and Cleo will write up what they said.'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {report ? (
            <a
              href={exportUrls.personaReport}
              className="inline-flex items-center gap-2 rounded-[10px] bg-paper-white px-4 py-2 text-[14px] font-medium text-ink-black shadow-hairline hover:bg-ash-mist"
            >
              <Download size={14} aria-hidden="true" /> Word
            </a>
          ) : null}
          <button
            type="button"
            disabled={!talked || draft.isPending}
            onClick={() => draft.mutate()}
            className="inline-flex items-center gap-2 rounded-[10px] bg-ink-black px-4 py-2 text-[14px] font-medium text-paper-white hover:bg-signal-blue disabled:opacity-40"
          >
            {draft.isPending ? <Loader2 size={14} className="animate-spin" /> : null}
            {report ? 'Update the report' : 'Write the report'} (uses AI credits)
          </button>
        </div>
      </div>
      {draft.error ? <p className="text-[14px] text-signal-blue">{draft.error.message}</p> : null}
      {report ? (
        <div className="flex flex-col gap-6">
          <div className="flex flex-col gap-1">
            <p className="text-[17px] leading-[1.5] text-ink-black">{report.summary}</p>
            <span className="text-[13px] text-smoke">Written {formatDate(report.created_at)}</span>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {report.personas.map((p) => (
              <article key={p.persona_id} className="flex flex-col gap-2 rounded-[12px] border border-ink-black/10 p-4">
                <Link to={`/personas/${p.persona_id}`} className="text-[17px] font-semibold text-ink-black hover:text-signal-blue">
                  {p.name}
                </Link>
                <p className="text-[15px] text-graphite">{p.headline}</p>
                {p.cares_about.length ? (
                  <p className="text-[14px] text-graphite">
                    <span className="font-medium text-ink-black">Cares about: </span>
                    {p.cares_about.join('; ')}
                  </p>
                ) : null}
                {p.objections.length ? (
                  <p className="text-[14px] text-graphite">
                    <span className="font-medium text-ink-black">Puts them off: </span>
                    {p.objections.join('; ')}
                  </p>
                ) : null}
                {p.stance ? (
                  <p className="text-[14px] text-graphite">
                    <span className="font-medium text-ink-black">Where they stand: </span>
                    {p.stance}
                  </p>
                ) : null}
                {p.quotes.map((q) => (
                  <blockquote key={q} className="border-l-2 border-signal-blue/40 pl-3 text-[15px] italic text-ink-black">
                    “{q}”
                  </blockquote>
                ))}
              </article>
            ))}
          </div>
          {report.themes.length ? (
            <div className="flex flex-col gap-2">
              <h3 className="text-[16px] font-semibold text-ink-black">Themes across personas</h3>
              <ul className="flex flex-col gap-1.5 text-[15px] text-graphite">
                {report.themes.map((t) => (
                  <li key={t.theme}>
                    <span className="font-medium text-ink-black">{t.theme}</span> ({t.names.join(', ')}): {t.detail}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {report.recommendations.length ? (
            <div className="flex flex-col gap-2">
              <h3 className="text-[16px] font-semibold text-ink-black">Recommendations</h3>
              <ul className="flex list-disc flex-col gap-1 pl-5 text-[15px] text-graphite">
                {report.recommendations.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="text-[13px] italic text-smoke">
            Synthetic personas: treat these as hypotheses to test with real customers.
          </p>
        </div>
      ) : null}
    </section>
  );
}
