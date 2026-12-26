import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Plus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CountRow, FindingStrip } from "@/components/severity";
import { Button, buttonClass, Card, Confirm, CopyButton, Dialog, Empty, ErrorNote, PageHead, Switch } from "@/components/ui";
import { api } from "@/lib/api";
import { bytes, date, dateTime } from "@/lib/format";
import { useApplication, useApplications, useAssessments } from "@/lib/queries";
import type { Application } from "@/lib/types";
import { AssessmentRows, Field, Load, Section } from "./shared";
import { Dropzone } from "./Upload";

function EditDialog({ open, onOpenChange, app }: { open: boolean; onOpenChange: (o: boolean) => void; app?: Application }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState(app?.name ?? "");
  const [description, setDescription] = useState(app?.description ?? "");
  const save = useMutation({
    mutationFn: () => (app ? api.patch<Application>(`/applications/${app.id}`, { name, description }) : api.post<Application>("/applications", { name, description })),
    onSuccess: (a) => { void cache.invalidateQueries(); onOpenChange(false); if (!app) navigate(`/app/applications/${a.id}`); },
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={app ? "Edit application" : "Add application"}>
      <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Name"><input className="field" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Description" hint="Optional. It appears in reports."><textarea className="field" rows={3} maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
        <ErrorNote error={save.error} />
        <div className="flex justify-end"><Button type="submit" busy={save.isPending} disabled={!name.trim()}>{app ? "Save changes" : "Add application"}</Button></div>
      </form>
    </Dialog>
  );
}

export function Applications() {
  const q = useApplications();
  const [open, setOpen] = useState(false);
  const add = <Button onClick={() => setOpen(true)}><Plus className="size-4" aria-hidden />Add application</Button>;
  return (
    <>
      <PageHead title="Applications" actions={q.data?.length ? add : undefined} />
      <EditDialog open={open} onOpenChange={setOpen} />
      <Load q={q}>{(items) => (items.length ? (
        <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {items.map((a) => (
            <li key={a.id}><Link to={`/app/applications/${a.id}`} className="flex h-full flex-col rounded-card border border-line bg-card p-6 transition-colors hover:border-line-strong hover:bg-raise">
              <h2 className="text-xl break-words">{a.name}</h2>
              <p className="mt-1 mb-6 text-soft">{a.type ? [a.type, a.technologies.slice(0, 4).join(", ")].filter(Boolean).join(": ") : "Nothing uploaded yet"}</p>
              <div className="mt-auto flex flex-wrap items-end justify-between gap-3"><CountRow counts={a.open_counts} empty={a.assessments ? "No open findings" : "Not tested"} /><span className="text-sm text-soft">{a.last_assessment ? `Last assessed ${date(a.last_assessment.created_at)}` : `Added ${date(a.created_at)}`}</span></div>
            </Link></li>))}
        </ul>
      ) : <Empty title="No applications yet" action={add}>Add an application to keep its uploads, assessments and findings together.</Empty>)}</Load>
    </>
  );
}

export function ApplicationPage() {
  const { id = "" } = useParams();
  return <Load q={useApplication(id)}>{(a) => <Detail key={a.id} a={a} />}</Load>;
}

function Detail({ a }: { a: Application }) {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const history = useAssessments(a.id);
  const [edit, setEdit] = useState(false);
  const ready = !!a.artifacts.length || !!a.target?.verified;
  return (
    <>
      <PageHead title={a.name} actions={<>{ready && <Link to={`/app/new?app=${a.id}`} className={buttonClass()}>Start assessment</Link>}<Button kind="secondary" onClick={() => setEdit(true)}>Edit</Button>
        <Confirm trigger={<Button kind="danger">Remove</Button>} title={`Remove ${a.name}?`} body="This deletes its uploads, assessments, findings and screenshots. It cannot be undone." action="Remove application"
          onConfirm={async () => { await api.del(`/applications/${a.id}`); navigate("/app/applications"); cache.removeQueries({ queryKey: ["applications", a.id] }); await cache.invalidateQueries(); }} /></>}>
        {a.description && <p className="whitespace-pre-line">{a.description}</p>}<p>{[a.type, ...a.technologies].filter(Boolean).join(", ") || "Nothing uploaded yet"}</p>
      </PageHead>
      {edit && <EditDialog open onOpenChange={setEdit} app={a} />}
      {a.assessments > 0 && <Card className="p-6 md:p-8"><div className="mb-6 flex flex-wrap items-baseline justify-between gap-3"><h2 className="text-xl">Open findings</h2><Link to={`/app/vulnerabilities?application_id=${a.id}`} className="text-link hover:underline">View findings</Link></div><FindingStrip counts={a.open_counts} height={56} /></Card>}
      <Section title="Assessments" className={a.assessments ? undefined : "mt-0"}><Load q={history}>{(h) => (h.length ? <AssessmentRows items={h} showApp={false} /> : <p className="text-soft">{ready ? "No assessments yet. Start one to see results here." : "Upload a file or add a live address, then start an assessment."}</p>)}</Load></Section>
      <Section title="Uploads">
        {!!a.artifacts.length && <ul className="mb-5 divide-y divide-line overflow-hidden rounded-card border border-line bg-card">{a.artifacts.map((x) => (
          <li key={x.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-4"><div className="min-w-0"><p className="font-medium break-words">{x.filename}</p><p className="text-sm text-soft">{x.detection.type}, {bytes(x.size)}, {dateTime(x.created_at)}</p></div><Link to={`/app/new?app=${a.id}&upload=${x.id}`} className={buttonClass("secondary", true)}>Test this version</Link></li>))}</ul>}
        <Dropzone prepare={async () => a.id} onDone={() => void cache.invalidateQueries({ queryKey: ["applications"] })} />
      </Section>
      <Section title="Live address"><Target a={a} /></Section>
    </>
  );
}

function Target({ a }: { a: Application }) {
  const cache = useQueryClient();
  const [url, setUrl] = useState("https://");
  const [ok, setOk] = useState(false);
  const put = (x: Application) => cache.setQueryData(["applications", a.id], x);
  const save = useMutation({ mutationFn: () => api.put<Application>(`/applications/${a.id}/target`, { url, authorised: ok }), onSuccess: put });
  const verify = useMutation({ mutationFn: () => api.post<Application>(`/applications/${a.id}/target/verify`), onSuccess: put });
  const active = useMutation({ mutationFn: (allowed: boolean) => api.put<Application>(`/applications/${a.id}/target/active`, { allowed }), onSuccess: put });
  const t = a.target;
  if (!t) return (
    <form className="max-w-2xl" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <p className="mb-5 text-soft">Optional. Add the address of a running copy to test its pages or API. You will need to prove that you control it.</p>
      <Field label="Address"><input className="field" type="url" required value={url} onChange={(e) => setUrl(e.target.value)} spellCheck={false} /></Field>
      <label className="mt-4 flex cursor-pointer items-start gap-3"><input type="checkbox" className="mt-1 size-4 accent-accent" checked={ok} onChange={(e) => setOk(e.target.checked)} /><span>I own this site or have written permission to test it</span></label>
      <ErrorNote error={save.error} className="mt-4" />
      <Button type="submit" kind="secondary" className="mt-5" busy={save.isPending} disabled={!ok}>Add address</Button>
    </form>
  );
  const remove = <Confirm trigger={<Button kind="ghost" small>Remove address</Button>} title="Remove this address?" body="You will need to verify it again to test it later. Past results are kept." action="Remove address" onConfirm={async () => put(await api.del<Application>(`/applications/${a.id}/target`))} />;
  return (
    <Card className="p-6">
      <div className="flex flex-wrap items-start justify-between gap-4"><div className="min-w-0"><p className="font-medium break-all">{t.url}</p>
        {t.verified ? <p className="mt-1 flex items-center gap-2 text-soft"><CircleCheck className="size-4 text-low" aria-hidden />Verified {date(t.verified_at!)}{t.verified_by === "operator allowlist" ? ", allowed by the backend's settings" : ". Lasts 30 days."}</p> : <p className="mt-1 text-medium">Not verified yet</p>}</div>{remove}</div>
      {t.verified ? (
        <div className="mt-6 flex items-start justify-between gap-6 border-t border-line pt-5"><div><p className="font-medium">Allow active testing</p><p className="mt-0.5 max-w-[62ch] text-sm text-soft">Lets assessments send attack-style requests, submit forms and change data on this address. Use it on a test environment, not on a live service that people depend on.</p></div><Switch label="Allow active testing" checked={t.active_allowed} disabled={active.isPending} onChange={(v) => active.mutate(v)} /></div>
      ) : (
        <ol className="mt-6 space-y-5 border-t border-line pt-5">
          <li><p className="mb-2 font-medium">1. Create a text file that contains only this code</p><div className="flex flex-wrap items-center gap-3"><code className="rounded-control border border-line bg-night px-3 py-2 font-mono text-[13px] break-all">{t.token}</code><CopyButton text={t.token} label="Copy code" /></div></li>
          <li><p className="mb-2 font-medium">2. Publish it at this address</p><div className="flex flex-wrap items-center gap-3"><code className="rounded-control border border-line bg-night px-3 py-2 font-mono text-[13px] break-all">{t.file_url}</code><CopyButton text={t.file_url} label="Copy address" /></div></li>
          <li><p className="mb-1 font-medium">3. Verify</p><p className="mb-3 text-sm text-soft">You can also add the code to the home page: <code className="font-mono text-[12.5px] break-all">{`<meta name="tutusec-verification" content="${t.token}">`}</code></p><Button busy={verify.isPending} onClick={() => verify.mutate()}>Verify address</Button></li>
        </ol>)}
      <ErrorNote error={verify.error ?? active.error} className="mt-5" />
      {a.artifacts.length === 0 && t.verified && <p className="mt-5 text-sm text-soft">Upload the source code as well to check the code, dependencies and configuration.</p>}
    </Card>
  );
}
