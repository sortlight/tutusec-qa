import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AssessmentState, cap, CountRow, QaState } from "@/components/severity";
import { Button, buttonClass, Dialog, Empty, ErrorNote, PageHead, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { CATEGORY, dateTime, isFinished, plural, QA_STATUS } from "@/lib/format";
import { useApplications, useAssessments, useQa } from "@/lib/queries";
import type { Category, QaResult, QaStatus } from "@/lib/types";
import { Load, ReportButton } from "./shared";

const RANK: Record<QaStatus, number> = { failed: 0, warning: 1, skipped: 2, passed: 3 };

function Screenshot({ q, onClose }: { q: QaResult; onClose: () => void }) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    let url = "", gone = false;
    api.blob(`/qa-results/${q.id}/screenshot`).then(({ blob }) => { if (!gone) setSrc((url = URL.createObjectURL(blob))); }).catch(setError);
    return () => { gone = true; if (url) URL.revokeObjectURL(url); };
  }, [q.id]);
  return <Dialog open onOpenChange={onClose} title={q.name} description={q.url ?? undefined}><ErrorNote error={error} />{src ? <img src={src} alt={`Page during the check: ${q.name}`} className="w-full rounded-control border border-line" /> : !error && <Spinner />}</Dialog>;
}

export function QaList({ items, showApp }: { items: QaResult[]; showApp?: boolean }) {
  const [shot, setShot] = useState<QaResult | null>(null);
  return (
    <>
      <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">
        {[...items].sort((a, b) => RANK[a.status] - RANK[b.status]).map((q) => (
          <li key={q.id} className="grid grid-cols-1 gap-x-6 gap-y-2 px-5 py-4 md:grid-cols-[7rem_minmax(0,1fr)_auto]">
            <QaState status={q.status} />
            <div className="min-w-0"><p className="font-medium break-words">{q.name}</p><p className="text-sm break-all text-soft">{[showApp && q.application_name, CATEGORY[q.category as Category]?.[0], q.severity && q.status !== "passed" && `${cap(q.severity)} severity`, q.url].filter(Boolean).join(", ")}</p>
              {q.detail && <p className="mt-2 max-w-[80ch] break-words whitespace-pre-line">{q.detail}</p>}
              {q.remediation && q.status !== "passed" && <p className="mt-2 max-w-[80ch] break-words text-soft"><span className="text-ink">Fix:</span> {q.remediation}{q.help_url && <> <a className="text-link underline underline-offset-4" href={q.help_url} target="_blank" rel="noreferrer noopener">Learn more</a></>}</p>}</div>
            {q.has_screenshot && <Button kind="secondary" small className="self-start justify-self-start" onClick={() => setShot(q)}>View screenshot</Button>}
          </li>))}
      </ul>
      {shot && <Screenshot q={shot} onClose={() => setShot(null)} />}
    </>
  );
}

export function QaResults() {
  const [params, setParams] = useSearchParams();
  const apps = useApplications();
  const app = params.get("application_id") ?? "", category = params.get("category") ?? "", status = params.get("status") ?? "";
  const query = new URLSearchParams({ latest: "true" });
  if (app) query.set("application_id", app);
  if (category) query.set("category", category);
  const q = useQa(query);
  const change = (k: string, v: string) => setParams((p) => { v ? p.set(k, v) : p.delete(k); return p; }, { replace: true });
  const filtered = !!(app || category || status);
  return (
    <>
      <PageHead title="QA results">Functional, accessibility and API checks from the latest assessment of each application.</PageHead>
      <div className="mb-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <select className="field" aria-label="Application" value={app} onChange={(e) => change("application_id", e.target.value)}><option value="">All applications</option>{apps.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <select className="field" aria-label="Test type" value={category} onChange={(e) => change("category", e.target.value)}><option value="">All test types</option>{(["functional", "accessibility", "api"] as const).map((c) => <option key={c} value={c}>{CATEGORY[c][0]}</option>)}</select>
        <select className="field" aria-label="Result" value={status} onChange={(e) => change("status", e.target.value)}><option value="">All results</option>{Object.entries(QA_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      <Load q={q}>{(all) => { const items = all.filter((x) => !status || x.status === status); return items.length ? <><p className="mb-3 text-soft" role="status">{plural(items.length, "result")}</p><QaList items={items} showApp /></>
        : filtered ? <Empty title="No results match these filters" action={<Button kind="secondary" onClick={() => setParams({})}>Clear filters</Button>}>Change or clear the filters to see more.</Empty>
        : <Empty title="No QA results yet" action={<Link to="/app/new" className={buttonClass()}>New assessment</Link>}>Run functional QA on a built site or a verified live address to see broken links, failing forms and page errors here.</Empty>; }}</Load>
    </>
  );
}

export function Reports() {
  const q = useAssessments();
  return (
    <>
      <PageHead title="Reports">A PDF for each finished assessment, with findings, evidence, fixes and what was not tested.</PageHead>
      <Load q={q}>{(all) => { const items = all.filter((a) => isFinished(a.status)); return items.length ? (
        <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">{items.map((a) => (
          <li key={a.id} className="grid grid-cols-1 gap-x-6 gap-y-3 px-5 py-4 md:grid-cols-[1.4fr_1fr_1fr_auto] md:items-center"><Link to={`/app/assessments/${a.id}`} className="min-w-0 hover:text-link"><span className="block truncate font-medium">{a.application_name}</span><span className="text-sm text-soft">{dateTime(a.created_at)}{a.retest_finding_id && ", retest"}</span></Link><AssessmentState status={a.status} /><CountRow counts={a.counts} /><ReportButton a={a} small /></li>))}</ul>
      ) : <Empty title="No reports yet" action={<Link to="/app/new" className={buttonClass()}>New assessment</Link>}>A report is ready as soon as an assessment finishes.</Empty>; }}</Load>
    </>
  );
}
