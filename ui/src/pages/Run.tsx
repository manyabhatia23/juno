import { useState, type ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';
import { Badge, Card, PageShell, PillButton, Skeleton } from '../components/ui';
import { useCreateJob, useJobs } from '../lib/queries';
import type { JobStatus } from '../lib/api';
import { cn } from '../lib/cn';

type ActionType = 'run' | 'brief' | 'personas' | 'study' | 'deliverable' | 'social';

const ACTIONS: { value: ActionType; label: string }[] = [
  { value: 'run', label: 'Full run' },
  { value: 'brief', label: 'Brief' },
  { value: 'personas', label: 'Personas' },
  { value: 'study', label: 'Study' },
  { value: 'deliverable', label: 'Deliverable' },
  { value: 'social', label: 'Social pulse' },
];

// Deliverable kinds mirror agora.pipeline.deliverables.KINDS, hyphenated for the
// CLI positional argument exactly as the argparse choices expect.
const KIND_OPTIONS = [
  'positioning',
  'messaging',
  'icp',
  'gtm',
  'context-pack',
  'exec-memo',
  'market-sizing',
  'competitive-landscape',
].map((kind) => ({ value: kind, label: kind.replace(/-/g, ' ') }));

const STUDY_KINDS = [
  { value: 'interview', label: 'Interview' },
  { value: 'focus_group', label: 'Focus group' },
  { value: 'survey', label: 'Survey' },
];

const INPUT =
  'w-full rounded-[50px] border border-ash-mist bg-paper-white px-5 py-3 text-[14px] tracking-[-0.28px] text-graphite placeholder:text-smoke focus:border-signal-blue focus:outline-none';
const TEXTAREA =
  'w-full rounded-[22px] border border-ash-mist bg-paper-white px-5 py-3 text-[14px] leading-[1.5] tracking-[-0.28px] text-graphite placeholder:text-smoke focus:border-signal-blue focus:outline-none';

function Field({
  label,
  helper,
  children,
}: {
  label: string;
  helper?: string;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-2">
      <span className="text-[12px] font-medium tracking-[-0.24px] text-smoke">{label}</span>
      {children}
      {helper ? (
        <span className="text-[12px] leading-[1.4] tracking-[-0.24px] text-smoke">{helper}</span>
      ) : null}
    </label>
  );
}

function Toggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-[14px] tracking-[-0.28px] text-graphite">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="h-4 w-4 accent-signal-blue"
      />
      {label}
    </label>
  );
}

function PillSelect({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <div className="relative">
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={cn(INPUT, 'appearance-none pr-10 capitalize')}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown
        size={16}
        className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-smoke"
      />
    </div>
  );
}

function StatusBadge({ status }: { status: JobStatus }) {
  if (status === 'completed') return <Badge variant="blue-tint">completed</Badge>;
  if (status === 'failed') return <Badge variant="outline">failed</Badge>;
  return (
    <Badge variant="neutral" className="animate-pulse">
      running
    </Badge>
  );
}

export default function Run() {
  const jobs = useJobs();
  const createJob = useCreateJob();

  const [action, setAction] = useState<ActionType>('run');
  const [company, setCompany] = useState('');
  const [goal, setGoal] = useState('');
  const [questionsPath, setQuestionsPath] = useState('');
  const [nCount, setNCount] = useState(4);
  const [segments, setSegments] = useState(4);
  const [skipCalibration, setSkipCalibration] = useState(false);
  const [deep, setDeep] = useState(false);
  const [product, setProduct] = useState('');
  const [kind, setKind] = useState('positioning');
  const [personasSpec, setPersonasSpec] = useState('active');
  const [studyKind, setStudyKind] = useState('interview');
  const [query, setQuery] = useState('');
  const [days, setDays] = useState(30);
  const [hashtag, setHashtag] = useState('');

  // Build the exact argv array for the selected action, matching the argparse
  // command tree in src/agora/cli.py. No invented flags.
  function buildJob(): { argv: string[]; valid: boolean } {
    switch (action) {
      case 'run': {
        const argv = [
          'run',
          '--company',
          company.trim(),
          '--questions',
          questionsPath.trim(),
          '-n',
          String(nCount),
        ];
        if (deep) argv.push('--deep');
        if (skipCalibration) argv.push('--skip-calibration');
        return { argv, valid: Boolean(company.trim()) && Boolean(questionsPath.trim()) };
      }
      case 'brief': {
        const argv = ['brief'];
        if (company.trim()) argv.push('--company', company.trim());
        if (goal.trim()) argv.push('--goal', goal.trim());
        if (deep) argv.push('--deep');
        return { argv, valid: Boolean(company.trim()) || deep };
      }
      case 'personas': {
        const argv = ['personas', 'generate', '-n', String(nCount)];
        if (segments > 0) argv.push('--segments', String(segments));
        if (skipCalibration) argv.push('--skip-calibration');
        return { argv, valid: nCount >= 1 };
      }
      case 'study': {
        const argv = [
          'study',
          'run',
          '--goal',
          goal.trim(),
          '--questions',
          questionsPath.trim(),
        ];
        const spec = personasSpec.trim();
        if (spec && spec !== 'active') argv.push('--personas', spec);
        if (studyKind !== 'interview') argv.push('--kind', studyKind);
        return { argv, valid: Boolean(goal.trim()) && Boolean(questionsPath.trim()) };
      }
      case 'deliverable': {
        const argv = ['deliverable', 'generate', kind];
        if (product.trim()) argv.push('--product', product.trim());
        return { argv, valid: Boolean(kind) };
      }
      case 'social': {
        const argv = ['social', 'pulse', '--query', query.trim(), '--days', String(days)];
        if (hashtag.trim()) argv.push('--mastodon-hashtag', hashtag.trim());
        return { argv, valid: Boolean(query.trim()) };
      }
    }
  }

  const { argv, valid } = buildJob();

  function onSubmit() {
    if (!valid || createJob.isPending) return;
    createJob.mutate(argv);
  }

  const questionsHelper =
    'Path to a questions file on the server, one question per line. The file must already exist on the machine running Agora.';

  // Newest first. Jobs not yet started (null started_at) sort ahead of started
  // ones; ISO timestamps compare lexicographically, and '9999' outranks any year.
  const sortedJobs = [...(jobs.data ?? [])].sort((a, b) =>
    (b.started_at ?? '9999').localeCompare(a.started_at ?? '9999'),
  );

  return (
    <PageShell>
      <h1 className="font-display text-[36px] leading-none tracking-[-0.5px] text-ink-black">
        Run
      </h1>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Launch */}
        <Card radius={30} className="flex flex-col gap-6">
          <span className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
            Launch
          </span>

          <div className="flex flex-wrap gap-2">
            {ACTIONS.map((option) => (
              <PillButton
                key={option.value}
                variant={action === option.value ? 'primary' : 'ghost'}
                onClick={() => setAction(option.value)}
              >
                {option.label}
              </PillButton>
            ))}
          </div>

          <div className="flex flex-col gap-5">
            {action === 'run' ? (
              <>
                <Field label="Company">
                  <textarea
                    className={TEXTAREA}
                    rows={3}
                    value={company}
                    onChange={(event) => setCompany(event.target.value)}
                    placeholder="Company name or a short description"
                  />
                </Field>
                <Field label="Questions file path on server" helper={questionsHelper}>
                  <input
                    className={INPUT}
                    value={questionsPath}
                    onChange={(event) => setQuestionsPath(event.target.value)}
                    placeholder="/path/to/questions.txt"
                  />
                </Field>
                <Field label="Personas">
                  <input
                    type="number"
                    min={1}
                    className={INPUT}
                    value={nCount}
                    onChange={(event) => setNCount(Number(event.target.value) || 0)}
                  />
                </Field>
                <div className="flex flex-col gap-3">
                  <Toggle label="Deep brief" checked={deep} onChange={setDeep} />
                  <Toggle
                    label="Skip calibration"
                    checked={skipCalibration}
                    onChange={setSkipCalibration}
                  />
                </div>
              </>
            ) : null}

            {action === 'brief' ? (
              <>
                <Field label="Company">
                  <textarea
                    className={TEXTAREA}
                    rows={3}
                    value={company}
                    onChange={(event) => setCompany(event.target.value)}
                    placeholder="Company name or a short description"
                  />
                </Field>
                <Field label="Goal (optional)">
                  <input
                    className={INPUT}
                    value={goal}
                    onChange={(event) => setGoal(event.target.value)}
                    placeholder="Research goal"
                  />
                </Field>
                <Toggle label="Deep brief" checked={deep} onChange={setDeep} />
              </>
            ) : null}

            {action === 'personas' ? (
              <>
                <Field label="Personas">
                  <input
                    type="number"
                    min={1}
                    className={INPUT}
                    value={nCount}
                    onChange={(event) => setNCount(Number(event.target.value) || 0)}
                  />
                </Field>
                <Field label="Segments">
                  <input
                    type="number"
                    min={1}
                    className={INPUT}
                    value={segments}
                    onChange={(event) => setSegments(Number(event.target.value) || 0)}
                  />
                </Field>
                <Toggle
                  label="Skip calibration"
                  checked={skipCalibration}
                  onChange={setSkipCalibration}
                />
              </>
            ) : null}

            {action === 'study' ? (
              <>
                <Field label="Goal">
                  <input
                    className={INPUT}
                    value={goal}
                    onChange={(event) => setGoal(event.target.value)}
                    placeholder="Research goal"
                  />
                </Field>
                <Field label="Questions file path on server" helper={questionsHelper}>
                  <input
                    className={INPUT}
                    value={questionsPath}
                    onChange={(event) => setQuestionsPath(event.target.value)}
                    placeholder="/path/to/questions.txt"
                  />
                </Field>
                <Field label="Personas" helper="'active' or a comma-separated list of persona ids.">
                  <input
                    className={INPUT}
                    value={personasSpec}
                    onChange={(event) => setPersonasSpec(event.target.value)}
                    placeholder="active"
                  />
                </Field>
                <Field label="Kind">
                  <PillSelect value={studyKind} onChange={setStudyKind} options={STUDY_KINDS} />
                </Field>
              </>
            ) : null}

            {action === 'deliverable' ? (
              <>
                <Field label="Kind">
                  <PillSelect value={kind} onChange={setKind} options={KIND_OPTIONS} />
                </Field>
                <Field label="Product (optional)">
                  <input
                    className={INPUT}
                    value={product}
                    onChange={(event) => setProduct(event.target.value)}
                    placeholder="Product name"
                  />
                </Field>
              </>
            ) : null}

            {action === 'social' ? (
              <>
                <Field label="Query">
                  <input
                    className={INPUT}
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Company, product, or topic"
                  />
                </Field>
                <Field label="Window (days)">
                  <input
                    type="number"
                    min={1}
                    className={INPUT}
                    value={days}
                    onChange={(event) => setDays(Number(event.target.value) || 0)}
                  />
                </Field>
                <Field label="Mastodon hashtag (optional)">
                  <input
                    className={INPUT}
                    value={hashtag}
                    onChange={(event) => setHashtag(event.target.value)}
                    placeholder="hashtag without the #"
                  />
                </Field>
              </>
            ) : null}
          </div>

          <div className="flex flex-col gap-3">
            <PillButton variant="primary" onClick={onSubmit} disabled={!valid || createJob.isPending}>
              {createJob.isPending ? 'Launching...' : 'Launch job'}
            </PillButton>
            <code className="rounded-[7px] bg-ash-mist px-2 py-1.5 font-mono text-[12px] leading-[1.4] text-graphite break-all">
              agora {argv.join(' ')}
            </code>
            {createJob.isError ? (
              <p className="text-[12px] leading-[1.4] tracking-[-0.24px] text-smoke">
                The job could not be started. Check the arguments and try again.
              </p>
            ) : null}
          </div>
        </Card>

        {/* Jobs */}
        <Card radius={30} className="flex flex-col gap-5">
          <span className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">Jobs</span>

          {jobs.isLoading ? (
            <div className="flex flex-col gap-4">
              <Skeleton className="h-28 w-full" radius={22} />
              <Skeleton className="h-28 w-full" radius={22} />
            </div>
          ) : jobs.isError ? (
            <div className="flex flex-col items-start gap-4 py-4">
              <p className="text-[14px] leading-[1.5] tracking-[-0.28px] text-smoke">
                Jobs could not be loaded right now.
              </p>
              <PillButton variant="ghost" onClick={() => void jobs.refetch()}>
                Try again
              </PillButton>
            </div>
          ) : sortedJobs.length === 0 ? (
            <p className="py-4 text-[14px] leading-[1.5] tracking-[-0.28px] text-smoke">
              No jobs yet. Launch one from the panel on the left.
            </p>
          ) : (
            <div className="flex max-h-[70vh] flex-col gap-4 overflow-auto pr-1">
              {sortedJobs.map((job) => (
                <Card key={job.id} radius={22} glow={false} className="flex flex-col gap-3">
                  <div className="flex items-start justify-between gap-3">
                    <code className="rounded-[7px] bg-ash-mist px-1.5 py-0.5 font-mono text-[12px] leading-[1.4] text-graphite break-all">
                      agora {job.argv.join(' ')}
                    </code>
                    <StatusBadge status={job.status} />
                  </div>
                  {job.output_tail ? (
                    <pre className="max-h-[300px] overflow-auto rounded-[16px] bg-ash-mist p-4 font-mono text-[12px] leading-[1.5] text-graphite whitespace-pre-wrap break-all">
                      {job.output_tail}
                    </pre>
                  ) : null}
                </Card>
              ))}
            </div>
          )}
        </Card>
      </div>
    </PageShell>
  );
}
