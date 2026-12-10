# InternNavo v0.8.0 — Vercel + Supabase

This source package uses FastAPI (`app.py`) to route the existing application on Vercel, and PostgreSQL for persistent storage. Local development with `server.py` and SQLite is still supported. The original UI, Google Form verification workflow, certificate eligibility, private historical payment records, PDF generation and email templates are retained. No YouPI service is needed.

## Before deploying

- Keep the existing Windows project and `platform.sqlite` offline/private. Stop its server before migration and back up the database including any WAL files. Use a **new Supabase project** or an empty `internnavo` schema. The migration refuses to insert into a populated destination; it does not merge databases.
- The package intentionally contains no `.env`, SQLite database, cache, or private student uploads. It contains your uploaded logo and signature image for PDF generation: keep the source repository private. Check that `.env`, SQLite files and backups are not tracked by Git. If they were pushed, remove them from Git history as appropriate and rotate exposed credentials (including administrator password, Brevo, Gemini, YouTube, old gateway and any Supabase credentials).
- This is a conversion, not a completed cloud deployment. The FastAPI routes were exercised locally using a fresh SQLite test database; PostgreSQL SQL translation was unit tested. Live Supabase migration and Vercel deployment were not tested in the development environment. Test with a disposable Supabase project before migrating real student data. Conduct a security review, enable rate limiting for public auth endpoints, and configure backups before public use.

## 1. Extract into a new folder

```powershell
$project = "$HOME\Downloads\InternNavo-v0.8.0"
Expand-Archive -LiteralPath "$HOME\Downloads\InternNavo-v0.8.0-vercel.zip" -DestinationPath $project -Force
Set-Location $project
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Use Python 3.12 or 3.13 for local installation if a binary dependency cannot be installed with another version. Vercel uses `.python-version` (3.12). Existing local `.env` remains untouched.

## 2. Supabase database setup

Create a project at https://supabase.com/dashboard (prefer the nearest available region). In **Connect**, copy the PostgreSQL **Session pooler** URI (port 5432) for this one-time migration from Windows; choose the **Transaction pooler** URI (port 6543) for Vercel runtime. These are database URLs, not the Supabase REST URL or anon key. Replace the password placeholder with the actual URL-encoded database password. Keep the full URI private.

With the old server stopped and the database backed up, run:

```powershell
$old = "$HOME\Downloads\clyne-internships\clyne-internships"
.\.venv\Scripts\python.exe setup_database.py --from-sqlite "$old\platform.sqlite" --reset-admin-password
```

Paste the **session pooler** URI into the masked prompt. Enter the administrator email and a new unique password when prompted. It creates the private `internnavo` schema, migrates existing records in a transaction and checks row counts, resets identity sequences, and excludes expired/old login sessions (all users sign in again). Existing certificate IDs and payment records are preserved. Interrupted email sends are flagged for review rather than blindly retried. To start fresh instead, run `setup_database.py` without arguments (enter new admin details when asked). If setup reports a failure, do not delete your local database or overwrite a populated cloud database.

A later admin password reset can be performed using `setup_database.py --reset-admin-password` (no source path).

## 3. Push clean source to GitHub

Use a **private** repository. Replace your existing repo contents with this new source, including hidden config files. Do not copy the local database or `.env` into the repository. If using a new repo, run `git init`, `git branch -M main`, `git add .`, `git status` and inspect staged files before committing and pushing. If using an existing Git history, check `git ls-files -- .env platform.sqlite`; untracking files does not remove old copies from history. Rotate secrets that have appeared in uploads/chats/commits.

## 4. Vercel configuration

In the existing project (internnova-three.vercel.app), go to Settings > Build and Deployment. Set Framework Preset to **FastAPI** (or re-import the clean repository if Vercel does not detect the framework); root directory is the directory with `app.py` and `requirements.txt`. Disable custom Build Command, Install Command and Output Directory overrides, particularly the previous `public` output directory override. Remove any old catch-all rewrites that send API requests to HTML. `vercel.json` contains the framework preset and cron definition; it does not need a manual static rewrite. Vercel serves `public/` assets and routes the FastAPI app.

Project Settings > Environment Variables (Production):

| Name | Value |
|---|---|
| DATABASE_URL | Supabase transaction pooler connection string, port 6543 |
| APP_BASE_URL | https://internnova-three.vercel.app (update if your domain differs) |
| AUTH_PROVIDER | local (matches uploaded app) |
| CERTIFICATE_FEE_PAISE | Actual amount in your Google Form, in paise; internal only. Old .env used 100. Do not leave blank or zero if verification is required. |
| CRON_SECRET | Generate a random 32-byte secret (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| BREVO_API_KEY | Your valid/rotated key |
| BREVO_SENDER_EMAIL | Your verified sender |
| GEMINI_API_KEY | Your valid/rotated key (optional AI) |
| GEMINI_MODEL | Your existing supported model (optional AI) |
| YOUTUBE_API_KEY | Your valid/rotated key (optional YouTube discovery) |
| AUTO_APPROVE_APPLICATIONS | true or false (migrated DB settings take precedence) |
| AUTO_APPROVE_TASKS | true or false (migrated DB settings take precedence) |
| GITHUB_TOKEN | Optional, scoped read-only token for repository checks |

No `YOUPI_*`, `SUPABASE_ANON_KEY` or `SUPABASE_URL` needed for the PostgreSQL connection and existing local auth. Admin credentials are created/migrated by the setup script, not automatically seeded by every cloud invocation. Never expose the database URL to the browser.

## 5. Deploy and verify

Deploy the latest commit to production after environment variables are set. Open:
- https://internnova-three.vercel.app/api/health : JSON, version 0.8.0, backend fastapi.
- https://internnova-three.vercel.app/api/ready : JSON, ok true, database postgresql.
- https://internnova-three.vercel.app/api/config : JSON catalogue, manual payment form URL, no public fee field.
- https://internnova-three.vercel.app/ : home page. Sign in, apply, download offer letter, submit tasks, approve from admin, complete a test manual payment, claim a certificate and verify public QR. Check database persistence after redeployment. Do not mark real payments as paid without bank reconciliation. Check Brevo logs for actual delivery. Test signature and logo appearance in generated PDFs.

If health is 404, Vercel is still deploying static-only or wrong root/commit. If health works but ready/config is 503, check DATABASE_URL, schema setup, APP_BASE_URL and internal fee. If health reports an older version, redeploy latest commit. Environment variable changes require redeployment. For `/api/config` 503, consult function logs (no credential values printed). If deploying previews, use a separate test database and configure APP_BASE_URL for that exact preview host; production origin protection intentionally blocks unrelated origins.

## 6. Scheduled approvals and email retries

`/api/cron/maintenance` is GET-only and requires `Authorization: Bearer <CRON_SECRET>`. Vercel cron supplies the header. The included `0 3 * * *` schedule is daily for noncommercial Hobby testing. It processes at most two due reviews and two emails per invocation, and does not approve before 72 hours. With a daily schedule or backlog, approval can take longer than 72 hours. For commercial operation use a suitable Vercel plan (Hobby is noncommercial), change schedule to `*/15 * * * *` on a plan supporting that cadence, or call the endpoint from your existing authorized n8n scheduler. Do not expose the secret in client code. Direct milestone notifications are attempted after the database commit during the request; remaining pending messages can be retried from Admin or scheduled maintenance. Provider timeouts can make delivery ambiguous, so check Brevo records before retrying. Scheduled automation is not continuous.

## 7. Local mode / tests

For SQLite local mode, leave DATABASE_URL unset, copy your private `.env` from the original project into the local-only working directory (not Git), keep APP_BASE_URL as localhost, and use `python server.py --port 8765`. To preview the FastAPI wrapper with a local SQLite database, initialize it first (`python -c "import server; server.init()"`), then `python -m uvicorn app:app --port 8765` with APP_BASE_URL set to the local origin. Stop the old listener before starting either server. Use a separate test database and mock providers for tests; never point tests at production. `pip install -r requirements-dev.txt`, then `python -m unittest discover -s tests`; JS tests use `node tests/<test>.cjs`.
