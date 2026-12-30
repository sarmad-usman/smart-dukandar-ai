# Deploying Smart Dukandar AI (free options)

The API ships as one Docker image (`backend/Dockerfile`): Python 3.13, uvicorn, non-root user, health check on
`GET /health`. It listens on `$PORT` (default 8000), so Render, Railway and Fly work without changes.

> **Where the data lives.** By default the app stores data in a SQLite file (`DUKANDAR_DB`). Set `DATABASE_URL` to a
> Postgres (Supabase) connection string to use PostgreSQL instead; the test suite passes on both. On hosts with an
> ephemeral disk (Hugging Face free Spaces, Render free) a SQLite file is wiped on every restart, so use Supabase there.

## Environment variables

| Variable | Required | Meaning |
|---|---|---|
| `DUKANDAR_SECRET` | yes | Signs login tokens. 32+ random characters: `python -c "import secrets;print(secrets.token_urlsafe(48))"`. The built-in default is for local use only. |
| `GEMINI_API_KEY` | for voice | Gemini 2.5 Flash (free key from Google AI Studio). |
| `GROQ_API_KEY` | for voice | Groq Whisper large-v3 (speech to text) and Llama fallback. |
| `DUKANDAR_DB` | no | SQLite path. Keep it on a persistent volume, e.g. `/data/dukandar.db`. |
| `DUKANDAR_CORS` | no | Comma separated browser origins allowed to call the API, e.g. `https://your-app.vercel.app`. |
| `DUKANDAR_WA_PROVIDER` | no | `link` (default): the app builds a WhatsApp link the shopkeeper taps. |
| `DUKANDAR_LOG_LEVEL` | no | `INFO` (default), `DEBUG`, `WARNING`. |

Logs are JSON lines on stdout. Phone numbers, CNICs, emails, tokens and passwords are masked, and request bodies
and query strings are never logged. Every response carries an `X-Request-ID` header.

## Before the first real user

1. Set `DUKANDAR_SECRET` to a fresh random value.
2. **Do not run `python -m scripts.seed` in production.** It creates demo logins (`admin` / `admin12345`,
   `madina01` / `demo12345`). If you ran it, change those passwords or delete the accounts.
3. Set `DUKANDAR_CORS` to your real frontend URL only.
4. Serve over HTTPS only (all three hosts below do this by default).
5. Decide how you back up the database file (see Backups).
6. Verify: `curl https://YOUR-API/health` returns `{"status":"ok"}`.

## Run it yourself with Docker (local or any VPS)

    cd backend
    cp .env.example .env        # fill in the keys and DUKANDAR_SECRET
    docker compose up --build   # API on http://localhost:8000, data in the dukandar-data volume

The image and compose file have not been built on the machine where they were written (no Docker daemon or network
there). CI builds the image and polls `/health` on every push; check that job before trusting the files.

## Fly.io (persistent volume)

Fly volumes survive restarts and redeploys. Check Fly's current free allowance and pricing before relying on it.

    cd backend
    fly launch --no-deploy                  # accept the Dockerfile, internal port 8000
    fly volumes create dukandar_data --size 1
    # in fly.toml add:
    #   [mounts]
    #     source = "dukandar_data"
    #     destination = "/data"
    fly secrets set DUKANDAR_SECRET=... GEMINI_API_KEY=... GROQ_API_KEY=... DUKANDAR_CORS=https://your-frontend
    fly deploy

Use exactly one machine: SQLite on a volume cannot be shared by two machines.

## Railway (persistent volume)

New project, deploy from the GitHub repo, set **Root Directory** to `backend` (Railway picks up the Dockerfile).
Add a **Volume** mounted at `/data`, add the variables above, and set the health check path to `/health`.
Check Railway's current free credit before relying on it.

## Render

Create a **Web Service**, runtime Docker, root directory `backend`, health check path `/health`, and add the
variables above. Be aware of two things on the free plan: the disk is **ephemeral** (data loss, see the warning at
the top) and free services normally spin down when idle, so the first request after a quiet period is slow.
A persistent disk is a paid feature. Use Render for demos with throwaway data, or together with Supabase.

## Supabase Postgres

Supabase gives a free hosted Postgres that survives redeploys. Set `DATABASE_URL` to the **Session pooler** connection
string (Project Settings > Database). The app then uses Postgres through a connection pool (`DUKANDAR_DB_POOL`, default 32)
and creates the schema on start-up. The test suite passes on SQLite and on a local PostgreSQL 16. It has not been run
against a real Supabase project, so open the app once after connecting and check a sale and a customer.

## Frontend

The React app is a static build: host it on Vercel, Netlify or Cloudflare Pages, point its API base URL at the
backend, and add that site's origin to `DUKANDAR_CORS`.

## Backups (SQLite)

Take a consistent copy while the app is running, then store it somewhere other than the same disk:

    sqlite3 /data/dukandar.db ".backup '/data/backup-$(date +%F).db'"

Test a restore at least once before the release. Export CSVs (`/export/sales.csv` and friends) are a second,
human-readable safety net.

## Free hosts and the database

Hosts with an ephemeral disk (Hugging Face free Spaces, Render free) lose a SQLite file on every restart. Use Supabase
there. The Postgres adapter lives in `backend/app/db.py` (`?` placeholders translated to `%s`, `AUTOINCREMENT` to `SERIAL`,
`lastrowid` via `RETURNING id`).
