import { Check, Copy } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Tabs } from "@/components/data";
import { useConnection } from "@/lib/connection";

/** One command with a copy button. The text can be selected by hand if the browser blocks copying. */
export function Command({ children }: { children: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const copy = async () => {
    try { await navigator.clipboard.writeText(children); setState("copied"); } catch { setState("failed"); }
    setTimeout(() => setState("idle"), 2500);
  };
  return (
    <div className="flex items-start gap-2 rounded-control border border-line bg-night py-1.5 pr-1.5 pl-4">
      <code className="min-w-0 flex-1 py-2 font-mono text-[13px] leading-relaxed break-words [font-variant-ligatures:none]">{children}</code>
      <button type="button" onClick={copy} aria-label={`Copy: ${children}`} className="flex min-h-10 shrink-0 items-center gap-2 rounded-[8px] px-3 text-sm text-soft hover:bg-raise hover:text-ink">
        {state === "copied" ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}<span aria-live="polite">{state === "copied" ? "Copied" : state === "failed" ? "Select to copy" : "Copy"}</span>
      </button>
    </div>
  );
}

const Step = ({ n, title, children }: { n: number; title: string; children: ReactNode }) => (
  <li className="grid grid-cols-[2.4rem_minmax(0,1fr)] py-6 first:pt-0 last:pb-0">
    <span className="text-2xl leading-tight text-link" aria-hidden>{n}</span>
    <div><h3 className="text-lg">{title}</h3><div className="mt-2 space-y-3 text-soft">{children}</div></div>
  </li>
);
const START = "docker compose up -d --build";
const link = "text-link underline underline-offset-4";
const Out = ({ href, children }: { href: string; children: ReactNode }) => <a className={link} href={href} target="_blank" rel="noopener noreferrer">{children}</a>;

/** How to install the backend. The repository address comes from config.json, like the footer link. */
export function SetupSteps() {
  const repo = useConnection().config.githubUrl.replace(/\/+$|\.git$/g, "");
  const folder = repo.split("/").pop();
  const [system, setSystem] = useState(() => (/Windows/i.test(navigator.userAgent) ? "windows" : "unix"));
  return (
    <div>
      <div className="w-fit"><Tabs label="Your computer" value={system} options={[["windows", "Windows"], ["unix", "Mac and Linux"]]} onChange={setSystem} /></div>
      <ol className="mt-6 divide-y divide-line">
        <Step n={1} title="Install the tools">
          <p>Install <Out href="https://docs.docker.com/get-started/get-docker/">Docker</Out>{repo && <> and <Out href="https://git-scm.com/downloads">Git</Out></>}, then start Docker. Both are free for personal use. You need 8 GB of memory for Docker and about 15 GB of free disk space.</p>
        </Step>
        <Step n={2} title="Get the project">
          {repo ? (
            <>
              <p>Open {system === "windows" ? "PowerShell" : "a terminal"} and run:</p>
              <Command>{`git clone ${repo}.git`}</Command>
              <Command>{`cd ${folder}`}</Command>
              <p>Without Git, <a className={link} href={`${repo}/archive/refs/heads/main.zip`}>download the ZIP</a>, extract it and open {system === "windows" ? "PowerShell" : "a terminal"} in the extracted folder.</p>
            </>
          ) : <p>Extract the project archive and open {system === "windows" ? "PowerShell" : "a terminal"} in its folder.</p>}
        </Step>
        <Step n={3} title="Create your settings and start">
          <Command>{system === "windows" ? "powershell -ExecutionPolicy Bypass -File scripts/setup.ps1" : "sh scripts/setup.sh"}</Command>
          <p>This prints your access token. Keep it, because you sign in with it.</p>
          <Command>{START}</Command>
          <p>The first start downloads several gigabytes and can take a while.</p>
        </Step>
        <Step n={4} title="Open it and sign in">
          <p>Go to <a className={link} href="http://localhost:8080">http://localhost:8080</a> and enter the access token.</p>
        </Step>
      </ol>
      <section className="mt-8 rounded-card border border-line bg-card p-5" aria-labelledby="update-heading">
        <h3 id="update-heading" className="text-lg">Already installed?</h3>
        <p className="mt-2 mb-3 text-soft">To update, run these in the project folder. Your settings and results are kept.</p>
        <div className="space-y-3"><Command>git pull</Command><Command>{START}</Command></div>
      </section>
    </div>
  );
}
