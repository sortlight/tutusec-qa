import type { AssessmentStatus, Category, Classification, Counts, FindingStatus, QaStatus, RunStatus } from "./types";
import { SEVERITIES } from "./types";

export const SEVERITY_COLOR = { critical: "var(--color-critical)", high: "var(--color-high)", medium: "var(--color-medium)", low: "var(--color-low)", informational: "var(--color-info)" } as const;
export const FINDING_STATUS: Record<FindingStatus, string> = { open: "Open", in_progress: "In progress", fixed: "Fixed", accepted_risk: "Accepted risk", false_positive: "False positive" };
export const CLASSIFICATION: Record<Classification, [string, string]> = {
  confirmed: ["Confirmed", "The tool directly observed this, such as a vulnerable package version or a response from the running site."],
  potential: ["Potential", "The tool matched a known risky pattern. A person should confirm that it can be exploited here."],
  unverified: ["Unverified", "The tool reported this with low confidence. It is more likely than others to be a false positive."],
  informational: ["Observation", "Worth knowing, but not a vulnerability on its own."],
};
export const ASSESSMENT_STATUS: Record<AssessmentStatus, string> = {
  queued: "Waiting to start", running: "Running", completed: "Completed", completed_with_gaps: "Completed with gaps", failed: "Failed", cancelled: "Cancelled",
};
export const RUN_STATUS: Record<RunStatus, string> = {
  pending: "Waiting", running: "Running", completed: "Completed", failed: "Did not finish", unavailable: "Not available", skipped: "Not applicable", cancelled: "Cancelled",
};
export const QA_STATUS: Record<QaStatus, string> = { passed: "Passed", failed: "Failed", warning: "Warning", skipped: "Not judged" };
export const CATEGORY: Record<Category, [string, string]> = {
  security: ["Security assessment", "Looks for insecure code, and inspects the running site when one is available."],
  source: ["Source code analysis", "Reads your code for risky patterns such as injection and unsafe rendering."],
  dependencies: ["Dependency analysis", "Compares package versions with published vulnerabilities."],
  configuration: ["Configuration review", "Checks for exposed secrets, open database rules and unsafe deployment settings."],
  api: ["API security testing", "Reviews your OpenAPI file, and tests the running API when an address is verified."],
  functional: ["Functional QA", "Opens pages in a real browser and tries links, forms and buttons."],
  accessibility: ["Accessibility testing", "Checks pages against automatically testable WCAG rules."],
};

export const isActive = (s: AssessmentStatus) => s === "queued" || s === "running";
export const isFinished = (s: AssessmentStatus) => s === "completed" || s === "completed_with_gaps";
export const total = (c: Counts) => SEVERITIES.reduce((n, s) => n + (c[s] ?? 0), 0);
export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-GB")} ${n === 1 ? one : many}`;
export const bytes = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
export const date = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const dateTime = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
export const duration = (from: string | null, to: string | null) => {
  if (!from) return "";
  const s = Math.max(0, Math.round((new Date(to ?? Date.now()).getTime() - new Date(from).getTime()) / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
};
export const place = (f: { location: string | null; component: string | null; line: number | null }) => `${f.location ?? f.component ?? "Whole application"}${f.line ? `:${f.line}` : ""}`;
