import { FolderUp, Upload as UploadIcon } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { Bar, Button, cx, ErrorNote } from "@/components/ui";
import { upload } from "@/lib/api";
import { bytes } from "@/lib/format";
import { fromDrop, fromInput, zipEntries, type Entry } from "@/lib/folder";
import { useStatus } from "@/lib/queries";
import type { Artifact } from "@/lib/types";

const TYPES = /\.(zip|apk|ipa)$/i;
type Phase = { kind: "idle" } | { kind: "zipping" } | { kind: "sending"; name: string; size: number; done: number } | { kind: "checking"; name: string };

/** `prepare` returns the application to upload to, creating it when needed. */
export function Dropzone({ prepare, onDone }: { prepare: (suggestedName: string) => Promise<string>; onDone: (a: Artifact, applicationId: string) => void }) {
  const limits = useStatus().data?.limits;
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [error, setError] = useState<unknown>(null);
  const [over, setOver] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const folder = useRef<HTMLInputElement>(null);
  const cancel = useRef<() => void>(undefined);
  useEffect(() => () => cancel.current?.(), []);
  const maxMb = limits?.upload_mb ?? 200;

  const send = async (body: Blob, name: string) => {
    if (!TYPES.test(name)) throw new Error("Unsupported file type. Choose a .zip, .apk or .ipa file, or a project folder.");
    if (!body.size) throw new Error("That file is empty");
    if (body.size > maxMb * 1024 * 1024) throw new Error(`That file is ${bytes(body.size)}. The limit is ${maxMb} MB.`);
    const app = await prepare(name.replace(TYPES, ""));
    setPhase({ kind: "sending", name, size: body.size, done: 0 });
    const job = upload<Artifact>(`/applications/${app}/artifacts`, body, name, (f) => setPhase(f < 1 ? { kind: "sending", name, size: body.size, done: f } : { kind: "checking", name }));
    cancel.current = job.cancel;
    onDone(await job.promise, app);
  };
  const run = async (work: () => Promise<void>) => { setError(null); try { await work(); } catch (e) { setError(e); } finally { cancel.current = undefined; setPhase({ kind: "idle" }); } };
  const sendFolder = async (name: string, entries: Entry[]) => {
    setPhase({ kind: "zipping" });
    await send(await zipEntries(entries, { files: limits?.files ?? 20_000, bytes: (limits?.extracted_mb ?? 1024) * 1024 * 1024 }), `${name}.zip`);
  };
  const drop = (e: DragEvent) => {
    e.preventDefault(); setOver(false);
    if (phase.kind !== "idle") return;
    const read = fromDrop(e.dataTransfer);
    void run(async () => { setPhase({ kind: "zipping" }); const d = await read; await ("file" in d ? send(d.file, d.file.name) : sendFolder(d.folder, d.entries)); });
  };

  return (
    <div>
      <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
        className={cx("rounded-card border border-dashed px-6 py-12 text-center transition-colors", over ? "border-accent bg-accent/10" : "border-line-strong bg-panel")}>
        {phase.kind === "idle" ? (
          <>
            <p className="text-xl font-medium">Drop a project folder or file here</p>
            <p className="mt-1.5 text-soft">ZIP, APK or IPA up to {maxMb} MB</p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Button onClick={() => file.current?.click()}><UploadIcon className="size-4" aria-hidden />Choose file</Button>
              <Button kind="secondary" onClick={() => folder.current?.click()}><FolderUp className="size-4" aria-hidden />Choose folder</Button>
            </div>
          </>
        ) : (
          <div className="mx-auto max-w-md" role="status">
            <p className="mb-4 font-medium break-words">{phase.kind === "zipping" ? "Reading files" : phase.kind === "sending" ? `Uploading ${phase.name}, ${Math.round(phase.done * 100)}% of ${bytes(phase.size)}` : `Checking ${phase.name}`}</p>
            <Bar value={phase.kind === "sending" ? phase.done : null} label="Upload progress" />
            {phase.kind === "sending" && <Button kind="ghost" small className="mt-4" onClick={() => cancel.current?.()}>Cancel upload</Button>}
          </div>)}
      </div>
      <input ref={file} type="file" accept=".zip,.apk,.ipa" className="sr-only" tabIndex={-1} aria-label="Application file" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void run(() => send(f, f.name)); }} />
      <input ref={folder} type="file" multiple className="sr-only" tabIndex={-1} aria-label="Project folder" {...{ webkitdirectory: "" }}
        onChange={(e) => { const list = fromInput(e.target.files!); const name = list[0]?.path.split("/")[0] || "project"; e.target.value = ""; void run(() => sendFolder(name, list)); }} />
      <ErrorNote error={error} className="mt-4" />
    </div>
  );
}

export function Detected({ a }: { a: Artifact }) {
  const d = a.detection;
  const rows = [
    ["File", `${a.filename}, ${bytes(a.size)}`], ["Type", d.type], ["Technologies", d.technologies.join(", ") || "None recognised"], ["Files", d.file_count.toLocaleString("en-GB")],
    ...(d.kind === "source" ? [["Lockfiles", d.lockfiles.join(", ") || "None"], ["Pages to open", d.site_root === null ? "No built site found" : d.site_root || "Project root"], ["API specification", d.api_specs.join(", ") || "None"]] : []),
  ];
  return (
    <div className="rounded-card border border-line bg-card p-5 md:p-6">
      <dl className="grid grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">{rows.map(([k, v]) => <div key={k} className="min-w-0"><dt className="text-sm text-soft">{k}</dt><dd className="break-words">{v}</dd></div>)}</dl>
      {!!d.notes.length && <ul className="mt-5 space-y-1.5 border-t border-line pt-4 text-soft">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
    </div>
  );
}
