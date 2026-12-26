export const SEVERITIES = ["critical", "high", "medium", "low", "informational"] as const;
export type Severity = (typeof SEVERITIES)[number];
export type Counts = Partial<Record<Severity, number>>;
export type FindingStatus = "open" | "in_progress" | "fixed" | "accepted_risk" | "false_positive";
export type Classification = "confirmed" | "potential" | "informational" | "unverified";
export type Category = "security" | "source" | "dependencies" | "configuration" | "api" | "functional" | "accessibility";
export type AssessmentStatus = "queued" | "running" | "completed" | "completed_with_gaps" | "failed" | "cancelled";
export type RunStatus = "pending" | "running" | "completed" | "failed" | "unavailable" | "skipped" | "cancelled";

export interface Detection {
  kind: "source" | "android" | "ios"; type: string; technologies: string[]; languages: Record<string, number>; lockfiles: string[];
  api_specs: string[]; site_root: string | null; file_count: number; categories: Category[]; notes: string[];
}
export interface Artifact { id: string; filename: string; sha256: string; size: number; kind: string; detection: Detection; created_at: string }
export interface Target {
  url: string; verified: boolean; verified_at: string | null; verified_by: string | null; active_allowed: boolean; token: string; file_url: string;
}
export interface Run {
  id: string; engine: string; engine_name: string; purpose: string; categories: Category[]; status: RunStatus; reason: string | null; version: string | null;
  step: string | null; stats: Record<string, unknown>; started_at: string | null; finished_at: string | null;
}
export interface AiSummary {
  overview: string; key_risks: { text: string; finding_ids: string[] }[]; fix_order: string[]; what_was_not_covered: string; model: string; generated_at: string;
}
export interface Assessment {
  id: string; application_id: string; application_name: string; artifact: Artifact | null; status: AssessmentStatus; categories: Category[];
  config: Record<string, unknown>; retest_finding_id: string | null; error: string | null; cancel_requested: boolean; created_at: string;
  started_at: string | null; finished_at: string | null; counts: Counts; resolved: number;
  qa: Partial<Record<QaStatus, number>>; ai_summary: AiSummary | null; runs: Run[];
}
export interface Application {
  id: string; name: string; description: string; created_at: string; technologies: string[]; type: string | null; open_counts: Counts;
  assessments: number; last_assessment: Assessment | null; target: Target | null; artifacts: Artifact[];
}
export interface Finding {
  id: string; application_id: string; application_name: string; engine: string; engine_name: string; rule_id: string; category: string; title: string;
  severity: Severity; confidence: "high" | "medium" | "low"; classification: Classification; component: string | null; location: string | null; line: number | null;
  status: FindingStatus; detected_at: string; last_checked_at: string | null; last_check: "detected" | "not_detected" | null; resolved_at: string | null;
}
export type Summary = Record<Severity, { open: number; in_progress: number; found: number; fixed: number }>;
export interface AiAnalysis {
  plain_explanation: string; technical_risk: string; business_impact: string; affected: string[]; remediation_steps: string[];
  code_suggestion: { language: string; code: string; note: string } | null; verdict: "likely_real" | "possible_false_positive" | "needs_manual_check";
  uncertainty: string; priority: "fix_first" | "fix_soon" | "plan" | "optional"; model: string; generated_at: string;
}
export interface FindingDetail extends Finding {
  description: string; evidence: string; impact: string; business_impact: string; remediation: string; references: string[]; ai_analysis: AiAnalysis | null;
  events: { at: string; kind: string; detail: string }[]; assessments: { id: string; result: "detected" | "not_detected"; at: string }[];
}
export type QaStatus = "passed" | "failed" | "warning" | "skipped";
export interface QaResult {
  id: string; assessment_id: string; application_id: string; application_name: string; engine: string; category: string; name: string; status: QaStatus;
  severity: Severity | null; detail: string; remediation: string; url: string | null; help_url: string | null; has_screenshot: boolean; created_at: string;
}
export interface Overview {
  applications: number; applications_tested: number; assessments_completed: number; open_by_severity: Counts; resolved: number;
  recent: Assessment[]; history: { id: string; application: string; at: string; counts: Counts }[]; attention: Finding[];
}
export interface EngineInfo {
  id: string; name: string; purpose: string; categories: Category[]; kinds: string[]; enabled: boolean; available: boolean; info: string; setup_hint: string;
}
export interface SystemStatus {
  version: string; worker_online: boolean; engines: EngineInfo[]; categories: Record<Category, string>;
  ai: { available: boolean; provider: string | null; model: string | null; reason: string | null };
  limits: { upload_mb: number; extracted_mb: number; files: number };
}
export interface AuditEvent { id: number; at: string; actor: string; action: string; subject: string; client: string; detail: Record<string, unknown> }
