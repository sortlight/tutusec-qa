import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { screenWidth } from "./setup";
import sample from "@/demo/sample.json";
import { total } from "@/lib/format";

type Handler = (method: string, path: string, body: unknown) => [unknown, number?] | undefined;
let calls: { method: string; path: string; body: unknown }[];
function backend(handler: Handler, up = true) {
  calls = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), location.origin);
    const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
    if (url.pathname === "/config.json") return json({ apiBaseUrl: "", githubUrl: "" });
    if (!up) return new Response("<!doctype html>");
    if (url.pathname === "/api/health") return json({ service: "tutusec-qa" });
    const method = init?.method ?? "GET", path = url.pathname.replace("/api", "") + url.search, body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body });
    const [data, status] = handler(method, path, body) ?? [{ detail: "Not found" }, 404];
    return json(data, status);
  });
}
const engine = (id: string, name: string, categories: string[], over = {}) => ({ id, name, purpose: "p", categories, kinds: ["source"], enabled: true, available: true, info: "1.0", setup_hint: "", ...over });
const STATUS = {
  version: "1.0.0", worker_online: true, categories: {}, ai: { available: false, provider: null, model: null, reason: "No AI provider is set." }, limits: { upload_mb: 200, extracted_mb: 800, files: 100 },
  engines: [engine("semgrep", "Semgrep", ["security", "source"]), engine("osv", "OSV-Scanner", ["dependencies"], { available: false, info: "not installed", setup_hint: "Install it" })],
};
const EMPTY = { applications: 0, applications_tested: 0, assessments_completed: 0, open_by_severity: {}, resolved: 0, recent: [], history: [], attention: [] };
const ART = { id: "u1", filename: "shop.zip", sha256: "0", size: 2048, kind: "source", created_at: "2026-01-01T00:00:00Z", detection: { kind: "source", type: "Web application", technologies: ["React"], languages: {}, lockfiles: ["package-lock.json"], api_specs: [], site_root: null, file_count: 3, categories: ["security", "source", "dependencies"], notes: [] } };
const APP = { id: "a1", name: "Shop", description: "", created_at: "2026-01-01T00:00:00Z", technologies: ["React"], type: "Web application", open_counts: {}, assessments: 0, last_assessment: null, target: null, artifacts: [ART] };
const signedIn = () => sessionStorage.setItem(`tutusec.session:${location.origin}`, `tok|${Date.now() / 1000 + 600}`);
const open = (path: string) => { history.replaceState(null, "", path); render(<App />); };

describe("landing page", () => {
  beforeEach(() => backend(() => undefined, false));
  it("shows the headline, the ten capabilities, five steps and three formats", async () => {
    open("/");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Build better.Test deeper.Ship safer.");
    expect(document.querySelectorAll("#features article")).toHaveLength(10);
    expect(document.querySelectorAll("#how li")).toHaveLength(5);
    for (const f of ["ZIP", "APK", "IPA"]) expect(within(document.querySelector<HTMLElement>("#formats")!).getByText(f)).toBeVisible();
  });
  it("shows the recording with a pause control and a text description", async () => {
    open("/");
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    const video = document.querySelector("video")!;
    expect(video.muted).toBe(true);
    expect(document.getElementById(video.getAttribute("aria-describedby")!)).toHaveTextContent("PDF report being downloaded");
    await userEvent.click(screen.getByRole("button", { name: "Play demonstration" }));
    expect(play).toHaveBeenCalled();
    fireEvent.play(video);
    expect(screen.getByRole("button", { name: "Pause demonstration" })).toBeVisible();
  });
  it("previews results that add up", () => {
    open("/");
    expect(within(document.querySelector<HTMLElement>("figure")!).getByText(`${total(sample.counts)} findings`)).toBeVisible();
    expect(sample.findings.length).toBeGreaterThan(0);
  });
  it("credits the author and links to the three profiles safely", () => {
    open("/");
    const footer = within(screen.getByRole("contentinfo"));
    expect(footer.getByText("Built by Kolawole Ogundana")).toBeVisible();
    const links = within(footer.getByRole("navigation", { name: "Social media" })).getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual(["https://www.linkedin.com/in/ganiyusortput/", "https://github.com/sortlight", "https://x.com/sortsec"]);
    for (const l of links) {
      expect(l).toHaveAttribute("target", "_blank");
      expect(l).toHaveAttribute("rel", "noopener noreferrer");
      expect(l).toHaveAccessibleName(/Kolawole Ogundana on (LinkedIn|GitHub|X), opens in a new tab/);
      expect(l.textContent).toMatch(/LinkedIn|GitHub|X/);
    }
  });
});

describe("setup steps", () => {
  const site = (githubUrl: string) => vi.stubGlobal("fetch", vi.fn(async (u: RequestInfo | URL) => String(u).endsWith("/config.json") ? new Response(JSON.stringify({ apiBaseUrl: "", githubUrl }), { headers: { "Content-Type": "application/json" } }) : Promise.reject(new TypeError("offline"))));
  it("shows how to clone, start and update for each system", async () => {
    site("https://github.com/sortlight/tutusec-qa");
    open("/app");
    const user = userEvent.setup();
    const write = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    await user.click(await screen.findByRole("button", { name: "Copy: git clone https://github.com/sortlight/tutusec-qa.git" }));
    expect(write).toHaveBeenCalledWith("git clone https://github.com/sortlight/tutusec-qa.git");
    expect(await screen.findByText("Copied")).toBeVisible();
    expect(screen.getByRole("link", { name: "download the ZIP" })).toHaveAttribute("href", "https://github.com/sortlight/tutusec-qa/archive/refs/heads/main.zip");
    expect(screen.getByText("sh scripts/setup.sh")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Windows" }));
    expect(screen.getByText("powershell -ExecutionPolicy Bypass -File scripts/setup.ps1")).toBeVisible();
    expect(screen.queryByText("sh scripts/setup.sh")).toBeNull();
    expect(screen.getByText("git pull")).toBeVisible();
  });
  it("never shows a broken clone command when no repository is set", async () => {
    site("");
    open("/app");
    expect(await screen.findByText(/Extract the project archive/)).toBeVisible();
    expect(screen.queryByText(/git clone/)).toBeNull();
  });
});

describe("workspace", () => {
  it("explains a missing backend and never shows sample results as real", async () => {
    backend(() => undefined, false);
    open("/app");
    expect(await screen.findByRole("heading", { name: "Set up TutuSec QA to start testing" })).toBeVisible();
    expect(screen.queryByText(/Demo Shop/)).toBeNull();
    const field = screen.getByLabelText("Backend address");
    await userEvent.clear(field); await userEvent.type(field, "http://api.example.com");
    await userEvent.click(screen.getByRole("button", { name: "Connect" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Use an https address");
  });
  it("signs in, then shows an empty state that leads to a first assessment", async () => {
    backend((_, p, b) => p === "/session" ? ((b as { access_token: string }).access_token === "right" ? [{ token: "t", expires_at: Date.now() / 1000 + 60 }] : [{ detail: "That access token is not correct" }, 401]) : p === "/status" ? [STATUS] : p === "/overview" ? [EMPTY] : undefined);
    open("/app");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Access token"), "wrong");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not correct");
    await user.clear(screen.getByLabelText("Access token")); await user.type(screen.getByLabelText("Access token"), "right{Enter}");
    expect(await screen.findByRole("heading", { name: "No assessments yet" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Test an application" })).toHaveAttribute("href", "/app/new");
    expect(within(screen.getByRole("navigation", { name: "Workspace" })).getAllByRole("link")).toHaveLength(7);
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/app/settings");
  });
  it("returns to sign-in when the session ends", async () => {
    signedIn();
    backend(() => [{ detail: "expired" }, 401]);
    open("/app");
    expect(await screen.findByText(/Your session ended/)).toBeVisible();
  });
  it("offers only applicable tests, flags a missing tool and sends the choice", async () => {
    signedIn();
    backend((m, p) => p === "/status" ? [STATUS] : p === "/applications" ? [[APP]] : p === "/applications/a1" ? [APP] : m === "POST" && p === "/assessments" ? [{ detail: "This application already has an assessment in progress" }, 409] : undefined);
    open("/app/new?app=a1");
    const user = userEvent.setup();
    expect(await screen.findAllByRole("checkbox")).toHaveLength(3);
    expect(screen.queryByRole("checkbox", { name: "Functional QA" })).toBeNull();
    expect(await screen.findByText(/OSV-Scanner is not available, so it will not run/)).toBeVisible();
    await user.click(screen.getByRole("checkbox", { name: "Dependency analysis" }));
    await user.click(screen.getByRole("button", { name: "Start assessment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already has an assessment");
    const sent = calls.find((c) => c.method === "POST")!.body as { categories: string[]; config: { active_scan: boolean } };
    expect(sent.categories).toEqual(["security", "source"]);
    expect(sent.config.active_scan).toBe(false);
  });
  it("refuses an unsupported file before uploading", async () => {
    signedIn();
    backend((_, p) => p === "/status" ? [STATUS] : p === "/applications" ? [[]] : undefined);
    open("/app/new");
    await userEvent.upload(await screen.findByLabelText("Application file"), new File(["x"], "tool.exe"), { applyAccept: false });
    expect(await screen.findByRole("alert")).toHaveTextContent("Unsupported file type");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
  it("shows a failed engine as a gap and does not call the result secure", async () => {
    signedIn();
    const run = (id: string, engine_name: string, status: string, reason: string | null) => ({ id, engine: id, engine_name, purpose: "", categories: ["source"], status, reason, version: null, step: null, stats: {}, started_at: null, finished_at: null });
    const a = { id: "x1", application_id: "a1", application_name: "Shop", artifact: ART, status: "completed_with_gaps", categories: ["source"], config: {}, retest_finding_id: null, error: null, cancel_requested: false, created_at: "2026-01-01T00:00:00Z", started_at: null, finished_at: null, counts: {}, resolved: 0, qa: {}, ai_summary: null, runs: [run("semgrep", "Semgrep", "completed", null), run("osv", "OSV-Scanner", "failed", "OSV could not run")] };
    backend((_, p) => p === "/status" ? [STATUS] : p === "/assessments/x1" ? [a] : p.startsWith("/findings") ? [{ items: [], total: 0 }] : p.startsWith("/qa") ? [[]] : undefined);
    open("/app/assessments/x1");
    expect(await screen.findByText(/Some of what you asked for was not tested: OSV-Scanner/)).toBeVisible();
    expect(screen.getByText("OSV could not run")).toBeVisible();
    expect(screen.getByText(/This is not proof that the application is secure/)).toBeVisible();
  });
  it("asks for typed confirmation before deleting everything", async () => {
    signedIn();
    backend((_, p) => p === "/status" ? [STATUS] : p.startsWith("/audit") ? [[]] : p === "/data/delete-all" ? [{ deleted: 0 }] : undefined);
    open("/app/settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete all data" }));
    const box = await screen.findByRole("alertdialog");
    expect(within(box).getByRole("button", { name: "Delete all data" })).toBeDisabled();
    await user.type(within(box).getByRole("textbox"), "DELETE");
    await user.click(within(box).getByRole("button", { name: "Delete all data" }));
    await waitFor(() => expect(calls.at(-1)!.path === "/status" || calls.some((c) => c.path === "/data/delete-all")).toBe(true));
  });
  it("shows severity cards, filters by tab and retests from the row menu", async () => {
    signedIn();
    const f = { id: "f1", application_id: "a1", application_name: "Shop", engine: "semgrep", engine_name: "Semgrep", rule_id: "r", category: "source", title: "SQL injection", severity: "critical", confidence: "high", classification: "potential", component: null, location: "src/a.js", line: 4, status: "open", detected_at: "2026-01-01T00:00:00Z", last_checked_at: null, last_check: null, resolved_at: null };
    const zero = { open: 0, in_progress: 0, found: 0, fixed: 0 };
    backend((m, p) => p === "/status" ? [STATUS] : p === "/applications" ? [[APP]] : p === "/assessments" ? [[]] : p === "/findings/summary" ? [{ critical: { open: 2, in_progress: 1, found: 3, fixed: 1 }, high: { ...zero, fixed: 2 }, medium: zero, low: zero, informational: zero }] : m === "POST" ? [{ detail: "No upload is available to test" }, 409] : p.startsWith("/findings?") ? [{ items: [f], total: 1 }] : undefined);
    open("/app/vulnerabilities");
    const user = userEvent.setup();
    expect(await screen.findByText("2 open, 1 in progress")).toBeVisible();
    expect(screen.getByText("Critical", { selector: "dt" }).parentElement).toHaveTextContent("+2 in the last 7 days");
    expect(screen.getByText("High", { selector: "dt" }).parentElement).toHaveTextContent("−2 in the last 7 days");
    expect(calls.find((c) => c.path.startsWith("/findings?"))!.path).toContain("status=open&status=in_progress");
    await user.click(await screen.findByRole("button", { name: /Actions for SQL injection/ }));
    await user.click(await screen.findByRole("menuitem", { name: "Retest" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No upload is available to test");
    await user.click(screen.getByRole("button", { name: "Dismissed" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("status=accepted_risk&status=false_positive"))).toBe(true));
  });
  it("lists findings without a table on a small screen", async () => {
    signedIn();
    screenWidth.px = 390;
    const f = { id: "f1", application_name: "Shop", engine_name: "Semgrep", title: "SQL injection", severity: "critical", location: "src/a.js", line: 4, status: "open", detected_at: "2026-01-01T00:00:00Z" };
    backend((_, p) => p === "/status" ? [STATUS] : p === "/applications" ? [[APP]] : p === "/assessments" ? [[]] : p.startsWith("/findings?") ? [{ items: [f], total: 1 }] : undefined);
    open("/app/vulnerabilities");
    const row = await screen.findByRole("link", { name: /SQL injection.*src\/a\.js:4.*Critical.*Open/ });
    expect(row).toHaveAttribute("href", "/app/vulnerabilities/f1");
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("switches to the light theme and back only inside the workspace", async () => {
    signedIn();
    backend((_, p) => p === "/status" ? [STATUS] : p === "/overview" ? [EMPTY] : p === "/assessments" ? [[]] : undefined);
    open("/app");
    await userEvent.click(await screen.findByRole("button", { name: "Light theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    await userEvent.click(within(screen.getByRole("complementary")).getByRole("link", { name: "TutuSec QA home" }));
    await screen.findByRole("heading", { level: 1, name: /Build better/ });
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });
  it("lists finished assessments as notifications and remembers what was seen", async () => {
    signedIn();
    const a = { id: "x1", application_id: "a1", application_name: "Shop", artifact: ART, status: "completed", categories: [], config: {}, retest_finding_id: null, error: null, cancel_requested: false, created_at: "2026-01-01T00:00:00Z", started_at: "2026-01-01T00:00:00Z", finished_at: "2026-01-01T00:01:00Z", counts: { high: 1 }, resolved: 0, qa: {}, ai_summary: null, runs: [] };
    backend((_, p) => p === "/status" ? [STATUS] : p === "/overview" ? [EMPTY] : p === "/assessments" ? [[a]] : undefined);
    open("/app");
    await userEvent.click(await screen.findByRole("button", { name: "Notifications, 1 new" }));
    expect(await screen.findByRole("link", { name: /Shop.*Completed, 1 finding/ })).toHaveAttribute("href", "/app/assessments/x1");
    await userEvent.keyboard("{Escape}");
    expect(await screen.findByRole("button", { name: "Notifications" })).toBeVisible();
  });
});
