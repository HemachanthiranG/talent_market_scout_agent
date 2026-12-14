# Deployment and Runtime Plan

## Target architecture
- Next.js frontend deployed on Vercel.
- Python FastAPI + LangGraph backend deployed on Vercel only if a small deployment spike confirms the current Python runtime, dependency support, duration and memory are adequate.
- Supabase PostgreSQL for application records and LangGraph PostgreSQL checkpoints.
- Gemini and Adzuna called server-side only.

## Important runtime constraints
A human pause is not a long-lived HTTP request. Start/resume endpoints invoke the graph, persist checkpoint state, return pending interaction, and finish the request. Later, the browser submits answers in a new request; backend resumes the same thread.

Research may involve multiple external API calls and batch analysis. Do not assume Vercel request duration is unlimited. Test cold start, Python package size, database connectivity, checkpointer migrations, function timeout, and 200+ posting analysis before committing to this deployment topology.

Fallback if Vercel Python function is unsuitable:
- Keep frontend on Vercel.
- Deploy FastAPI worker/API to a Python-capable service.
- Keep same API contract and database.
This still satisfies Vercel frontend deployment and avoids fragile long-running serverless execution.

## Environment variables
Frontend:
- NEXT_PUBLIC_API_BASE_URL (public backend base URL only)
- optional NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY only if browser-side Supabase access is deliberately used with RLS.

Backend:
- GEMINI_API_KEY
- GEMINI_MODEL (choose a currently supported model after checking provider docs)
- ADZUNA_APP_ID
- ADZUNA_APP_KEY
- ADZUNA_COUNTRY (initial demo country configurable)
- DATABASE_URL (server-only)
- FRONTEND_ORIGIN
- APP_ENV
- LOG_LEVEL

Never include real values in `.env.example`. Never expose service-role/database credentials or provider keys in frontend variables.

## Database
Use official Supabase PostgreSQL connection guidance. Use SSL and connection pooling appropriate to serverless concurrency. Use official LangGraph Postgres checkpointer setup/migrations; do not handcraft checkpoint schema.

## Vercel deployment checklist
1. Deploy frontend and set backend API URL.
2. Deploy backend only after runtime spike passes.
3. Configure environment variables in Vercel project settings.
4. Configure Supabase network/SSL/pooling and migrations.
5. Run health checks.
6. Test create → interrupt → browser reload → answer → resume → report.
7. Test concurrent runs with distinct thread IDs.
8. Test unauthorized run access.
9. Test API rate limit and timeout recovery.
10. Test 200+ posting batches.
11. Confirm no secrets in client bundle, logs, repository or sample data.
