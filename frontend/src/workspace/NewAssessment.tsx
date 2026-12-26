import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Checkbox, RadioGroup } from "radix-ui";
import { Check } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Button, cx, ErrorNote, PageHead, Switch } from "@/components/ui";
import { api } from "@/lib/api";
import { CATEGORY, dateTime } from "@/lib/format";
import { useApplication, useApplications, useStatus } from "@/lib/queries";
import type { Application, Assessment, Category } from "@/lib/types";
import { Field } from "./shared";
import { Detected, Dropzone } from "./Upload";

const LIVE: Category[] = ["security", "functional", "accessibility"];
const ORDER = Object.keys(CATEGORY) as Category[];
const LOGIN = { path: "/login", username: "", password: "", user_selector: "input[type=email]", password_selector: "input[type=password]", submit_selector: "button[type=submit]", success_text: "" };

const Step = ({ n, title, children }: { n: number; title: string; children: ReactNode }) => (
  <section className="grid grid-cols-1 gap-x-8 gap-y-4 border-t border-line py-8 md:grid-cols-[210px_minmax(0,1fr)]"><h2 className="text-lg"><span className="mr-2.5 text-link">{n}</span>{title}</h2><div className="min-w-0">{children}</div></section>
);
const Option = ({ title, children, checked, onChange, disabled }: { title: string; children: ReactNode; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) => (
  <div className="flex items-start justify-between gap-6 py-4"><div><p className={cx("font-medium", disabled && "text-soft")}>{title}</p><div className="mt-0.5 max-w-[60ch] text-sm text-soft">{children}</div></div><Switch checked={checked} onChange={onChange} disabled={disabled} label={title} /></div>
);

export function NewAssessment() {
  const [params, setParams] = useSearchParams();
  const appId = params.get("app") ?? "";
  const navigate = useNavigate();
  const cache = useQueryClient();
  const apps = useApplications();
  const app = useApplication(appId || undefined);
  const status = useStatus().data;
  const [name, setName] = useState("");
  const [replace, setReplace] = useState(false);
  const [picked, setPicked] = useState<Category[] | null>(null);
  const [against, setAgainst] = useState<"upload" | "target">("upload");
  const [active, setActive] = useState(false);
  const [interactive, setInteractive] = useState(false);
  const [writes, setWrites] = useState(false);
  const [pages, setPages] = useState(6);
  const [spec, setSpec] = useState("");
  const [useLogin, setUseLogin] = useState(false);
  const [login, setLogin] = useState(LOGIN);
  const [auth, setAuth] = useState("");

  const a = app.data;
  const wantedArt = params.get("upload");
  const art = a && (a.artifacts.find((x) => x.id === wantedArt) ?? (wantedArt === "none" ? undefined : a.artifacts[0]));
  const target = a?.target?.verified ? a.target : null;
  const canTarget = !!target && (!art || art.kind === "source");
  const remote = canTarget && (against === "target" || !art);
  const canPages = art?.detection.site_root != null;
  const available = useMemo(() => {
    const set = new Set<Category>(art?.detection.categories ?? []);
    if (canTarget) LIVE.forEach((c) => set.add(c));
    return ORDER.filter((c) => set.has(c));
  }, [art, canTarget]);
  const chosen = (picked ?? available).filter((c) => available.includes(c));
  useEffect(() => { setPicked(null); setSpec(""); setAgainst("upload"); setActive(false); setInteractive(false); setWrites(false); }, [appId, art?.id]);

  const kind = art?.kind ?? "source";
  const tools = (c: Category) => (status?.engines ?? []).filter((e) => e.categories.includes(c) && e.kinds.includes(kind));
  const has = (c: Category) => chosen.includes(c);
  const showPages = has("functional") || has("accessibility") || has("security");
  const opensPages = kind === "source" && showPages && (remote || canPages);
  const mayProbe = !remote || !!target?.active_allowed;

  const start = useMutation({
    mutationFn: () => api.post<Assessment>("/assessments", {
      application_id: appId, artifact_id: art?.id ?? null, categories: chosen,
      config: {
        test_against: remote ? "target" : "upload", active_scan: opensPages && has("security") && mayProbe && active, interactive: remote && has("functional") && mayProbe && interactive,
        api_writes: has("api") && !!target?.active_allowed && writes, api_spec: has("api") && spec ? spec : null, max_pages: pages,
      },
      login: useLogin && opensPages && has("functional") ? login : null, api_auth_header: has("api") && canTarget && auth ? auth : null,
    }),
    onSuccess: (x) => { void cache.invalidateQueries(); navigate(`/app/assessments/${x.id}`); },
  });
  const prepare = async (suggested: string) => appId || (await api.post<Application>("/applications", { name: (name.trim() || suggested).slice(0, 120) })).id;
  const set = (k: keyof typeof LOGIN) => (e: { target: { value: string } }) => setLogin({ ...login, [k]: e.target.value });

  return (
    <form onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
      <PageHead title="New assessment">Upload your application, choose the tests, then start.</PageHead>
      <Step n={1} title="Application">
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          <Field label="Application">
            <select className="field" value={appId} onChange={(e) => { setReplace(false); setParams(e.target.value ? { app: e.target.value } : {}); }}>
              <option value="">New application</option>
              {apps.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </Field>
          {!appId && <Field label="Name" hint="Leave blank to use the file name."><input className="field" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} /></Field>}
        </div>
        <ErrorNote error={apps.error ?? app.error} className="mt-4" />
      </Step>
      <Step n={2} title="Upload">
        {art && !replace ? (
          <>
            <Detected a={art} />
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button kind="secondary" small onClick={() => setReplace(true)}>Upload a new version</Button>
              {a!.artifacts.length > 1 && <label className="flex min-w-0 items-center gap-2 text-sm"><span className="shrink-0 text-soft">Or test</span><select className="field min-w-0" value={art.id} onChange={(e) => setParams({ app: appId, upload: e.target.value })}>{a!.artifacts.map((x) => <option key={x.id} value={x.id}>{x.filename}, {dateTime(x.created_at)}</option>)}</select></label>}
            </div>
          </>
        ) : (
          <>
            <Dropzone prepare={prepare} onDone={(x, id) => { void cache.invalidateQueries({ queryKey: ["applications"] }); setReplace(false); setParams({ app: id, upload: x.id }); }} />
            <p className="mt-4 max-w-[70ch] text-sm text-soft">Include your lockfile to check dependencies, and your built site (such as dist) to test pages in a browser. Uploaded code is never installed or built.</p>
            {art && <Button kind="ghost" small className="mt-3" onClick={() => setReplace(false)}>Keep the current upload</Button>}
          </>)}
      </Step>
      {!!available.length && (
        <>
          <Step n={3} title="Tests">
            <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-card">
              {available.map((c) => {
                const t = tools(c), missing = t.filter((e) => !e.available || !e.enabled);
                return (
                  <li key={c}><label className="flex cursor-pointer items-start gap-4 px-5 py-4 hover:bg-raise">
                    <Checkbox.Root checked={has(c)} onCheckedChange={(v) => setPicked(v ? [...chosen, c] : chosen.filter((x) => x !== c))} aria-label={CATEGORY[c][0]} className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-[5px] border border-line-strong data-[state=checked]:border-accent data-[state=checked]:bg-accent"><Checkbox.Indicator><Check className="size-4 text-white" strokeWidth={3} /></Checkbox.Indicator></Checkbox.Root>
                    <span><span className="block font-medium">{CATEGORY[c][0]}</span><span className="block text-soft">{CATEGORY[c][1]}</span><span className="mt-1 block text-sm text-soft">Runs {t.map((e) => e.name).join(", ")}</span>
                      {missing.map((e) => <span key={e.id} className="mt-1 block text-sm text-medium">{e.name} is {e.enabled ? "not available" : "turned off"}, so it will not run.</span>)}</span>
                  </label></li>);
              })}
            </ul>
            {available.some((c) => tools(c).some((e) => !e.available || !e.enabled)) && <p className="mt-3 text-sm text-soft">See <Link className="text-link underline underline-offset-4" to="/app/settings">Settings</Link> for how to turn on a missing tool.</p>}
            {!canTarget && art?.kind === "source" && !canPages && <p className="mt-3 max-w-[70ch] text-sm text-soft">To test pages in a browser, include your built site or <Link className="text-link underline underline-offset-4" to={`/app/applications/${appId}`}>add a live address</Link>.</p>}
          </Step>
          {(opensPages || has("api") || canTarget) && (
            <Step n={4} title="Options">
              {canTarget && art && showPages && (
                <RadioGroup.Root value={against} onValueChange={(v) => setAgainst(v as "upload" | "target")} aria-label="Which pages to test" className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {([["upload", "Pages in the upload", canPages ? "Opened in an isolated container" : "This upload has no built site"], ["target", "Live address", target!.url]] as const).map(([v, t, d]) => (
                    <RadioGroup.Item key={v} value={v} className="rounded-control border border-line-strong px-4 py-3 text-left data-[state=checked]:border-accent data-[state=checked]:bg-accent/10"><span className="block font-medium">{t}</span><span className="block text-sm break-all text-soft">{d}</span></RadioGroup.Item>))}
                </RadioGroup.Root>)}
              {remote && !target!.active_allowed && <p className="mb-2 rounded-control bg-raise px-4 py-3 text-sm">Only viewing requests will be sent to this address. To use the options below, allow active testing on the <Link className="underline underline-offset-4" to={`/app/applications/${appId}`}>application page</Link>.</p>}
              <div className="divide-y divide-line">
                {opensPages && has("security") && <Option title="Send attack-style requests" checked={active && mayProbe} disabled={!mayProbe} onChange={setActive}>ZAP tries harmless versions of common attacks, such as script injection. {remote ? "This can add test data to the site." : "They stay inside the isolated copy."}</Option>}
                {remote && has("functional") && <Option title="Press buttons and submit forms" checked={interactive && mayProbe} disabled={!mayProbe} onChange={setInteractive}>Finds buttons that do nothing and forms that fail. This can create or change data on the site.</Option>}
                {opensPages && (has("functional") || has("accessibility")) && <div className="py-4"><Field label="Pages to open" hint="Between 1 and 25. More pages take longer."><input type="number" min={1} max={25} required className="field max-w-28" value={pages} onChange={(e) => setPages(Number(e.target.value))} /></Field></div>}
                {has("api") && (art?.detection.api_specs.length ?? 0) > 1 && <div className="py-4"><Field label="API specification"><select className="field" value={spec} onChange={(e) => setSpec(e.target.value)}><option value="">First one found</option>{art!.detection.api_specs.map((s) => <option key={s}>{s}</option>)}</select></Field></div>}
                {has("api") && canTarget && <div className="py-4"><Field label="API sign-in header" hint="Optional value for the Authorization header, such as Bearer followed by a test account's token. It is deleted when the assessment ends."><input className="field font-mono" type="password" autoComplete="off" value={auth} onChange={(e) => setAuth(e.target.value)} /></Field></div>}
                {has("api") && canTarget && <Option title="Allow requests that change data" checked={writes && !!target!.active_allowed} disabled={!target!.active_allowed} onChange={setWrites}>Schemathesis also calls POST, PUT, PATCH and DELETE operations. Use a test environment.</Option>}
                {has("api") && !canTarget && <p className="py-4 text-sm text-soft">Your API file will be reviewed. To test the running API as well, <Link className="text-link underline underline-offset-4" to={`/app/applications/${appId}`}>add its live address</Link>.</p>}
                {opensPages && has("functional") && (
                  <div>
                    <Option title="Test a sign-in form" checked={useLogin} onChange={setUseLogin}>Signs in with an account you provide, then checks for text you expect to see. Use a test account.</Option>
                    {useLogin && (
                      <div className="grid grid-cols-1 gap-4 pb-5 sm:grid-cols-2">
                        <Field label="Sign-in page path"><input className="field" required value={login.path} onChange={set("path")} /></Field>
                        <Field label="Text shown after sign-in"><input className="field" required value={login.success_text} onChange={set("success_text")} placeholder="Welcome back" /></Field>
                        <Field label="Username"><input className="field" required autoComplete="off" value={login.username} onChange={set("username")} /></Field>
                        <Field label="Password"><input className="field" required type="password" autoComplete="new-password" value={login.password} onChange={set("password")} /></Field>
                        <Field label="Username field" hint="CSS selector, which identifies the field on the page"><input className="field font-mono text-sm" required value={login.user_selector} onChange={set("user_selector")} /></Field>
                        <Field label="Password field" hint="CSS selector"><input className="field font-mono text-sm" required value={login.password_selector} onChange={set("password_selector")} /></Field>
                        <Field label="Sign-in button" hint="CSS selector"><input className="field font-mono text-sm" required value={login.submit_selector} onChange={set("submit_selector")} /></Field>
                      </div>)}
                  </div>)}
              </div>
            </Step>)}
        </>)}
      {art && !available.length && <ErrorNote error="No test applies to this upload" />}
      <div className="border-t border-line pt-7">
        <ErrorNote error={start.error} className="mb-5" />
        <div className="flex flex-wrap items-center gap-4"><Button type="submit" busy={start.isPending} disabled={!chosen.length || !a}>Start assessment</Button>{!chosen.length && <span className="text-soft">{available.length ? "Select at least one test" : "Upload an application first"}</span>}</div>
      </div>
    </form>
  );
}
