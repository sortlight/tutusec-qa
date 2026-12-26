import { useQueryClient } from "@tanstack/react-query";
import { Menu, X } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { NotFound } from "@/App";
import { Logo } from "@/components/brand";
import { Button, buttonClass, Code, cx, ErrorNote, Spinner } from "@/components/ui";
import { useConnection } from "@/lib/connection";
import { usePref, useTheme } from "@/lib/prefs";
import { useStatus } from "@/lib/queries";
import { ApplicationPage, Applications } from "./Applications";
import { AssessmentPage } from "./Assessment";
import { FindingPage, Vulnerabilities } from "./Findings";
import { Sidebar, TopBar } from "./Frame";
import { HistoryPage } from "./History";
import { NewAssessment } from "./NewAssessment";
import { Overview } from "./Overview";
import { QaResults, Reports } from "./Results";
import { Settings } from "./Settings";

export default function Workspace() {
  const { state } = useConnection();
  const cache = useQueryClient();
  useEffect(() => { if (state !== "ready") cache.clear(); }, [state, cache]); // nothing from one session may show in the next
  useEffect(() => { document.title = "Workspace | TutuSec QA"; return () => { document.title = "TutuSec QA"; }; }, []);
  if (state === "checking") return <div className="wrap"><Spinner label="Looking for your backend" /></div>;
  if (state === "disconnected") return <Gate><Connect /></Gate>;
  if (state === "signed-out") return <Gate><SignIn /></Gate>;
  return <Shell />;
}

const Gate = ({ children }: { children: ReactNode }) => (
  <div className="glow isolate min-h-dvh">
    <header className="border-b border-line"><div className="wrap flex h-[68px] items-center justify-between"><Link to="/" aria-label="TutuSec QA home" className="flex"><Logo /></Link><Link to="/#demo" className="text-soft hover:text-ink">Explore demo</Link></div></header>
    <main className="wrap py-12 md:py-20">{children}</main>
  </div>
);

export function Connect() {
  const { base, connect, reconnect } = useConnection();
  const [address, setAddress] = useState(base || "http://localhost:8080");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const go = async (fn: () => Promise<void>) => { setBusy(true); setError(null); try { await fn(); } catch (e) { setError(e); } finally { setBusy(false); } };
  return (
    <div className="grid grid-cols-1 gap-x-16 gap-y-12 lg:grid-cols-[1fr_1fr]">
      <div>
        <h1 className="text-[clamp(2rem,4vw,3rem)]">Connect a backend to start testing</h1>
        <p className="mt-4 max-w-[52ch] text-lg text-soft">No TutuSec QA backend is connected, so nothing can be scanned yet. Uploads and tests run on a backend that you host.</p>
        <form className="mt-9 max-w-md" onSubmit={(e: FormEvent) => { e.preventDefault(); void go(() => connect(address)); }}>
          <label className="mb-1.5 block font-medium" htmlFor="address">Backend address</label>
          <input id="address" className="field" value={address} onChange={(e) => setAddress(e.target.value)} inputMode="url" autoComplete="url" spellCheck={false} />
          <ErrorNote error={error} className="mt-4" />
          <div className="mt-5 flex flex-wrap gap-3"><Button type="submit" busy={busy}>Connect</Button><Button kind="ghost" disabled={busy} onClick={() => go(reconnect)}>Look again</Button></div>
        </form>
      </div>
      <div className="rounded-card border border-line bg-panel p-6 md:p-8">
        <h2 className="text-xl">No backend yet?</h2>
        <p className="mt-2 mb-5 text-soft">With Docker installed, run these commands in the project folder:</p>
        <Code label="Start commands">{"sh scripts/setup.sh\ndocker compose up -d --build"}</Code>
        <p className="mt-5 text-soft">Then open http://localhost:8080. To use this website with that backend, add this site's address to its settings first:</p>
        <div className="mt-4"><Code label="Origin setting">{`TUTUSEC_CORS_ORIGINS=${location.origin}`}</Code></div>
        <p className="mt-5 flex flex-wrap gap-x-6 gap-y-2"><Link to="/docs" className="text-link underline underline-offset-4">Read the setup guide</Link><Link to="/#demo" className="text-link underline underline-offset-4">Explore the demo instead</Link></p>
      </div>
    </div>
  );
}

export function SignIn() {
  const { login, expired, base } = useConnection();
  const [token, setToken] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  return (
    <div className="mx-auto max-w-md">
      <h1 className="text-4xl">Sign in</h1>
      <p className="mt-3 text-soft">{expired ? "Your session ended. Enter the access token to continue." : "Enter the access token for this backend."}</p>
      <form className="mt-8" onSubmit={async (e) => { e.preventDefault(); setBusy(true); setError(null); try { await login(token.trim()); } catch (x) { setError(x); setBusy(false); } }}>
        <label className="mb-1.5 block font-medium" htmlFor="token">Access token</label>
        <input id="token" className="field font-mono" type="password" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="current-password" autoFocus required aria-describedby="token-help" />
        <p id="token-help" className="mt-2 text-sm text-soft">The setup script printed it. It is stored as TUTUSEC_ACCESS_TOKEN in the backend's .env file.</p>
        <ErrorNote error={error} className="mt-4" />
        <Button type="submit" busy={busy} disabled={!token.trim()} className="mt-6 w-full">Sign in</Button>
      </form>
      <p className="mt-6 text-sm break-all text-soft">Backend: {base || location.origin}</p>
    </div>
  );
}

function Shell() {
  const [open, setOpen] = useState(false);
  const [side, setSide] = usePref("tutusec.sidebar", "full");
  const [theme, setTheme] = useTheme();
  const { pathname } = useLocation();
  const status = useStatus();
  useEffect(() => { window.scrollTo(0, 0); setOpen(false); }, [pathname]);
  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    addEventListener("keydown", esc);
    return () => removeEventListener("keydown", esc);
  }, [open]);
  const slim = side === "slim";
  return (
    <div className={cx("glow isolate lg:grid", slim ? "lg:grid-cols-[84px_minmax(0,1fr)]" : "lg:grid-cols-[244px_minmax(0,1fr)]")}>
      <a href="#content" className={cx(buttonClass("primary", true), "fixed top-2 left-2 z-50 -translate-y-20 focus:translate-y-0")}>Skip to content</a>
      <aside className="sticky top-0 hidden h-dvh border-r border-line bg-panel lg:block"><Sidebar slim={slim} onSlim={() => setSide(slim ? "full" : "slim")} /></aside>
      <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line bg-panel px-4 lg:hidden">
        <Link to="/app" aria-label="Workspace overview" className="flex"><Logo /></Link>
        <button className="-mr-2 grid size-11 place-items-center rounded-control" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)}><Menu /></button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="absolute inset-0 bg-black/70" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 right-0 w-72 max-w-[85vw] border-l border-line bg-panel"><button autoFocus className="absolute top-3 right-3 z-10 grid size-11 place-items-center" aria-label="Close menu" onClick={() => setOpen(false)}><X /></button><Sidebar onPick={() => setOpen(false)} /></div>
        </div>)}
      <main id="content" className="mx-auto w-full max-w-[1320px] min-w-0 px-4 py-4 md:px-6 md:py-5">
        <TopBar theme={theme} setTheme={setTheme} />
        {status.isError && <ErrorNote error={status.error} retry={() => status.refetch()} className="mb-8" />}
        {status.data && !status.data.worker_online && <ErrorNote error="The assessment worker is offline, so new assessments will wait until it starts. Run docker compose up -d worker." className="mb-8" />}
        <Routes>
          <Route index element={<Overview />} />
          <Route path="applications" element={<Applications />} />
          <Route path="applications/:id" element={<ApplicationPage />} />
          <Route path="new" element={<NewAssessment />} />
          <Route path="assessments" element={<HistoryPage />} />
          <Route path="assessments/:id" element={<AssessmentPage />} />
          <Route path="vulnerabilities" element={<Vulnerabilities />} />
          <Route path="vulnerabilities/:id" element={<FindingPage />} />
          <Route path="qa" element={<QaResults />} />
          <Route path="reports" element={<Reports />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </div>
  );
}
