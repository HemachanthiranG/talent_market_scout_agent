"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { HiringRequestForm } from "@/components/forms/HiringRequestForm";
import { api } from "@/services/api";
import type { HiringRequest } from "@/types/api";
export default function NewScoutPage() { const router = useRouter(); const [error, setError] = useState(""); const [submitting, setSubmitting] = useState(false); const start = async (request: HiringRequest) => { setSubmitting(true); setError(""); try { const run = await api.createResearch(request); router.push(`/reports/${run.run_id}`); } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to start research."); } finally { setSubmitting(false); } }; return <section><p className="eyebrow">NEW RESEARCH</p><h1>Describe the hiring need</h1><p className="lede">Required fields are role and location. Optional constraints are disclosed to the backend and applied transparently.</p>{error && <p className="error" role="alert">{error}</p>}<HiringRequestForm onSubmit={start} submitting={submitting} /></section>; }
