import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { isActive } from "./format";
import type { Application, Assessment, FindingDetail, Finding, Overview, QaResult, Summary, SystemStatus } from "./types";

const POLL = 1500;
export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: () => api.get<SystemStatus>("/status"), refetchInterval: 20_000 });
export const useOverview = () => useQuery({ queryKey: ["overview"], queryFn: () => api.get<Overview>("/overview"), refetchInterval: (q) => (q.state.data?.recent.some((a) => isActive(a.status)) ? 3000 : false) });
export const useApplications = () => useQuery({ queryKey: ["applications"], queryFn: () => api.get<Application[]>("/applications") });
export const useApplication = (id: string | undefined) => useQuery({ queryKey: ["applications", id], queryFn: () => api.get<Application>(`/applications/${id}`), enabled: !!id });
export const useAssessments = (applicationId?: string) =>
  useQuery({ queryKey: ["assessments", { applicationId }], queryFn: () => api.get<Assessment[]>(`/assessments${applicationId ? `?application_id=${applicationId}` : ""}`), refetchInterval: (q) => (q.state.data?.some((a) => isActive(a.status)) ? 3000 : 30_000) });
export const useSummary = (applicationId?: string) => useQuery({ queryKey: ["findings", "summary", { applicationId }], queryFn: () => api.get<Summary>(`/findings/summary${applicationId ? `?application_id=${applicationId}` : ""}`) });
export const useAssessment = (id: string) =>
  useQuery({ queryKey: ["assessments", id], queryFn: () => api.get<Assessment>(`/assessments/${id}`), refetchInterval: (q) => (q.state.data && isActive(q.state.data.status) ? POLL : false) });
export const useFindings = (params: URLSearchParams, enabled = true) =>
  useQuery({ queryKey: ["findings", params.toString()], queryFn: () => api.get<{ items: Finding[]; total: number }>(`/findings?${params}`), enabled, placeholderData: (p) => p });
export const useFinding = (id: string) => useQuery({ queryKey: ["finding", id], queryFn: () => api.get<FindingDetail>(`/findings/${id}`) });
export const useQa = (params: URLSearchParams, enabled = true) => useQuery({ queryKey: ["qa", params.toString()], queryFn: () => api.get<QaResult[]>(`/qa-results?${params}`), enabled });
