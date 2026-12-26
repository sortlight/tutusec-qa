import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, Search } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { cap, ClassLabel, FindingState, SeverityLabel } from "@/components/severity";
import { Card4, Stat, Tabs } from "@/components/data";
import { Button, buttonClass, Card, Code, Empty, ErrorNote, PageHead, Term } from "@/components/ui";
import { api } from "@/lib/api";
import { date, dateTime, FINDING_STATUS, place, plural } from "@/lib/format";
import { useApplication, useApplications, useAssessments, useFinding, useFindings, useStatus, useSummary } from "@/lib/queries";
import { SEVERITIES, type Assessment, type FindingDetail, type FindingStatus, type Severity, type Summary } from "@/lib/types";
import { Field, FindingRows, Load, Section } from "./shared";

const PAGE = 50;
const FILTERS = ["severity", "application_id", "assessment_id", "status", "q"];
const TABS = [["", "Unresolved"], ["in_progress", "In progress"], ["fixed", "Fixed"], ["dismissed", "Dismissed"], ["all", "All"]] as const;
const STATUSES: Record<string, FindingStatus[]> = { "": ["open", "in_progress"], dismissed: ["accepted_risk", "false_positive"], all: [] };

export function Vulnerabilities() {
  const [params, setParams] = useSearchParams();
  const apps = useApplications();
  const cache = useQueryClient();
  const appId = params.get("application_id") ?? "";
  const runs = useAssessments(appId || undefined);
  const sum = useSummary(appId || undefined);
  const wanted = params.get("q") ?? "";
  const [text, setText] = useState(wanted);
  const applied = useRef(wanted);
  const change = (k: string, v: string) => { if (k === "q") applied.current = v; setParams((p) => { v ? p.set(k, v) : p.delete(k); p.delete("offset"); if (k === "application_id") p.delete("assessment_id"); return p; }, { replace: true }); };
  useEffect(() => { if (wanted !== applied.current) { applied.current = wanted; setText(wanted); } }, [wanted]); // a search from the top bar
  useEffect(() => { const t = setTimeout(() => { if (text !== applied.current) change("q", text); }, 300); return () => clearTimeout(t); });
  const offset = Number(params.get("offset")) || 0;
  const tab = params.get("status") ?? "";
  const query = new URLSearchParams(params);
  query.set("limit", String(PAGE));
  query.delete("status");
  for (const s of STATUSES[tab] ?? [tab]) query.append("status", s);
  const q = useFindings(query);
  const filtered = FILTERS.some((k) => params.has(k));
  const jump = (n: number) => setParams((p) => { p.set("offset", String(n)); return p; });
  const toolbar = (
    <>
      <Tabs label="Status" value={tab} options={TABS} onChange={(v) => change("status", v)} />
      <label className="relative min-w-44 flex-1 lg:ml-auto lg:max-w-60"><span className="sr-only">Search findings</span><Search className="absolute top-3 left-3 size-[18px] text-soft" aria-hidden /><input className="field pl-10" type="search" placeholder="Search" maxLength={100} value={text} onChange={(e) => setText(e.target.value)} /></label>
      <Link to="/app/new" className={buttonClass()}><Plus className="size-4" aria-hidden />New assessment</Link>
      <div className="grid w-full grid-cols-1 gap-3 sm:grid-cols-3">
        <select className="field" aria-label="Severity" value={params.get("severity") ?? ""} onChange={(e) => change("severity", e.target.value)}><option value="">All severities</option>{SEVERITIES.map((s) => <option key={s} value={s}>{cap(s)}</option>)}</select>
        <select className="field" aria-label="Application" value={appId} onChange={(e) => change("application_id", e.target.value)}><option value="">All applications</option>{apps.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <select className="field" aria-label="Assessment" value={params.get("assessment_id") ?? ""} onChange={(e) => change("assessment_id", e.target.value)}><option value="">All assessments</option>{runs.data?.map((a) => <option key={a.id} value={a.id}>{appId ? "" : `${a.application_name}, `}{dateTime(a.created_at)}</option>)}</select>
      </div>
    </>);
  return (
    <>
      <PageHead title="Vulnerabilities" actions={<Button kind="soft" busy={q.isFetching} onClick={() => { for (const k of ["findings", "assessments"]) void cache.invalidateQueries({ queryKey: [k] }); }}>{!q.isFetching && <RefreshCw className="size-4" aria-hidden />}Refresh results</Button>}>Security findings from every assessment. Repeat scans update a finding instead of copying it.</PageHead>
      {sum.data && <div className="mb-5"><SeverityStats s={sum.data} apps={appId ? 1 : apps.data?.filter((a) => a.assessments).length} /></div>}
      <Load q={q}>{(d) => (
        <>
          <FindingRows items={d.items} toolbar={toolbar} footer={!!d.items.length && <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-soft"><span role="status">{d.total > PAGE ? `${offset + 1} to ${offset + d.items.length} of ${plural(d.total, "finding")}` : plural(d.total, "finding")}</span>{d.total > PAGE && <span className="flex gap-2"><Button kind="secondary" small disabled={!offset} onClick={() => jump(Math.max(0, offset - PAGE))}>Previous</Button><Button kind="secondary" small disabled={offset + PAGE >= d.total} onClick={() => jump(offset + PAGE)}>Next</Button></span>}</div>} />
          {!d.items.length && <div className="mt-4">{filtered ? <Empty title="No findings match these filters" action={<Button kind="secondary" onClick={() => { applied.current = ""; setText(""); setParams({}); }}>Clear filters</Button>}>Change or clear the filters to see more.</Empty>
            : <Empty title="No open findings" action={<Button kind="secondary" onClick={() => change("status", "all")}>Show resolved findings</Button>}>Findings appear here after an assessment detects something.</Empty>}</div>}
        </>)}</Load>
    </>
  );
}

export function SeverityStats({ s, apps }: { s: Summary; apps?: number }) {
  const add = (keys: Severity[], k: "open" | "in_progress" | "found" | "fixed") => keys.reduce((n, x) => n + s[x][k], 0);
  const box = (label: string, keys: Severity[], note?: string) => <Stat label={label} value={add(keys, "open") + add(keys, "in_progress")} net={add(keys, "found") - add(keys, "fixed")} note={note ?? `${add(keys, "open")} open, ${add(keys, "in_progress")} in progress`} />;
  return <Card4>{box("Unresolved findings", [...SEVERITIES], apps === undefined ? undefined : `Across ${plural(apps, "application")}`)}{box("Critical", ["critical"])}{box("High", ["high"])}{box("Medium and low", ["medium", "low"], `${add(["medium"], "open") + add(["medium"], "in_progress")} medium, ${add(["low"], "open") + add(["low"], "in_progress")} low`)}</Card4>;
}

export function FindingPage() {
  const { id = "" } = useParams();
  return <Load q={useFinding(id)}>{(f) => <Detail key={f.id} f={f} />}</Load>;
}

const Block = ({ title, children }: { title: string; children: ReactNode }) => <section className="mt-9 first:mt-0"><h2 className="mb-2 text-lg">{title}</h2><div className="max-w-[72ch] text-[16px] leading-relaxed whitespace-pre-line">{children}</div></section>;

function Detail({ f }: { f: FindingDetail }) {
  const cache = useQueryClient();
  const app = useApplication(f.application_id);
  const ai = useStatus().data?.ai;
  const analyse = useMutation({ mutationFn: () => api.post<FindingDetail>(`/findings/${f.id}/analyse`), onSuccess: (x) => cache.setQueryData(["finding", f.id], x) });
  const a = f.ai_analysis;
  const facts: [string, ReactNode][] = [
    ["Classification", <ClassLabel value={f.classification} />], ["Confidence", <Term tip="How sure the tool is that this is a real problem, before anyone has checked it.">{cap(f.confidence)}</Term>], ["Found by", f.engine_name], ["Rule", <span className="font-mono text-[13px] break-all">{f.rule_id}</span>],
    ["Detected", dateTime(f.detected_at)], ["Last checked", f.last_checked_at ? `${dateTime(f.last_checked_at)}, ${f.last_check === "detected" ? "still detected" : "not detected"}` : "Not yet"], ...(f.resolved_at ? [["Resolved", date(f.resolved_at)] as [string, ReactNode]] : []),
  ];
  return (
    <>
      <p className="mb-3 text-soft"><Link className="hover:text-ink" to="/app/vulnerabilities">Vulnerabilities</Link> / <Link className="hover:text-ink" to={`/app/applications/${f.application_id}`}>{f.application_name}</Link></p>
      <PageHead title={f.title}><div className="flex flex-wrap items-center gap-x-6 gap-y-1.5 text-ink"><SeverityLabel severity={f.severity} /><FindingState status={f.status} /><span className="font-mono text-[13px] break-all text-soft">{place(f)}</span></div></PageHead>
      <div className="grid grid-cols-1 gap-x-12 gap-y-10 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">
          <Block title="What was found">{f.description}</Block>
          {f.evidence && <section className="mt-9"><h2 className="mb-2 text-lg">Evidence</h2><Code label="Evidence">{f.evidence}</Code><p className="mt-2 text-sm text-soft">Values that look like secrets are masked.</p></section>}
          {f.impact && <Block title="Potential impact">{f.impact}</Block>}
          {f.business_impact && <Block title="Business impact">{f.business_impact}</Block>}
          {f.remediation && <Block title="Recommended fix">{f.remediation}</Block>}
          {!!f.references.length && <section className="mt-9"><h2 className="mb-2 text-lg">References</h2><ul className="space-y-1.5">{f.references.map((r) => <li key={r}>{/^https?:\/\//.test(r) ? <a href={r} target="_blank" rel="noreferrer noopener" className="break-all text-link underline underline-offset-4">{r}</a> : r}</li>)}</ul></section>}
          <Section title="AI analysis" aside={ai?.available && <Button kind="secondary" small busy={analyse.isPending} onClick={() => analyse.mutate()}>{a ? "Analyse again" : "Explain this finding"}</Button>}>
            <ErrorNote error={analyse.error} className="mb-4" />
            {a ? (
              <Card className="p-6">
                <p className="mb-5 flex flex-wrap gap-x-6 gap-y-1 text-soft"><span>{{ likely_real: "Likely a real problem", possible_false_positive: "Possibly a false positive", needs_manual_check: "Needs a manual check" }[a.verdict]}</span><span>{{ fix_first: "Fix first", fix_soon: "Fix soon", plan: "Plan a fix", optional: "Optional" }[a.priority]}</span></p>
                <Block title="In plain language">{a.plain_explanation}</Block><Block title="Technical risk">{a.technical_risk}</Block><Block title="Business impact">{a.business_impact}</Block>
                {!!a.affected.length && <Block title="Affected">{a.affected.join("\n")}</Block>}
                <section className="mt-9"><h2 className="mb-2 text-lg">Steps to fix</h2><ol className="max-w-[72ch] list-decimal space-y-1.5 pl-5 text-[16px] marker:text-soft">{a.remediation_steps.map((s) => <li key={s}>{s}</li>)}</ol></section>
                {a.code_suggestion && <section className="mt-9"><h2 className="mb-2 text-lg">Suggested code</h2><Code label="Suggested code">{a.code_suggestion.code}</Code><p className="mt-2 text-sm text-soft">{a.code_suggestion.note} Your uploaded code was not changed.</p></section>}
                <Block title="What is uncertain">{a.uncertainty}</Block>
                <p className="mt-8 border-t border-line pt-4 text-sm text-soft">Written by {a.model} on {dateTime(a.generated_at)} from the evidence above. The scanner's result is unchanged. Check the advice before you use it.</p>
              </Card>
            ) : <p className="text-soft">{ai?.available ? "The AI analyst can explain this finding and suggest a fix. The masked evidence is sent to your AI provider." : (ai?.reason ?? "The AI analyst is not set up.")}</p>}
          </Section>
        </div>
        <aside className="space-y-4">
          <StatusForm key={f.status} f={f} />
          <Retest f={f} artifacts={app.data?.artifacts.map((x) => ({ id: x.id, label: `${x.filename}, ${dateTime(x.created_at)}` })) ?? []} />
          <Card className="p-5"><dl className="space-y-3.5">{facts.map(([k, v]) => <div key={k}><dt className="text-sm text-soft">{k}</dt><dd>{v}</dd></div>)}</dl></Card>
          <Card className="p-5"><h2 className="mb-3 font-medium">History</h2><ol className="space-y-3">{f.events.map((e, i) => <li key={i} className="border-l-2 border-line-strong pl-3"><p className="break-words">{e.detail}</p><p className="text-sm text-soft">{dateTime(e.at)}</p></li>)}</ol></Card>
        </aside>
      </div>
    </>
  );
}

function StatusForm({ f }: { f: FindingDetail }) {
  const cache = useQueryClient();
  const [status, setStatus] = useState<FindingStatus>(f.status);
  const [note, setNote] = useState("");
  const save = useMutation({ mutationFn: () => api.patch<FindingDetail>(`/findings/${f.id}`, { status, note }), onSuccess: (x) => { cache.setQueryData(["finding", f.id], x); setNote(""); for (const k of ["findings", "overview", "applications", "assessments"]) void cache.invalidateQueries({ queryKey: [k] }); } });
  return (
    <Card className="p-5"><form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <Field label="Status"><select className="field" value={status} onChange={(e) => setStatus(e.target.value as FindingStatus)}>{Object.entries(FINDING_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      <Field label="Note" hint={status === "accepted_risk" ? "Say who accepted the risk and why." : undefined}><textarea className="field" rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <ErrorNote error={save.error} />
      <Button type="submit" kind="secondary" className="w-full" busy={save.isPending} disabled={status === f.status && !note.trim()}>Save status</Button>
    </form></Card>
  );
}

function Retest({ f, artifacts }: { f: FindingDetail; artifacts: { id: string; label: string }[] }) {
  const navigate = useNavigate();
  const cache = useQueryClient();
  const [art, setArt] = useState("");
  const go = useMutation({ mutationFn: () => api.post<Assessment>(`/findings/${f.id}/retest`, { artifact_id: art || null }), onSuccess: (a) => { void cache.invalidateQueries(); navigate(`/app/assessments/${a.id}`); } });
  return (
    <Card className="space-y-4 p-5">
      <div><h2 className="font-medium">Verify a fix</h2><p className="mt-1 text-sm text-soft">{artifacts.length ? <>Upload the fixed version on the <Link className="text-link underline underline-offset-4" to={`/app/applications/${f.application_id}`}>application page</Link>, then retest. </> : ""}Only {f.engine_name} runs.</p></div>
      {artifacts.length > 0 && <Field label="Version to test"><select className="field" value={art} onChange={(e) => setArt(e.target.value)}><option value="">Newest upload</option>{artifacts.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}</select></Field>}
      <ErrorNote error={go.error} />
      <Button className="w-full" busy={go.isPending} onClick={() => go.mutate()}>Retest</Button>
    </Card>
  );
}
