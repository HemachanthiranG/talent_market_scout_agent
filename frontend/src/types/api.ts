export type WorkMode = "remote" | "hybrid" | "onsite" | "any";
export type EmploymentType = "full_time" | "part_time" | "contract" | "temporary" | "internship" | "any";
export type SalaryPeriod = "hourly" | "daily" | "weekly" | "monthly" | "annual" | "unknown";
export type RunStatus = "draft" | "clarifying" | "planning" | "awaiting_approval" | "fetching" | "retrying" | "analyzing" | "generating_report" | "completed" | "failed" | "cancelled";

export interface HiringRequest {
  role: string; location: string; seniority?: string | null; experience_min?: number | null; experience_max?: number | null;
  work_mode?: WorkMode | null; employment_type?: EmploymentType | null; currency?: string | null;
  salary_period?: SalaryPeriod | null; target_postings?: number | null; date_range_days?: number | null; additional_context?: string | null;
}
export interface ClarificationQuestion { id: string; field: string; question: string; reason: string; answer_type: "single_choice" | "multi_choice" | "text" | "number" | "boolean"; options: { value: string; label: string }[]; required: boolean; }
export interface SearchPlan { title_variants: string[]; country: string; location_scope: string; date_range_days: number; target_postings: number; filters: Record<string, unknown>; }
export interface PendingInteraction { kind: "clarification" | "search_plan_approval"; round?: number; version?: number; questions?: ClarificationQuestion[]; plan?: SearchPlan; allowed_decisions?: ("approve" | "edit" | "cancel")[]; }
export interface ResearchRun { run_id: string; status: RunStatus; current_stage?: string; original_request?: HiringRequest; pending_interaction: PendingInteraction | null; counts?: Record<string, number>; created_at: string; updated_at?: string; }
export interface MarketBrief { run_id: string; role: string; location: string; generated_at: string; summary: string[]; demand: { total_relevant_postings: number; top_employers: { name: string; posting_count: number }[]; recency_buckets: Record<string, number> }; compensation: { salary_groups: { currency: string | null; period: string | null; minimum: number | null; maximum: number | null; median: number | null; p25: number | null; p75: number | null; disclosure_rate: number; sample_count: number }[] }; skills: { name: string; posting_count: number; denominator: number; confidence: string }[]; insights: { text: string; confidence: string; posting_count: number; caveat?: string | null }[]; hiring_outlook: { label: string; reason: string; confidence: string }; run_notes: { limitations: string[]; assumptions: string[]; errors: string[]; postings_retrieved: number; postings_unique: number; postings_relevant: number; postings_analysed: number }; evidence: { source_job_id: string; canonical_url?: string | null }[]; }
export interface ApiError { error: { code: string; message: string; retryable: boolean; run_id?: string }; }
