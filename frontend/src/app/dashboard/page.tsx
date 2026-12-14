"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/services/api";
import type { ResearchRun } from "@/types/api";

export default function DashboardPage() {
  const [runs, setRuns] = useState<ResearchRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api
      .listResearch()
      .then((res) => {
        if (active) setRuns(res.runs ?? []);
      })
      .catch((reason) => {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load recent runs.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section>
      <p className="eyebrow">DASHBOARD</p>
      <h1>Research workspace</h1>
      <div className="card">
        <h2>Start a market brief</h2>
        <p>Enter a role and location. The agent will show any needed clarification or plan approval before retrieval.</p>
        <Link className="button-link" href="/new-scout">
          New research
        </Link>
      </div>
      <div className="card">
        <h2>Recent runs</h2>
        {loading && <p>Loading recent runs...</p>}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {!loading && !error && runs.length === 0 && (
          <p>No research runs yet. Start your first market brief above.</p>
        )}
        {!loading && runs.length > 0 && (
          <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.75rem" }}>
            {runs.map((run) => {
              const role = run.original_request?.role ?? "Market Research";
              const location = run.original_request?.location ?? "";
              const timestamp = run.updated_at ?? run.created_at;
              return (
                <li
                  key={run.run_id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "1rem",
                    padding: "0.75rem 0",
                    borderBottom: "1px solid #e2e8f0",
                  }}
                >
                  <div>
                    <strong>{role}</strong>
                    {location ? ` · ${location}` : ""}
                    <div style={{ fontSize: "0.85rem", color: "#64748b" }}>
                      Status: <strong>{run.status}</strong> · Updated {new Date(timestamp).toLocaleString()}
                    </div>
                  </div>
                  <Link className="button-link" href={`/reports/${run.run_id}`}>
                    {run.status === "completed" ? "View brief" : "Open run"}
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
