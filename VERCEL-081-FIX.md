# InternNavo 0.8.1 — startup diagnostics

Use the same Git repository, Supabase database and environment variables as v0.8.0. No schema changes or database migration required for this patch.

Copy `app.py`, `server.py`, `public/index.html`, `public/app.js` and the updated tests into the existing project, preserving `.env`, `.git` and your local database. Alternatively use this full source package. Do not commit secrets or SQLite files. Push the new commit and redeploy production.

In Vercel Production environment variables:
- `APP_BASE_URL=https://internnavo-three.vercel.app` (confirm actual production domain)
- `CERTIFICATE_FEE_PAISE` must be a positive integer in paise matching the amount on the Google Form (e.g. 100 for INR 1), not currency-formatted text. The amount remains internal.
- `DATABASE_URL` must be the actual Supabase transaction pooler connection string, with password URL-encoded if required.

Set FastAPI framework, repository root, and disable old output-directory/build/install overrides. Check build logs and runtime logs. Visit `/api/health`, `/api/ready`, `/api/config` on the correct domain. Health should report version 0.8.1. A startup failure now returns JSON HTTP 503 where FastAPI itself can start; database errors include a safe stage and sometimes SQLSTATE. If Vercel itself still returns non-JSON 500, collect runtime logs; this patch cannot fix platform-level failures before the app is imported.

Tested locally: 27 existing Python tests, five JavaScript suites, malformed amount startup response, and missing DATABASE_URL handling. Live Vercel and Supabase not verified.
