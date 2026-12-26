import { Menu, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { Logo } from "@/components/brand";
import { FindingStrip, SeverityLabel } from "@/components/severity";
import { buttonClass, cx } from "@/components/ui";
import sample from "@/demo/sample.json";
import { plural, total } from "@/lib/format";
import type { Counts, Severity } from "@/lib/types";
import { useConnection } from "@/lib/connection";
import { Demo } from "./Demo";

const NAV = [["Home", "/#top"], ["Features", "/#features"], ["How it works", "/#how"], ["Demo", "/#demo"]] as const;

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-night">
      <div className="wrap flex h-[68px] items-center justify-between gap-6">
        <Link to="/#top" aria-label="TutuSec QA home" className="flex"><Logo /></Link>
        <nav aria-label="Main" className="hidden items-center gap-8 md:flex">
          {NAV.map(([t, to]) => <Link key={t} to={to} className="text-soft transition-colors hover:text-ink">{t}</Link>)}
          <Link to="/app" className={buttonClass("primary", true)}>Start testing</Link>
        </nav>
        <button className="grid size-11 place-items-center rounded-control md:hidden" aria-expanded={open} aria-controls="site-menu" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
      </div>
      {open && (
        <nav id="site-menu" aria-label="Main" className="wrap flex flex-col gap-1 border-t border-line py-4 md:hidden" onClick={() => setOpen(false)}>
          {NAV.map(([t, to]) => <Link key={t} to={to} className="py-2.5 text-lg">{t}</Link>)}
          <Link to="/app" className={cx(buttonClass(), "mt-2")}>Start testing</Link>
        </nav>)}
    </header>
  );
}

const Feature = ({ title, children, className, art }: { title: string; children: ReactNode; className?: string; art?: ReactNode }) => (
  <article className={cx("flex min-w-0 flex-col rounded-card p-6 md:p-7", className ?? "border border-line bg-card")}>
    <h3 className="text-[1.3rem]">{title}</h3>
    <p className="mt-2 max-w-[46ch] opacity-75">{children}</p>
    {art && <div className="mt-auto pt-7">{art}</div>}
  </article>
);
const Mono = ({ children, className }: { children: ReactNode; className?: string }) => <div aria-hidden className={cx("overflow-hidden rounded-control bg-night/80 p-4 font-mono text-[12.5px] leading-6 whitespace-pre text-ink/85", className)}>{children}</div>;

const STEPS = [
  ["Upload your application", "Drop in a project folder, a ZIP, or an Android or iOS package."],
  ["Identify the application type", "The platform reads the files and names the frameworks it finds."],
  ["Select assessment categories", "Only tests that fit your upload are offered."],
  ["Run automated testing", "Each tool reports its own progress. One that fails never hides behind the others."],
  ["Review findings and fixes", "See the evidence, fix the code, then retest to verify."],
];
const FORMATS = [
  ["ZIP", "Web and source code projects", "React, Next.js, Vue, plain HTML, Node.js, Python, PHP and more. Include your built site to test pages in a browser, and an OpenAPI file to test an API."],
  ["APK", "Android applications", "Static analysis of the manifest, certificate, code and libraries. Needs the MobSF container."],
  ["IPA", "iOS applications", "Static analysis with MobSF. Encrypted App Store packages give limited results, so upload a development or ad hoc build."],
];

export function Landing() {
  const { hash } = useLocation();
  useEffect(() => {
    if (!hash) return;
    const go = () => document.querySelector(hash)?.scrollIntoView();
    go();
    // Fonts that arrive during the scroll change the page height, so aim again unless the visitor has taken over.
    const stop = new AbortController();
    for (const e of ["wheel", "touchmove", "keydown", "pointerdown"]) addEventListener(e, () => stop.abort(), { passive: true, signal: stop.signal });
    void document.fonts?.ready.then(() => { if (!stop.signal.aborted) go(); });
    return () => stop.abort();
  }, [hash]);
  return (
    <div id="top" className="isolate">
      <SiteHeader />
      <main>
        <section className="glow wrap grid grid-cols-1 items-center gap-x-14 gap-y-12 pt-14 pb-20 md:pt-20 lg:min-h-[calc(100dvh-68px)] lg:grid-cols-[1fr_1.08fr] lg:py-14">
          <div>
            <h1 className="text-[clamp(2.7rem,5.6vw,4.7rem)] leading-[1.01] font-[540] tracking-[-0.038em]">Build better.<br />Test deeper.<br /><span className="text-link">Ship safer.</span></h1>
            <p className="mt-7 max-w-[50ch] text-lg leading-relaxed text-soft">Test your web and mobile applications for security vulnerabilities, functional defects and quality issues. Get clear findings and actionable recommendations before deployment.</p>
            <div className="mt-9 flex flex-wrap gap-3"><Link to="/app" className={buttonClass()}>Start testing</Link><Link to="/#demo" className={buttonClass("secondary")}>Explore demo</Link></div>
          </div>
          <HeroPreview />
        </section>

        <section id="features" className="border-t border-line bg-panel/80 py-20 md:py-28">
          <div className="wrap">
            <h2 className="max-w-[20ch] text-[clamp(2rem,4vw,3.1rem)]">Ten kinds of checks, from established tools</h2>
            <p className="mt-4 max-w-[60ch] text-lg text-soft">TutuSec QA runs recognised open-source scanners, then brings their results into one list you can work through.</p>
            <div className="mt-12 grid grid-cols-1 gap-4 md:grid-cols-6">
              <Feature className="border border-line-strong bg-raise md:col-span-4" title="Web application security testing" art={<Mono>{"GET /search?q=<test>\n200 OK\n\n"}<span className="text-link">{"Results for <test>   input returned without escaping"}</span></Mono>}>OWASP ZAP browses your site and inspects each response. Attack-style requests are sent only when you allow them for a site you own.</Feature>
              <Feature className="bg-accent text-white md:col-span-2 [&_p]:opacity-100" title="AI-assisted vulnerability analysis">Claude or OpenAI explains what a scanner found, in plain language. It works only from the evidence and says what it cannot confirm.</Feature>
              <Feature className="border border-line bg-card md:col-span-3" title="Source code analysis" art={<Mono>{"41  const ref = req.query.ref;\n"}<span className="-mx-4 block bg-critical/20 px-4">{"42  db.query(\"… WHERE ref = '\" + ref)"}</span></Mono>}>Semgrep reads your code for injection, unsafe rendering, hard-coded secrets and weak cryptography.</Feature>
              <Feature className="border border-line bg-card md:col-span-3" title="Dependency vulnerability detection" art={<Mono>{"lodash    4.17.15  →  4.18.1\nexpress   4.17.1   →  4.20.0\nreact     18.2.0      no known issues"}</Mono>}>OSV-Scanner compares your exact package versions with published vulnerabilities and names the version that fixes each one.</Feature>
              <Feature className="border border-line bg-card md:col-span-2" title="Mobile application security testing">MobSF unpacks Android and iOS packages and checks permissions, certificates and exposed components.</Feature>
              <Feature className="border border-line bg-card md:col-span-2" title="API security testing">Schemathesis generates requests from your OpenAPI file and finds server errors and missing sign-in checks.</Feature>
              <Feature className="border border-line bg-card md:col-span-2" title="Functional quality assurance">Playwright opens your pages, follows links, tries forms and presses buttons, including the ones that do nothing.</Feature>
              <Feature className="border border-line bg-card md:col-span-2" title="Configuration security checks">Finds exposed keys, open Supabase and Firebase rules, and unsafe container settings.</Feature>
              <Feature className="border border-line bg-card md:col-span-2" title="Security remediation guidance">Every finding has a recommended fix and a reference. Your source code is never changed.</Feature>
              <Feature className="border border-line bg-card md:col-span-2" title="Assessment reporting">Download a PDF with evidence, fixes, retest results and a clear list of what was not tested.</Feature>
            </div>
          </div>
        </section>

        <section id="how" className="py-20 md:py-28">
          <div className="wrap grid grid-cols-1 gap-12 lg:grid-cols-[1fr_1.5fr]">
            <div className="lg:sticky lg:top-32 lg:self-start"><h2 className="text-[clamp(2rem,4vw,3.1rem)]">How it works</h2><p className="mt-4 max-w-[36ch] text-lg text-soft">From upload to a verified fix in five steps.</p></div>
            <ol className="border-t border-line">
              {STEPS.map(([t, d], i) => (
                <li key={t} className="grid grid-cols-[3.2rem_1fr] border-b border-line py-7 md:grid-cols-[6rem_1fr]">
                  <span className="text-3xl leading-none text-link md:text-[2.6rem]" aria-hidden>{i + 1}</span>
                  <div><h3 className="text-xl md:text-2xl">{t}</h3><p className="mt-1.5 max-w-[52ch] text-soft">{d}</p></div>
                </li>))}
            </ol>
          </div>
        </section>

        <section id="formats" className="border-y border-line bg-panel/80 py-20 md:py-24">
          <div className="wrap">
            <h2 className="text-[clamp(2rem,4vw,3.1rem)]">Supported formats</h2>
            <div className="mt-10 grid grid-cols-1 gap-x-12 gap-y-10 md:grid-cols-3">
              {FORMATS.map(([ext, t, d]) => <div key={ext} className="border-t-2 border-ink/80 pt-5"><p className="text-5xl font-medium tracking-tight">{ext}</p><h3 className="mt-4 text-lg">{t}</h3><p className="mt-2 text-ink/75">{d}</p></div>)}
            </div>
          </div>
        </section>

        <section className="py-16 md:py-20">
          <div className="wrap">
            <div className="demo-fit">
            <h2 className="text-[clamp(2rem,4vw,3.1rem)]">See it work</h2>
            <p className="mt-3 mb-7 max-w-[70ch] text-lg text-soft">Attach an application, choose the tests, then read the findings and download the report.</p>
            <Demo />
            </div>
          </div>
        </section>

        <section className="border-t border-line py-20 md:py-24">
          <div className="wrap flex flex-wrap items-end justify-between gap-8">
            <h2 className="max-w-[18ch] text-[clamp(2rem,4vw,3.1rem)]">Test your next release before your users do</h2>
            <Link to="/app" className={buttonClass()}>Start testing</Link>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}

/** Figures and findings come from sample.json, which scripts/record-demo.mjs writes from a real assessment. */
function HeroPreview() {
  const counts = sample.counts as Counts;
  return (
    <figure className="min-w-0">
      <div className="overflow-hidden rounded-[22px] border border-line-strong bg-panel shadow-[0_30px_90px_-40px_rgb(229_37_15/0.55)]">
        <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-4 md:px-7"><div className="min-w-0"><p className="truncate text-lg font-medium">{sample.name}</p><p className="truncate text-sm text-soft">{sample.file}</p></div><span className="rounded-full bg-raise px-3 py-1 text-sm whitespace-nowrap">{plural(sample.tools, "tool")} ran</span></div>
        <div className="px-5 py-7 md:px-7">
          <p className="mb-5 text-soft">{plural(total(counts), "finding")}</p>
          <FindingStrip counts={counts} height={84} />
        </div>
        <ul className="divide-y divide-line border-t border-line">
          {sample.findings.map((f) => (
            <li key={f.title + f.where} className="flex items-center gap-4 px-5 py-3.5 md:px-7"><span className="min-w-0 flex-1"><span className="block truncate">{f.title}</span><span className="block truncate text-sm text-soft">{f.where}</span></span><SeverityLabel severity={f.severity as Severity} className="hidden sm:inline-flex" /></li>))}
        </ul>
        <div className="flex items-center justify-between gap-4 border-t border-line bg-card px-5 py-3.5 text-sm text-soft md:px-7"><span>Quality checks</span><span>{sample.qa.failed} failed, {sample.qa.passed} passed</span></div>
      </div>
      <figcaption className="mt-3 text-sm text-soft">Results for the sample project included with TutuSec QA</figcaption>
    </figure>
  );
}

const SOCIAL = [
  ["LinkedIn", "https://www.linkedin.com/in/ganiyusortput/", "M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 0 1-2.063-2.065 2.064 2.064 0 1 1 2.063 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"],
  ["GitHub", "https://github.com/sortlight", "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"],
  ["X", "https://x.com/sortsec", "M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z"],
] as const;

export function SiteFooter() {
  const { config } = useConnection();
  const link = "text-soft transition-colors hover:text-ink";
  return (
    <footer className="border-t border-line bg-panel pt-14 pb-8">
      <div className="wrap">
        <div className="grid grid-cols-1 gap-10 sm:grid-cols-3 lg:grid-cols-[1.6fr_1fr_1fr_1fr]">
          <div className="sm:col-span-3 lg:col-span-1"><Logo /><p className="mt-4 max-w-[44ch] text-soft">TutuSec QA is a personal tool and portfolio project that makes application testing easier to run and understand. Automated results do not replace a manual penetration test.</p></div>
          <nav aria-label="Testing capabilities"><h2 className="font-medium">Testing capabilities</h2><ul className="mt-3 space-y-2"><li><Link className={link} to="/#features">Security testing</Link></li><li><Link className={link} to="/#features">Quality assurance</Link></li><li><Link className={link} to="/#formats">Supported formats</Link></li></ul></nav>
          <div><h2 className="font-medium">Supported technologies</h2><ul className="mt-3 space-y-2 text-soft"><li>React, Next.js, Vue</li><li>Node.js, Python, PHP, Go, Java</li><li>Android and iOS packages</li></ul></div>
          <nav aria-label="Resources"><h2 className="font-medium">Resources</h2><ul className="mt-3 space-y-2">
            <li><Link className={link} to="/docs">Documentation</Link></li>
            <li>{config.githubUrl ? <a className={link} href={config.githubUrl} target="_blank" rel="noopener noreferrer">Source code</a> : <span className="text-soft">Source code (not published yet)</span>}</li>
            <li><Link className={link} to="/privacy">Security and privacy notice</Link></li></ul></nav>
        </div>
        <div className="mt-12 flex flex-col gap-4 border-t border-line pt-6 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-soft">Built by Kolawole Ogundana</p>
          <nav aria-label="Social media"><ul className="-mx-2 flex flex-wrap gap-x-2">
            {SOCIAL.map(([name, url, path]) => (
              <li key={name}><a href={url} target="_blank" rel="noopener noreferrer" aria-label={`Kolawole Ogundana on ${name}, opens in a new tab`} className={cx(link, "flex min-h-11 items-center gap-2.5 rounded-control px-2 text-sm")}>
                <svg viewBox="0 0 24 24" className="size-[18px]" fill="currentColor" aria-hidden><path d={path} /></svg>{name}</a></li>))}
          </ul></nav>
        </div>
      </div>
    </footer>
  );
}
