import { useMutation, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { Download, Maximize2, RotateCw } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Actions, Pill, Table, TableCard } from "@/components/data";
import { AssessmentState, CountRow, FindingState, SeverityLabel } from "@/components/severity";
import { Button, cx, ErrorNote, Spinner } from "@/components/ui";
import { api, download } from "@/lib/api";
import { date, dateTime, duration, isActive, isFinished, place } from "@/lib/format";
import { useWide } from "@/lib/prefs";
import type { Assessment, Finding } from "@/lib/types";

/** Shows loading, failure or content for one request. */
export function Load<T>({ q, children }: { q: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (q.data !== undefined) return <>{children(q.data)}</>;
  if (q.isError) return <ErrorNote error={q.error} retry={() => q.refetch()} />;
  return <Spinner />;
}

export function ReportButton({ a, small, kind = "secondary" }: { a: Assessment; small?: boolean; kind?: "primary" | "secondary" }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  if (!isFinished(a.status)) return null;
  const go = async () => { setBusy(true); setError(null); try { await download(`/assessments/${a.id}/report.pdf`, "tutusec-report.pdf"); } catch (e) { setError(e); } finally { setBusy(false); } };
  return <span className="inline-flex flex-col gap-2"><Button kind={kind} small={small} busy={busy} onClick={go}>{!busy && <Download className="size-4" aria-hidden />}Download report</Button><ErrorNote error={error} /></span>;
}

const FOUND_BY = "hidden min-[1400px]:table-cell", DATE = "hidden min-[1260px]:table-cell";
const listClass = "divide-y divide-line overflow-hidden rounded-card border border-line bg-panel";
const result = (a: Assessment) => (isActive(a.status) ? <span className="text-soft">In progress</span> : isFinished(a.status) ? <CountRow counts={a.counts} /> : <span className="text-soft">No result</span>);

export function AssessmentRows({ items, showApp = true, toolbar }: { items: Assessment[]; showApp?: boolean; toolbar?: ReactNode }) {
  const wide = useWide();
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const report = (a: Assessment) => { setError(null); download(`/assessments/${a.id}/report.pdf`, "tutusec-report.pdf").catch(setError); };
  const name = (a: Assessment) => (showApp ? a.application_name : (a.artifact?.filename ?? "Live address"));
  if (!wide) return (
    <>{toolbar && <div className="mb-4 flex flex-wrap items-center gap-3">{toolbar}</div>}
      <ul className={listClass}>
        {items.map((a) => (
          <li key={a.id}><Link to={`/app/assessments/${a.id}`} className="grid grid-cols-1 gap-1.5 px-5 py-4 transition-colors hover:bg-raise">
            <span className="min-w-0"><span className="block truncate font-medium">{name(a)}</span><span className="text-sm text-soft">{dateTime(a.created_at)}{a.retest_finding_id ? ", retest" : ""}</span></span>
            <AssessmentState status={a.status} /><span>{result(a)}</span>
          </Link></li>))}
      </ul></>
  );
  return (
    <TableCard toolbar={toolbar}>
      <ErrorNote error={error} className="mb-4" />
      <Table label="Assessments" head={[showApp ? "Application" : "Upload", "Status", "Findings", "Started", "Duration", "Actions"]}>
        {items.map((a) => (
          <tr key={a.id}>
            <td className="max-w-72"><Link to={`/app/assessments/${a.id}`} className="block truncate font-medium hover:text-link">{name(a)}</Link>{a.retest_finding_id && <span className="text-[13px] text-soft">Retest of one finding</span>}</td>
            <td><Pill><AssessmentState status={a.status} /></Pill></td><td>{result(a)}</td>
            <td className="whitespace-nowrap">{dateTime(a.created_at)}</td><td className="whitespace-nowrap text-soft">{duration(a.started_at, a.finished_at) || "Not started"}</td>
            <td className="w-12"><Actions label={`Actions for ${name(a)}, ${dateTime(a.created_at)}`} items={[{ text: "View", icon: <Maximize2 className="size-4" aria-hidden />, run: () => navigate(`/app/assessments/${a.id}`) }, ...(isFinished(a.status) ? [{ text: "Download report", icon: <Download className="size-4" aria-hidden />, run: () => report(a) }] : [])]} /></td>
          </tr>))}
      </Table>
    </TableCard>
  );
}

export function FindingRows({ items, showApp = true, toolbar, footer }: { items: Finding[]; showApp?: boolean; toolbar?: ReactNode; footer?: ReactNode }) {
  const wide = useWide();
  const navigate = useNavigate();
  const cache = useQueryClient();
  const retest = useMutation({ mutationFn: (id: string) => api.post<Assessment>(`/findings/${id}/retest`, { artifact_id: null }), onSuccess: (a) => { void cache.invalidateQueries(); navigate(`/app/assessments/${a.id}`); } });
  const done = (f: Finding) => f.status === "fixed" || f.status === "false_positive";
  if (!wide) return (
    <>{toolbar && <div className="mb-4 flex flex-wrap items-center gap-3">{toolbar}</div>}
      {!!items.length && <ul className={listClass}>
        {items.map((f) => (
          <li key={f.id}><Link to={`/app/vulnerabilities/${f.id}`} className="grid grid-cols-1 gap-2.5 px-4 py-4 transition-colors hover:bg-raise">
            <span className="min-w-0"><span className={cx("block font-medium break-words", done(f) && "text-soft")}>{f.title}</span><span className="block truncate text-sm text-soft">{showApp && `${f.application_name}, `}<span className="font-mono text-[12.5px]">{place(f)}</span></span></span>
            <span className="flex flex-wrap items-center gap-2"><SeverityLabel severity={f.severity} /><Pill><FindingState status={f.status} /></Pill></span>
          </Link></li>))}
      </ul>}{footer && <div className="mt-4">{footer}</div>}</>
  );
  return (
    <TableCard toolbar={toolbar} footer={footer}>
      <ErrorNote error={retest.error} className="mb-4" />
      {!!items.length && <Table label="Findings" head={["Severity", "Vulnerability", "Location", ...(showApp ? ["Application"] : []), ["Found by", FOUND_BY], "Status", ["Date", DATE], "Actions"]}>
        {items.map((f) => (
          <tr key={f.id}>
            <td><SeverityLabel severity={f.severity} className="bg-raise" /></td>
            <td className="min-w-48"><Link to={`/app/vulnerabilities/${f.id}`} className={cx("font-medium break-words hover:text-link", done(f) && "text-soft")}>{f.title}</Link></td>
            <td className="max-w-52"><span className="block truncate font-mono text-[12.5px] text-soft" title={place(f)}>{place(f)}</span></td>
            {showApp && <td className="max-w-40"><span className="block truncate">{f.application_name}</span></td>}
            <td className={cx(FOUND_BY, "whitespace-nowrap text-soft")}>{f.engine_name}</td><td><Pill><FindingState status={f.status} /></Pill></td><td className={cx(DATE, "whitespace-nowrap")}>{date(f.detected_at)}</td>
            <td className="w-12"><Actions label={`Actions for ${f.title}, ${place(f)}`} items={[{ text: "View", icon: <Maximize2 className="size-4" aria-hidden />, run: () => navigate(`/app/vulnerabilities/${f.id}`) }, { text: "Retest", icon: <RotateCw className="size-4" aria-hidden />, disabled: retest.isPending, run: () => retest.mutate(f.id) }]} /></td>
          </tr>))}
      </Table>}
    </TableCard>
  );
}

export const Section = ({ title, aside, children, className }: { title: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={cx("mt-12", className)}><div className="mb-4 flex flex-wrap items-center justify-between gap-3"><h2 className="text-xl">{title}</h2>{aside}</div>{children}</section>
);

export const Field = ({ label, hint, children, className }: { label: string; hint?: ReactNode; children: ReactNode; className?: string }) => (
  <label className={cx("block", className)}><span className="mb-1.5 block font-medium">{label}</span>{children}{hint && <span className="mt-1.5 block text-sm text-soft">{hint}</span>}</label>
);
