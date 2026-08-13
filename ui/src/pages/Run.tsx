import { useState, type ReactNode } from 'react';
import {
  Card,
  ErrorState,
  FilterPill,
  PageShell,
  PageTitle,
  PillButton,
  SelectInput,
  Skeleton,
  StatusBadge,
  TextArea,
  TextInput,
} from '../components/ui';
import { useCreateJob, useJobs } from '../lib/queries';
import { humanizeKind } from '../lib/labels';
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
].map((kind) => ({ value: kind, label: humanizeKind(kind) }));

const STUDY_KINDS = [
  { value: 'interview', label: 'Interview' },
  { value: 'focus_group', label: 'Focus group' },
  { value: 'survey', label: 'Survey' },
];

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
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="flex items-center gap-3 text-[14px] tracking-[-0.28px] text-graphite"
    >
      <span
        className={cn(
          'relative inline-flex h-6 w-11 flex-none items-center rounded-full transition-colors',
          // Off-state track must stay visible on a white card; ash-mist there
          // is imperceptible.
          checked ? 'bg-signal-blue' : 'bg-[rgba(0,0,0,0.12)]',
        )}
      >
        <span
          className={cn(
            'inline-block h-5 w-5 rounded-full bg-paper-white shadow-button transition-transform',
            checked ? 'translate-x-[22px]' : 'translate-x-0.5',
          )}
        />
      </span>
      {label}
    </button>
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
  function buildJob(): { argv: string[]; valid: boolean; missing: string | null } {
    switch (action) {
      case 'run': {
        const argv = ['run'];
        if (company.trim()) argv.push('--company', company.trim());
        if (questionsPath.trim()) argv.push('--questions', questionsPath.trim());
        argv.push('-n', String(nCount));
        if (deep) argv.push('--deep');
        if (skipCalibration) argv.push('--skip-calibration');
        const missing = !company.trim()
          ? 'Company'
          : !questionsPath.trim()
            ? 'Questions file path'
            : null;
        return { argv, valid: missing === null, missing };
      }
      case 'brief': {
        const argv = ['brief'];
        if (company.trim()) argv.push('--company', company.trim());
        if (goal.trim()) argv.push('--goal', goal.trim());
        if (deep) argv.push('--deep');
        const valid = Boolean(company.trim()) || deep;
        return { argv, valid, missing: valid ? null : 'Company (or enable Deep brief)' };
      }
      case 'personas': {
        const argv = ['personas', 'generate', '-n', String(nCount)];
        if (segments > 0) argv.push('--segments', String(segments));
        if (skipCalibration) argv.push('--skip-calibration');
        return {
          argv,
          valid: nCount >= 1,
          missing: nCount >= 1 ? null : 'A persona count of at least 1',
        };
      }
      case 'study': {
        const argv = ['study', 'run'];
        if (goal.trim()) argv.push('--goal', goal.trim());
        if (questionsPath.trim()) argv.push('--questions', questionsPath.trim());
        const spec = personasSpec.trim();
        if (spec && spec !== 'active') argv.push('--personas', spec);
        if (studyKind !== 'interview') argv.push('--kind', studyKind);
        const missing = !goal.trim()
          ? 'Goal'
          : !questionsPath.trim()
            ? 'Questions file path'
            : null;
        return { argv, valid: missing === null, missing };
      }
      case 'deliverable': {
        const argv = ['deliverable', 'generate', kind];
        if (product.trim()) argv.push('--product', product.trim());
        return { argv, valid: Boolean(kind), missing: kind ? null : 'Kind' };
      }
      case 'social': {
        const argv = ['social', 'pulse'];
        if (query.trim()) argv.push('--query', query.trim());
        argv.push('--days', String(days));
        if (hashtag.trim()) argv.push('--mastodon-hashtag', hashtag.trim());
        return { argv, valid: Boolean(query.trim()), missing: query.trim() ? null : 'Query' };
      }
    }
  }

  const { argv, valid, missing } = buildJob();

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
      <PageTitle>Run</PageTitle>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Launch */}
        <Card radius={30} className="flex flex-col gap-6">
          <span className="text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
            Launch
          </span>

          <div className="flex flex-wrap gap-2">
            {ACTIONS.map((option) => (
              <FilterPill
                key={option.value}
                selected={action === option.value}
                onClick={() => setAction(option.value)}
              >
                {option.label}
              </FilterPill>
            ))}
          </div>

          <div className="flex flex-col gap-5">
            {action === 'run' ? (
              <>
                <Field label="Company">
                  <TextArea
                    rows={3}
                    value={company}
                    onChange={(event) => setCompany(event.target.value)}
                    placeholder="Company name or a short description"
                  />
                </Field>
                <Field label="Questions file path on server" helper={questionsHelper}>
                  <TextInput
                    value={questionsPath}
                    onChange={(event) => setQuestionsPath(event.target.value)}
                    placeholder="/path/to/questions.txt"
                  />
                </Field>
                <Field label="Personas">
                  <TextInput
                    type="number"
                    min={1}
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
                  <TextArea
                    rows={3}
                    value={company}
                    onChange={(event) => setCompany(event.target.value)}
                    placeholder="Company name or a short description"
                  />
                </Field>
                <Field label="Goal (optional)">
                  <TextInput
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
                  <TextInput
                    type="number"
                    min={1}
                    value={nCount}
                    onChange={(event) => setNCount(Number(event.target.value) || 0)}
                  />
                </Field>
                <Field label="Segments">
                  <TextInput
                    type="number"
                    min={1}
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
                  <TextInput
                    value={goal}
                    onChange={(event) => setGoal(event.target.value)}
                    placeholder="Research goal"
                  />
                </Field>
                <Field label="Questions file path on server" helper={questionsHelper}>
                  <TextInput
                    value={questionsPath}
                    onChange={(event) => setQuestionsPath(event.target.value)}
                    placeholder="/path/to/questions.txt"
                  />
                </Field>
                <Field label="Personas">
                  <SelectInput
                    value={personasSpec === 'active' ? 'active' : 'ids'}
                    onChange={(event) =>
                      setPersonasSpec(event.target.value === 'active' ? 'active' : '')
                    }
                  >
                    <option value="active">Active personas</option>
                    <option value="ids">Specific ids</option>
                  </SelectInput>
                </Field>
                {personasSpec !== 'active' ? (
                  <Field label="Persona ids" helper="Comma-separated persona ids.">
                    <TextInput
                      value={personasSpec}
                      onChange={(event) => setPersonasSpec(event.target.value)}
                      placeholder="per_ab12, per_cd34"
                    />
                  </Field>
                ) : null}
                <Field label="Kind">
                  <SelectInput
                    value={studyKind}
                    onChange={(event) => setStudyKind(event.target.value)}
                  >
                    {STUDY_KINDS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </SelectInput>
                </Field>
              </>
            ) : null}

            {action === 'deliverable' ? (
              <>
                <Field label="Kind">
                  <SelectInput value={kind} onChange={(event) => setKind(event.target.value)}>
                    {KIND_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </SelectInput>
                </Field>
                <Field label="Product (optional)">
                  <TextInput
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
                  <TextInput
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="Company, product, or topic"
                  />
                </Field>
                <Field label="Window (days)">
                  <TextInput
                    type="number"
                    min={1}
                    value={days}
                    onChange={(event) => setDays(Number(event.target.value) || 0)}
                  />
                </Field>
                <Field label="Mastodon hashtag (optional)">
                  <TextInput
                    value={hashtag}
                    onChange={(event) => setHashtag(event.target.value)}
                    placeholder="hashtag without the #"
                  />
                </Field>
              </>
            ) : null}
          </div>

          <div className="flex flex-col gap-3">
            <PillButton
              variant="primary"
              onClick={onSubmit}
              disabled={!valid || createJob.isPending}
            >
              {createJob.isPending ? 'Launching...' : 'Launch job'}
            </PillButton>
            {!valid && missing ? (
              <p className="text-[12px] leading-[1.4] tracking-[-0.24px] text-smoke">
                {missing} is required to launch.
              </p>
            ) : null}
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
            <ErrorState
              message="Jobs could not be loaded. Check that the Agora backend is running, then try again."
              onRetry={() => void jobs.refetch()}
            />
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
