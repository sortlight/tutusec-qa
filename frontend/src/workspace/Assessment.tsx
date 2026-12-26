import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AssessmentState, FindingStrip, RunState } from "@/components/severity";
import { Button, buttonClass, Card, Confirm, ErrorNote, PageHead } from "@/components/ui";
import { api } from "@/lib/api";
import { CATEGORY, dateTime, duration, isActive, isFinished, plural, total } from "@/lib/format";
import { useAssessment, useFindings, useQa, useStatus } from "@/lib/queries";
import type { Assessment, Run } from "@/lib/types";
import { QaList } from "./Results";
import { FindingRows, Load, ReportButton, Section } from "./shared";

export function AssessmentPage() {
  const { id = "" } = useParams();
  return <Load q={useAssessment(id)}>{(a) => <Detail key={a.id} a={a} />}</Load>;
}

const num = (r: Run, k: string) => (typeof r.stats[k] === "number" ? (r.stats[k] as number) : null);
function runNote(r: Run): string {
  if (r.status !== "completed") return r.reason ?? (r.status === "running" ? (r.step ?? "Working") : "");
  const bits: string[] = [];
  const add = (k: string, one: string, many?: string) => { const n = num(r, k); if (n !== null) bits.push(plural(n, one, many)); };
  add("files_scanned", "file"); add("packages_checked", "package"); add("operations_reviewed", "operation"); add("operations_tested", "operation"); add("requests", "request"); add("addresses_visited", "address", "addresses"); add("pages_tested", "page"); if (!["playwright", "axe"].includes(r.engine)) add("findings", "finding");
  return bits.join(", ");
}

function Detail({ a }: { a: Assessment }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const running = isActive(a.status), done = isFinished(a.status);
  const was = useRef(running);
  useEffect(() => { if (was.current && !running) void cache.invalidateQueries(); was.current = running; }, [running, cache]);
  const findings = useFindings(new URLSearchParams({ assessment_id: a.id, limit: "200" }), done);
  const qa = useQa(new URLSearchParams({ assessment_id: a.id }), done);
  const cancel = useMutation({ mutationFn: () => api.post<Assessment>(`/assessments/${a.id}/cancel`), onSuccess: (x) => cache.setQueryData(["assessments", a.id], x) });
  const ended = a.runs.filter((r) => !["pending", "running"].includes(r.status)).length;
  const gaps = a.runs.filter((r) => ["failed", "unavailable"].includes(r.status));
  return (
    <>
      <PageHead title={a.application_name} actions={<>
        {running && <Button kind="danger" busy={cancel.isPending} disabled={a.cancel_requested} onClick={() => cancel.mutate()}>{a.cancel_requested ? "Cancelling" : "Cancel assessment"}</Button>}
        <ReportButton a={a} kind="primary" />
        {!running && <Link to={`/app/new?app=${a.application_id}`} className={buttonClass("secondary")}>Test again</Link>}
        {!running && <Confirm trigger={<Button kind="ghost">Delete</Button>} title="Delete this assessment?" body="Its QA results, screenshots and AI summary are deleted. Findings stay in the vulnerability list." action="Delete assessment"
          onConfirm={async () => { await api.del(`/assessments/${a.id}`); navigate(`/app/applications/${a.application_id}`); await cache.invalidateQueries(); }} />}
      </>}>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1"><span className="text-ink" role="status"><AssessmentState status={a.status} /></span><span>{dateTime(a.created_at)}</span>{a.started_at && <span>{duration(a.started_at, a.finished_at)}</span>}<Link to={`/app/applications/${a.application_id}`} className="text-link hover:underline">Application details</Link></div>
      </PageHead>
      <ErrorNote error={cancel.error ?? a.error} className="mb-8" />
      {a.retest_finding_id && <p className="mb-8 rounded-control bg-raise px-4 py-3">This is a retest of one finding. Only the tool that reported it ran. <Link className="underline underline-offset-4" to={`/app/vulnerabilities/${a.retest_finding_id}`}>View the finding</Link></p>}
      {a.status === "completed_with_gaps" && <p className="mb-8 rounded-control border border-medium/40 bg-medium/10 px-4 py-3">Some of what you asked for was not tested{gaps.length ? `: ${gaps.map((r) => r.engine_name).join(", ")}` : ""}. See the test details below before you rely on this result.</p>}
      {done && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_250px]">
          <Card className="p-6 md:p-8"><h2 className="mb-6 text-xl">{total(a.counts) ? `${plural(total(a.counts), "finding")} detected` : "No findings detected"}</h2><FindingStrip counts={a.counts} height={68} />{!total(a.counts) && <p className="mt-6 text-soft">Nothing was detected within the tests that ran. This is not proof that the application is secure.</p>}</Card>
          <dl className="grid grid-cols-3 gap-4 rounded-card border border-line bg-card p-6 lg:grid-cols-1"><div><dd className="text-3xl leading-none font-medium">{a.resolved}</dd><dt className="mt-1.5 text-sm text-ink/80">No longer detected</dt></div><div><dd className="text-3xl leading-none font-medium">{a.qa.failed ?? 0}</dd><dt className="mt-1.5 text-sm text-ink/80">QA checks failed</dt></div><div><dd className="text-3xl leading-none font-medium">{a.qa.passed ?? 0}</dd><dt className="mt-1.5 text-sm text-ink/80">QA checks passed</dt></div></dl>
        </div>)}
      <Section title={running ? `Tests: ${ended} of ${a.runs.length} ended` : "Tests"} className={done ? undefined : "mt-0"}>
        {running && <div className="mb-5 flex gap-1" aria-hidden>{a.runs.map((r) => <span key={r.id} className={`h-1.5 flex-1 rounded-full ${r.status === "completed" ? "bg-low" : r.status === "running" ? "animate-pulse bg-accent" : r.status === "pending" ? "bg-raise" : "bg-medium"}`} />)}</div>}
        <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">
          {a.runs.map((r) => (
            <li key={r.id} className="grid grid-cols-1 gap-x-6 gap-y-1 px-5 py-4 md:grid-cols-[1.1fr_10rem_1.4fr]">
              <div><p className="font-medium">{r.engine_name}</p><p className="text-sm text-soft">{r.categories.map((c) => CATEGORY[c][0]).join(", ")}{r.version && `, ${/^\d/.test(r.version) ? "version " : ""}${r.version}`}</p></div>
              <RunState status={r.status} />
              <div className="min-w-0 text-soft"><p className="break-words">{runNote(r)}</p>{r.started_at && <p className="text-sm">{duration(r.started_at, r.finished_at)}</p>}</div>
            </li>))}
        </ul>
        {running && <p className="mt-4 text-soft">You can leave this page. The assessment continues on the backend.</p>}
      </Section>
      {done && <AiSummaryCard a={a} names={new Map(findings.data?.items.map((f) => [f.id, f.title]))} />}
      {done && <Section title="Findings"><Load q={findings}>{(f) => (f.items.length ? <><FindingRows items={f.items} showApp={false} />{f.total > f.items.length && <Link className="mt-4 inline-block text-link hover:underline" to={`/app/vulnerabilities?assessment_id=${a.id}`}>View all {f.total}</Link>}</> : <p className="text-soft">Nothing was detected.</p>)}</Load></Section>}
      {done && !!qa.data?.length && <Section title="QA results"><QaList items={qa.data} /></Section>}
      {done && qa.isError && <ErrorNote error={qa.error} className="mt-8" />}
    </>
  );
}

function AiSummaryCard({ a, names }: { a: Assessment; names: Map<string, string> }) {
  const cache = useQueryClient();
  const ai = useStatus().data?.ai;
  const make = useMutation({ mutationFn: () => api.post<Assessment>(`/assessments/${a.id}/ai-summary`), onSuccess: (x) => cache.setQueryData(["assessments", a.id], x) });
  const s = a.ai_summary;
  const link = (id: string) => <Link key={id} className="text-link underline underline-offset-4" to={`/app/vulnerabilities/${id}`}>{names.get(id) ?? "Finding"}</Link>;
  return (
    <Section title="AI summary" aside={ai?.available && <Button kind="secondary" small busy={make.isPending} onClick={() => make.mutate()}>{s ? "Write again" : "Write summary"}</Button>}>
      {s ? (
        <Card className="p-6"><p className="max-w-[75ch] text-[16px]">{s.overview}</p>
          {!!s.key_risks.length && <><h3 className="mt-6 mb-2 font-medium">Main risks</h3><ul className="space-y-3">{s.key_risks.map((k) => <li key={k.text} className="max-w-[75ch]">{k.text} <span className="text-sm text-soft">Based on {k.finding_ids.map((id, i) => <span key={id}>{i > 0 && ", "}{link(id)}</span>)}</span></li>)}</ul></>}
          {!!s.fix_order.length && <><h3 className="mt-6 mb-2 font-medium">Suggested fix order</h3><ol className="list-decimal space-y-1 pl-5 marker:text-soft">{s.fix_order.map((id) => <li key={id}>{link(id)}</li>)}</ol></>}
          <h3 className="mt-6 mb-2 font-medium">Not covered</h3><p className="max-w-[75ch] text-soft">{s.what_was_not_covered}</p>
          <p className="mt-6 border-t border-line pt-4 text-sm text-soft">Written by {s.model} on {dateTime(s.generated_at)} from the scanner results. Check it before you rely on it.</p></Card>
      ) : <p className="text-soft">{ai?.available ? "The AI analyst can summarise these results. Findings are sent to your AI provider with secrets masked." : (ai?.reason ?? "The AI analyst is not set up.")}</p>}
      <ErrorNote error={make.error} className="mt-4" />
    </Section>
  );
}
