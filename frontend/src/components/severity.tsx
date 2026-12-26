import { CircleAlert, CircleArrowDown, CircleCheck, CircleDashed, CircleDot, CircleMinus, CircleSlash, Flame, Info, LoaderCircle, TriangleAlert, XCircle } from "lucide-react";
import { ASSESSMENT_STATUS, CLASSIFICATION, FINDING_STATUS, QA_STATUS, RUN_STATUS, SEVERITY_COLOR, plural, total } from "@/lib/format";
import { SEVERITIES, type AssessmentStatus, type Classification, type Counts, type FindingStatus, type QaStatus, type RunStatus, type Severity } from "@/lib/types";
import { cx, Term } from "./ui";

export const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

const SEVERITY_ICON = { critical: Flame, high: TriangleAlert, medium: CircleAlert, low: CircleArrowDown, informational: Info };
const SeverityIcon = ({ severity }: { severity: Severity }) => { const Icon = SEVERITY_ICON[severity]; return <Icon className="size-3.5" style={{ color: SEVERITY_COLOR[severity] }} aria-hidden />; };

/** Icon plus word. Colour is never the only cue. */
export const SeverityLabel = ({ severity, className }: { severity: Severity; className?: string }) => (
  <span className={cx("inline-flex h-7 w-fit items-center gap-1.5 rounded-full bg-raise px-2.5 text-[13px] font-medium whitespace-nowrap text-ink", className)}>
    <SeverityIcon severity={severity} />{cap(severity)}
  </span>
);

/**
 * The product's signature chart: one tick per finding, ordered by severity.
 * Above the limit, ticks become proportional blocks so the strip stays readable.
 */
export function FindingStrip({ counts, height = 44, legend = true, limit = 90 }: { counts: Counts; height?: number; legend?: boolean; limit?: number }) {
  const sum = total(counts);
  const label = sum ? SEVERITIES.filter((s) => counts[s]).map((s) => `${counts[s]} ${s}`).join(", ") : "No findings";
  return (
    <div>
      <div role="img" aria-label={label} className="flex items-stretch justify-between" style={{ height, gap: 2, maxWidth: sum && sum <= limit ? sum * 20 : undefined }}>
        {!sum && Array.from({ length: 48 }, (_, i) => <span key={i} className="min-w-0 max-w-1.5 flex-1 rounded-full bg-line" />)}
        {!!sum && sum <= limit && SEVERITIES.flatMap((s) => Array.from({ length: counts[s] ?? 0 }, (_, i) => (
          <span key={s + i} title={cap(s)} className="min-w-[2px] max-w-[7px] flex-1 rounded-full" style={{ background: SEVERITY_COLOR[s] }} />)))}
        {sum > limit && SEVERITIES.filter((s) => counts[s]).map((s) => <span key={s} title={`${cap(s)}: ${counts[s]}`} className="min-w-1 rounded-[3px]" style={{ background: SEVERITY_COLOR[s], flexGrow: counts[s] }} />)}
      </div>
      {legend && (
        <dl className="mt-5 grid grid-cols-3 gap-x-4 gap-y-4 sm:grid-cols-[repeat(5,auto)] sm:justify-between">
          {SEVERITIES.map((s) => (
            <div key={s} className="border-l-2 pl-3" style={{ borderColor: SEVERITY_COLOR[s] }}>
              <dd className="text-2xl leading-none font-medium">{counts[s] ?? 0}</dd><dt className="mt-1.5 text-sm text-soft">{cap(s)}</dt>
            </div>))}
        </dl>)}
    </div>
  );
}

/** Compact counts for rows. */
export function CountRow({ counts, empty = "No findings" }: { counts: Counts; empty?: string }) {
  if (!total(counts)) return <span className="text-soft">{empty}</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-x-3.5 gap-y-1" aria-label={SEVERITIES.filter((s) => counts[s]).map((s) => plural(counts[s]!, s, s)).join(", ")}>
      {SEVERITIES.filter((s) => counts[s]).map((s) => (
        <span key={s} title={cap(s)} className="inline-flex items-center gap-1.5 tabular-nums"><span className="h-3.5 w-1 rounded-full" style={{ background: SEVERITY_COLOR[s] }} aria-hidden />{counts[s]}</span>))}
    </span>
  );
}

const line = "inline-flex items-center gap-1.5 whitespace-nowrap";
const icon = "size-4 shrink-0";
const good = <CircleCheck className={cx(icon, "text-low")} aria-hidden />;
const bad = <XCircle className={cx(icon, "text-critical")} aria-hidden />;
const warn = <TriangleAlert className={cx(icon, "text-medium")} aria-hidden />;
const none = <CircleMinus className={cx(icon, "text-soft")} aria-hidden />;
const spin = <LoaderCircle className={cx(icon, "animate-spin text-link")} aria-hidden />;
const wait = <CircleDashed className={cx(icon, "text-soft")} aria-hidden />;

const ASSESS = { queued: wait, running: spin, completed: good, completed_with_gaps: warn, failed: bad, cancelled: none };
const RUN = { pending: wait, running: spin, completed: good, failed: bad, unavailable: warn, skipped: none, cancelled: none };
const QA = { passed: good, failed: bad, warning: warn, skipped: none };
const FIND = { open: <CircleDot className={cx(icon, "text-link")} aria-hidden />, in_progress: <CircleDashed className={cx(icon, "text-medium")} aria-hidden />, fixed: good, accepted_risk: none, false_positive: <CircleSlash className={cx(icon, "text-soft")} aria-hidden /> };

export const AssessmentState = ({ status }: { status: AssessmentStatus }) => <span className={line}>{ASSESS[status]}{ASSESSMENT_STATUS[status]}</span>;
export const RunState = ({ status }: { status: RunStatus }) => <span className={line}>{RUN[status]}{RUN_STATUS[status]}</span>;
export const QaState = ({ status }: { status: QaStatus }) => <span className={line}>{QA[status]}{QA_STATUS[status]}</span>;
export const FindingState = ({ status }: { status: FindingStatus }) => <span className={line}>{FIND[status]}{FINDING_STATUS[status]}</span>;
export const ClassLabel = ({ value, plain }: { value: Classification; plain?: boolean }) => (plain ? <>{CLASSIFICATION[value][0]}</> : <Term tip={CLASSIFICATION[value][1]}>{CLASSIFICATION[value][0]}</Term>);
