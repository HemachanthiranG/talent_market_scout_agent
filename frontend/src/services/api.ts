import type { ApiError, HiringRequest, MarketBrief, ResearchRun, SearchPlan } from "@/types/api";

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}/api${path}`, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  if (!response.ok) {
    const error = (await response.json().catch(() => null)) as ApiError | null;
    throw new Error(error?.error.message ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  listResearch: () => request<{ runs: ResearchRun[] }>("/research"),
  createResearch: (payload: HiringRequest) => request<ResearchRun>("/research", { method: "POST", body: JSON.stringify(payload) }),
  getResearch: (runId: string) => request<ResearchRun>(`/research/${encodeURIComponent(runId)}`),
  submitClarification: (runId: string, answers: Record<string, unknown>) => request<ResearchRun>(`/research/${encodeURIComponent(runId)}/clarify`, { method: "POST", body: JSON.stringify({ answers }) }),
  approvePlan: (runId: string, decision: "approve" | "edit" | "cancel", edits?: SearchPlan) => request<ResearchRun>(`/research/${encodeURIComponent(runId)}/approve-plan`, { method: "POST", body: JSON.stringify({ decision, edits: edits ?? null }) }),
  cancel: (runId: string) => request<ResearchRun>(`/research/${encodeURIComponent(runId)}/cancel`, { method: "POST" }),
  getReport: (runId: string) => request<MarketBrief>(`/research/${encodeURIComponent(runId)}/report`),
};
