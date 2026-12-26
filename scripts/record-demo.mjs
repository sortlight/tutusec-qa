/**
 * Records the landing page demo from a real assessment of samples/demo-shop. Needs a running stack and ffmpeg.
 *
 *   cd frontend && TUTUSEC_ACCESS_TOKEN=... node ../scripts/record-demo.mjs
 *
 * Frames are screenshots of the live application, so the results shown are whatever the scanners returned. Only waiting
 * time is shortened. The cursor and the captions are drawn on top of the page. The script also writes
 * frontend/src/demo/sample.json, which the landing page preview uses.
 */
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const require = createRequire(join(root, "frontend/package.json"));
const { chromium } = require("@playwright/test");
const { zipSync } = require("fflate");
const base = process.env.BASE_URL ?? "http://localhost:8080";
const token = process.env.TUTUSEC_ACCESS_TOKEN ?? /^TUTUSEC_ACCESS_TOKEN=(.+)$/m.exec(readFileSync(join(root, ".env"), "utf8"))[1].trim();
const FPS = 20, frames = mkdtempSync(join(tmpdir(), "demo-"));

const dir = join(root, "samples/demo-shop");
const zip = zipSync(Object.fromEntries(readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => { const p = join(e.parentPath, e.name); return [relative(dir, p), new Uint8Array(readFileSync(p))]; })));

const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1.5 });
const list = [];
let n = 0, x = 900, y = 560, caption = "", file = false;

const overlay = () => page.evaluate(({ x, y, caption, file }) => {
  let el = document.getElementById("rec");
  if (!el) { el = document.createElement("div"); el.id = "rec"; el.style.cssText = "position:fixed;inset:0;z-index:99999;pointer-events:none;font:600 19px 'Hanken Grotesk Variable',sans-serif;color:#fff"; document.documentElement.append(el); }
  el.innerHTML = (caption ? `<div style="position:absolute;left:50%;bottom:26px;transform:translateX(-50%);background:#0b0b0bf2;border:1px solid #ffffff33;border-radius:14px;padding:12px 22px;white-space:nowrap;box-shadow:0 12px 40px #000c">${caption}</div>` : "")
    + (file ? `<div style="position:absolute;left:${x + 10}px;top:${y + 14}px;background:#fff;color:#171415;border-radius:10px;padding:9px 14px;font-size:15px;box-shadow:0 10px 30px #0009">demo-shop.zip</div>` : "")
    + `<svg style="position:absolute;left:${x}px;top:${y}px" width="24" height="28" viewBox="0 0 24 28"><path d="M2 2v20l5.4-4.6 3.5 8 3.6-1.6-3.5-7.8H18z" fill="#fff" stroke="#111" stroke-width="1.6"/></svg>`;
}, { x, y, caption, file });
const shot = async (seconds = 1 / FPS) => { await overlay(); const f = `${String(n++).padStart(5, "0")}.jpg`; await page.screenshot({ path: join(frames, f), type: "jpeg", quality: 93 }); list.push([f, seconds]); };
const move = async (tx, ty, steps = 13, each) => { const sx = x, sy = y; for (let i = 1; i <= steps; i++) { const t = i / steps, e = t * t * (3 - 2 * t); x = sx + (tx - sx) * e; y = sy + (ty - sy) * e; if (each) await each(); else await page.mouse.move(x, y); await shot(); } };
const to = async (locator) => { const b = await locator.boundingBox(); await move(b.x + Math.min(b.width / 2, 260), b.y + b.height / 2); };
const click = async (locator) => { await to(locator); await shot(0.35); await locator.click(); };
const scroll = async (by, steps = 14) => { for (let i = 0; i < steps; i++) { await page.evaluate((d) => window.scrollBy({ top: d, behavior: "instant" }), by / steps); await shot(); } };

await page.goto(`${base}/app`);
await page.getByLabel("Access token").fill(token);
await page.getByRole("button", { name: "Sign in" }).click();
await page.getByRole("navigation", { name: "Workspace" }).getByRole("link", { name: "New assessment" }).click();
await page.getByText("Drop a project folder or file here").waitFor();
await page.waitForTimeout(600);

caption = "1. Attach your application";
await shot(1.2);
const zone = page.getByText("Drop a project folder or file here").locator("xpath=..");
const z = await zone.boundingBox();
x = 1060; y = 700; file = true;
const drag = async (type) => {
  const data = await page.evaluateHandle(({ bytes, drop }) => { const d = new DataTransfer(); if (drop) d.items.add(new File([new Uint8Array(bytes)], "demo-shop.zip", { type: "application/zip" })); return d; }, { bytes: type === "drop" ? [...zip] : [], drop: type === "drop" });
  await zone.dispatchEvent(type, { dataTransfer: data });
};
await move(z.x + z.width / 2, z.y + z.height / 2 - 30, 24, async () => { if (y < z.y + z.height && x < z.x + z.width) await drag("dragover"); });
await shot(0.5);
file = false;
await drag("drop");
await page.getByText("package-lock.json").first().waitFor();
await page.waitForTimeout(500);

caption = "2. TutuSec QA identifies the technology";
await page.getByText("package-lock.json").first().scrollIntoViewIfNeeded();
await shot(2.6);
caption = "3. Choose the tests";
const tests = page.getByRole("checkbox", { name: "Security assessment" });
await scroll((await tests.boundingBox()).y - 170, 18);
await shot(0.7);
await click(tests); await shot(0.6); await tests.click(); await shot(1.1);
const start = page.getByRole("button", { name: "Start assessment" });
await scroll(2000, 16);
await click(start);

caption = "4. The scanners run in isolated containers";
await page.getByRole("heading", { name: /^Tests: / }).waitFor();
const ended = page.getByRole("status").getByText(/^(Completed|Failed)/);
const began = Date.now();
while (!(await ended.count()) && Date.now() - began < 300_000) { await shot(0.16); await page.waitForTimeout(700); }
await page.getByRole("heading", { name: /findings detected/ }).waitFor();
await page.waitForTimeout(700);
const id = page.url().split("/").pop();
caption = "5. Review what was found";
await shot(2.4);
await click(page.getByRole("navigation", { name: "Workspace" }).getByRole("link", { name: "Vulnerabilities" }));
await page.getByRole("table").waitFor(); await page.waitForTimeout(500);
await shot(2.4);
await scroll(260); await shot(1);
await click(page.getByRole("link", { name: /Database query built from user input/ }).first());
await page.getByRole("heading", { name: "Evidence" }).waitFor(); await page.waitForTimeout(400);
caption = "6. See the evidence and the fix";
await shot(2);
await scroll(330); await shot(2.6);
await page.goto(`${base}/app/assessments/${id}`);
const report = page.getByRole("button", { name: "Download report" });
await report.waitFor(); await page.waitForTimeout(600);
caption = "7. Download the PDF report";
await shot(0.5);
const saved = page.waitForEvent("download");
await click(report);
const pdf = join(frames, "report.pdf");
await (await saved).saveAs(pdf);
await shot(0.6);
execFileSync("pdftoppm", ["-png", "-r", "80", "-l", "3", pdf, join(frames, "pdf")]);
const sheets = readdirSync(frames).filter((f) => f.startsWith("pdf-")).sort().map((f) => `data:image/png;base64,${readFileSync(join(frames, f)).toString("base64")}`);
await page.setContent(`<body style="margin:0;height:800px;display:flex;gap:26px;align-items:center;justify-content:center;background:radial-gradient(900px 500px at 100% 0,#5a2020,#070707 70%)">${sheets.map((s) => `<img src="${s}" style="height:530px;border-radius:8px;box-shadow:0 20px 60px #000">`).join("")}</body>`);
caption = "Your report, ready to share"; x = 1180; y = 740;
await page.waitForTimeout(300);
await shot(3);

const auth = await page.request.post(`${base}/api/session`, { data: { access_token: token } });
const headers = { Authorization: `Bearer ${(await auth.json()).token}` };
const a = await (await page.request.get(`${base}/api/assessments/${id}`, { headers })).json();
const found = (await (await page.request.get(`${base}/api/findings?assessment_id=${id}&limit=200`, { headers })).json()).items;
if (a.status !== "completed") throw new Error(`The assessment ended as ${a.status}, so the recording was not saved`);
const pick = [...new Map(found.filter((f) => ["critical", "high"].includes(f.severity)).reverse().map((f) => [f.engine, f])).values()].sort((p, q) => p.severity.localeCompare(q.severity)).slice(0, 3);
writeFileSync(join(root, "frontend/src/demo/sample.json"), `${JSON.stringify({ name: a.application_name === "demo-shop" ? "Demo Shop" : a.application_name, file: a.artifact.filename, tools: a.runs.filter((r) => r.status === "completed").length, counts: a.counts, qa: { failed: a.qa.failed ?? 0, passed: a.qa.passed ?? 0 }, findings: pick.map((f) => ({ title: f.title, where: `${f.location}${f.line ? `:${f.line}` : ""}`, severity: f.severity })) }, null, 2)}\n`);
await browser.close();

const out = join(root, "frontend/public/demo");
mkdirSync(out, { recursive: true });
writeFileSync(join(frames, "list.txt"), `${list.map(([f, s]) => `file '${join(frames, f)}'\nduration ${s}`).join("\n")}\nfile '${join(frames, list.at(-1)[0])}'\n`);
const ff = (...args) => execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...args], { stdio: "inherit" });
const input = ["-f", "concat", "-safe", "0", "-i", join(frames, "list.txt")];
ff(...input, "-vf", `fps=${FPS},scale=1600:-2:flags=lanczos,format=yuv420p`, "-c:v", "libx264", "-preset", "slow", "-crf", "25", "-an", "-movflags", "+faststart", join(out, "tutusec-demo.mp4"));
ff(...input, "-vf", "fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", join(root, "docs/tutusec-demo.gif"));
const still = list.findIndex(([, s], i) => s === 2.4 && i > list.length / 2);
ff("-i", join(frames, list[Math.max(0, still)][0]), "-vf", "scale=1600:-2", "-frames:v", "1", "-c:v", "libwebp", "-quality", "82", join(out, "poster.webp"));
rmSync(frames, { recursive: true });
console.log(`Recorded ${list.reduce((t, [, s]) => t + s, 0).toFixed(1)} seconds from assessment ${id}`);
