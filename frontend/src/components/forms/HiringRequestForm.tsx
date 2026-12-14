"use client";
import { FormEvent, useState } from "react";
import type { HiringRequest } from "@/types/api";

export function HiringRequestForm({ onSubmit, submitting }: { onSubmit: (request: HiringRequest) => Promise<void>; submitting: boolean }) {
  const [form, setForm] = useState<HiringRequest>({ role: "", location: "", work_mode: "any", employment_type: "any", target_postings: 100, date_range_days: 90 });
  const update = (key: keyof HiringRequest, value: string | number) => setForm((current) => ({ ...current, [key]: value }));
  const submit = async (event: FormEvent) => { event.preventDefault(); await onSubmit(form); };
  return <form className="card form-grid" onSubmit={submit}>
    <label>Role *<input required value={form.role} onChange={(e) => update("role", e.target.value)} placeholder="e.g. Data Analyst" /></label>
    <label>Location *<input required value={form.location} onChange={(e) => update("location", e.target.value)} placeholder="e.g. Bengaluru, India" /></label>
    <label>Seniority<input value={form.seniority ?? ""} onChange={(e) => update("seniority", e.target.value)} placeholder="Optional" /></label>
    <label>Work mode<select value={form.work_mode ?? "any"} onChange={(e) => update("work_mode", e.target.value)}><option value="any">Any</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On-site</option></select></label>
    <label>Target postings<input type="number" min="1" value={form.target_postings ?? 100} onChange={(e) => update("target_postings", Number(e.target.value))} /></label>
    <label>Date range (days)<input type="number" min="1" value={form.date_range_days ?? 90} onChange={(e) => update("date_range_days", Number(e.target.value))} /></label>
    <label className="wide">Context / skills<textarea value={form.additional_context ?? ""} onChange={(e) => update("additional_context", e.target.value)} placeholder="Optional: industry, must-have skills, or other constraints" /></label>
    <div className="wide"><button disabled={submitting}>{submitting ? "Starting research…" : "Start market research"}</button></div>
  </form>;
}
