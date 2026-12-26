import { useEffect, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Code } from "@/components/ui";
import { SiteFooter, SiteHeader } from "./Landing";

function Article({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => { window.scrollTo(0, 0); }, []);
  return (
    <><SiteHeader />
      <main className="wrap py-14 md:py-20"><h1 className="text-[clamp(2.2rem,4.5vw,3.4rem)]">{title}</h1>
        <div className="mt-10 max-w-[70ch] space-y-4 text-[16px] leading-relaxed [&_a]:text-link [&_a]:underline [&_a]:underline-offset-4 [&_h2]:mt-12 [&_h2]:text-2xl [&_li]:mt-1.5 [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5">{children}</div>
      </main><SiteFooter /></>
  );
}

export const Docs = () => (
  <Article title="Documentation">
    <p>This website is the interface. Testing runs on a separate backend that you host, either on your own computer or on a server. The full guide is in README.md in the project archive.</p>
    <h2>Start the backend on your computer</h2>
    <p>You need Docker Desktop, or Docker Engine with Compose, and about 15 GB of free disk space. In the project folder, run:</p>
    <Code label="macOS and Linux commands">{"sh scripts/setup.sh\ndocker compose up -d --build"}</Code>
    <p>On Windows, use PowerShell:</p>
    <Code label="Windows commands">{"powershell -ExecutionPolicy Bypass -File scripts/setup.ps1\ndocker compose up -d --build"}</Code>
    <p>The setup script prints an access token. Open <strong>http://localhost:8080</strong> and sign in with it.</p>
    <h2>Use this website with your backend</h2>
    <ol><li>Add this site's address to <code>TUTUSEC_CORS_ORIGINS</code> in the backend's <code>.env</code> file, then run <code>docker compose up -d</code>.</li><li>Open the <Link to="/app">workspace</Link>, enter the backend address and choose Connect.</li><li>Your browser may ask for permission to reach a device on your local network. Allow it if the backend is on your computer.</li></ol>
    <h2>Prepare an upload</h2>
    <ul><li>Upload a project folder or a ZIP. Dependencies and version-control folders are ignored.</li><li>Include your lockfile, such as package-lock.json, to check dependencies.</li><li>Include your built site, such as dist, to test pages in a browser. The platform never runs your install or build scripts.</li><li>Include an OpenAPI file to test an API.</li></ul>
    <h2>Test a live site</h2>
    <p>Add the address on the application's page and place the verification file on the site. This proves that you control it. Only that exact host and port can be reached during a test. Attack-style requests stay off until you allow them.</p>
    <h2>Read the results</h2>
    <ul><li><strong>Confirmed</strong> means a tool directly observed the problem.</li><li><strong>Potential</strong> means a risky pattern was matched and a person should check it.</li><li><strong>Unverified</strong> means the tool reported it with low confidence.</li><li>No findings means nothing was detected within the tests that ran. It does not mean the application is free of vulnerabilities.</li></ul>
  </Article>
);

export const Privacy = () => (
  <Article title="Security and privacy notice">
    <h2>Where your files go</h2>
    <p>Uploads go only to the backend you connect. This website has no server of its own, sets no tracking cookies and uses no analytics. Files are stored on the backend until you delete the application they belong to.</p>
    <h2>How uploads are handled</h2>
    <ul><li>Uploaded files are treated as untrusted. Source code is read by scanners and never installed, built or run on the server.</li><li>Pages from an uploaded site open in a browser inside an isolated container with no internet access.</li><li>The working copy is deleted as soon as an assessment ends.</li><li>Values that look like passwords or keys are masked before evidence is stored.</li></ul>
    <h2>What leaves the backend</h2>
    <ul><li>Dependency analysis sends package names and versions to osv.dev, unless the operator turns on the local database.</li><li>If the operator turns on the AI analyst, the finding you ask about is sent to Anthropic or OpenAI with its masked evidence. Nothing is sent until you press the button.</li><li>Tests of a live site send requests to that site only.</li></ul>
    <h2>Test only what you may test</h2>
    <p>Testing a system without permission may be a crime. Test only applications that you own or have written permission to test.</p>
    <h2>Limits</h2>
    <p>Automated assessments do not replace a comprehensive manual penetration test, and no result here is a guarantee of security.</p>
  </Article>
);
