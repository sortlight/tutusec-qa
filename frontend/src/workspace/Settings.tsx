import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Button, Card, Confirm, ErrorNote, PageHead, Switch } from "@/components/ui";
import { api } from "@/lib/api";
import { useConnection } from "@/lib/connection";
import { dateTime } from "@/lib/format";
import { useStatus } from "@/lib/queries";
import type { AuditEvent, SystemStatus } from "@/lib/types";
import { Field, Load, Section } from "./shared";

export function Settings() {
  const q = useStatus();
  return <><PageHead title="Settings" /><Load q={q}>{(s) => <Body s={s} />}</Load></>;
}

function Body({ s }: { s: SystemStatus }) {
  const cache = useQueryClient();
  const audit = useQuery({ queryKey: ["audit"], queryFn: () => api.get<AuditEvent[]>("/audit?limit=30") });
  const toggle = useMutation({ mutationFn: (x: { id: string; enabled: boolean }) => api.put(`/engines/${x.id}`, { enabled: x.enabled }), onSuccess: () => cache.invalidateQueries({ queryKey: ["status"] }) });
  return (
    <>
      <Section title="Testing tools" className="mt-0">
        <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">
          {s.engines.map((e) => (
            <li key={e.id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-6 gap-y-1 px-5 py-4 md:grid-cols-[1.4fr_1.3fr_auto]">
              <div><p className="font-medium">{e.name}</p><p className="text-sm text-soft">{e.purpose}</p></div>
              <div className="max-md:col-span-2 max-md:row-start-2"><p className="flex items-center gap-2">{e.available ? <CircleCheck className="size-4 shrink-0 text-low" aria-hidden /> : <TriangleAlert className="size-4 shrink-0 text-medium" aria-hidden />}{e.available ? "Available" : "Not available"}</p><p className="text-sm break-words text-soft">{e.info}</p>{e.setup_hint && <p className="mt-1 text-sm break-words">{e.setup_hint}</p>}</div>
              <Switch label={`Use ${e.name}`} checked={e.enabled} disabled={toggle.isPending} onChange={(enabled) => toggle.mutate({ id: e.id, enabled })} />
            </li>))}
        </ul>
        <ErrorNote error={toggle.error} className="mt-4" />
      </Section>
      <Section title="AI analyst"><Card className="p-5">{s.ai.available ? <p>On, using {s.ai.model} from {s.ai.provider === "openai" ? "OpenAI" : "Anthropic"}.</p> : <p>{s.ai.reason}</p>}<p className="mt-2 max-w-[75ch] text-sm text-soft">API keys are set in the backend's .env file and never reach this browser. Scans work without the AI analyst.</p></Card></Section>
      <Section title="Connection"><Backend version={s.version} /></Section>
      <Section title="Upload limits"><p className="text-soft">Files up to {s.limits.upload_mb} MB, {s.limits.extracted_mb.toLocaleString("en-GB")} MB when extracted, and {s.limits.files.toLocaleString("en-GB")} files. Change them in the backend's .env file.</p></Section>
      <Section title="Activity log"><Load q={audit}>{(rows) => (
        <div className="max-h-96 overflow-auto rounded-card border border-line bg-card" tabIndex={0} aria-label="Activity log"><table className="w-full min-w-[560px] text-left text-sm"><thead className="sticky top-0 bg-card text-soft"><tr>{["When", "Event", "Who", "From"].map((h) => <th key={h} className="px-5 py-3 font-medium">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-line">{rows.map((r) => <tr key={r.id}><td className="px-5 py-2.5 whitespace-nowrap text-soft">{dateTime(r.at)}</td><td className="px-5 py-2.5">{r.action.replace(/[._]/g, " ").replace(/^./, (c) => c.toUpperCase())}{typeof (r.detail.name ?? r.detail.file ?? r.detail.url) === "string" && <span className="text-soft">, {String(r.detail.name ?? r.detail.file ?? r.detail.url)}</span>}</td><td className="px-5 py-2.5 text-soft">{r.actor}</td><td className="px-5 py-2.5 text-soft">{r.client}</td></tr>)}</tbody></table></div>)}</Load></Section>
      <Section title="Delete all data"><p className="mb-4 max-w-[70ch] text-soft">Deletes every application, upload, assessment, finding and screenshot. Settings and the activity log are kept.</p>
        <Confirm trigger={<Button kind="danger">Delete all data</Button>} title="Delete all data?" body="Every application and its results will be deleted. This cannot be undone." action="Delete all data" typed="DELETE" onConfirm={async () => { await api.post("/data/delete-all", { confirm: "DELETE" }); await cache.invalidateQueries(); }} /></Section>
    </>
  );
}

function Backend({ version }: { version: string }) {
  const { base, connect } = useConnection();
  const cache = useQueryClient();
  const [address, setAddress] = useState(base || location.origin);
  const go = useMutation({ mutationFn: () => connect(address), onSuccess: () => cache.clear() });
  return (
    <form className="max-w-xl" onSubmit={(e) => { e.preventDefault(); go.mutate(); }}>
      <Field label="Backend address" hint={`Connected to version ${version}. Changing the address may ask you to sign in again.`}><input className="field" value={address} onChange={(e) => setAddress(e.target.value)} spellCheck={false} inputMode="url" /></Field>
      <ErrorNote error={go.error} className="mt-4" />
      <Button type="submit" kind="secondary" className="mt-4" busy={go.isPending} disabled={address.trim() === (base || location.origin)}>Change backend</Button>
    </form>
  );
}
