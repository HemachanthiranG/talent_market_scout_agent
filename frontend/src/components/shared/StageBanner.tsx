import type { RunStatus } from "@/types/api";

const labels: Record<RunStatus, string> = { draft: "Draft", clarifying: "Waiting for clarification", planning: "Preparing search plan", awaiting_approval: "Waiting for plan approval", fetching: "Retrieving postings", retrying: "Broadening search", analyzing: "Analysing retrieved evidence", generating_report: "Generating validated report", completed: "Completed", failed: "Needs attention", cancelled: "Cancelled" };
export function StageBanner({ status }: { status: RunStatus }) { return <p className="stage" aria-live="polite"><span className="dot" />{labels[status]}. This reflects the current backend stage, not an estimated percentage.</p>; }
