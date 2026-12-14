"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ClarificationForm } from "@/components/clarification/ClarificationForm";
import { PlanApproval } from "@/components/forms/PlanApproval";
import { MarketBriefView } from "@/components/reports/MarketBriefView";
import { StageBanner } from "@/components/shared/StageBanner";
import { api } from "@/services/api";
import type { MarketBrief, ResearchRun, SearchPlan } from "@/types/api";

export default function ReportRunPage() { const { runId } = useParams<{ runId: string }>(); const [run, setRun] = useState<ResearchRun | null>(null); const [brief, setBrief] = useState<MarketBrief | null>(null); const [error, setError] = useState(""); const [submitting, setSubmitting] = useState(false);
  const refresh = async () => { try { const next = await api.getResearch(runId); setRun(next); if (next.status === "completed") setBrief(await api.getReport(runId)); } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to load research."); } };
  useEffect(() => { void refresh(); const interval = window.setInterval(() => { if (run && !["completed", "failed", "cancelled", "clarifying", "awaiting_approval"].includes(run.status)) void refresh(); }, 5000); return () => window.clearInterval(interval); }, [runId, run?.status]);
  const submitAnswers = async (answers: Record<string, unknown>) => { setSubmitting(true); try { setRun(await api.submitClarification(runId, answers)); } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to submit answers."); } finally { setSubmitting(false); } };
  const planDecision = async (decision: "approve" | "edit" | "cancel", edits?: SearchPlan) => { setSubmitting(true); try { setRun(await api.approvePlan(runId, decision, edits)); } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to update plan."); } finally { setSubmitting(false); } };
  if (error) return <section><p className="error" role="alert">{error}</p><button onClick={() => void refresh()}>Try again</button></section>;
  if (!run) return <section><p>Loading research status…</p></section>;
  if (brief) return <MarketBriefView brief={brief} />;
  const pending = run.pending_interaction;
  return <section><p className="eyebrow">RESEARCH RUN</p><h1>Market research in progress</h1><StageBanner status={run.status} />{pending?.kind === "clarification" && <ClarificationForm questions={pending.questions ?? []} onSubmit={submitAnswers} submitting={submitting} />}{pending?.kind === "search_plan_approval" && pending.plan && <PlanApproval plan={pending.plan} onDecision={planDecision} submitting={submitting} />}{["failed", "cancelled"].includes(run.status) && <div className="card"><h2>{run.status === "cancelled" ? "Research cancelled" : "Research needs attention"}</h2><p>No further retrieval or analysis will continue from this page.</p></div>}</section>; }
