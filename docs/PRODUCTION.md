# Going live: honest checklist

**Verdict:** ready for a closed pilot (a few shops you know), after the "Must do" list below. It is not yet ready for open public launch.

## Must do before real shops use it
1. **Permanent database.** A free Hugging Face Space loses its disk on restart. Use Supabase Postgres (`DATABASE_URL`). The code is tested on a local Postgres 16 (full test suite passes), but not yet on real Supabase.
2. **Secrets** (Space secrets, never in the repo): `DUKANDAR_SECRET` (long random), `DUKANDAR_APP_URL`, `DUKANDAR_CORS`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `BREVO_API_KEY` + `MAIL_FROM`.
3. **Try everything once with real keys:** one signup with a real e-mail (confirmation link arrives), one forgot-password, one voice entry in Urdu. These were tested only against local fakes.
4. **AI model names.** Google retires model names often (the old `gemini-2.5-flash` was reported to give "no longer available" errors in 2026). The app now reads `GEMINI_MODELS` (a comma list, first working name is used) and `GROQ_LLM_MODEL`. Check the current names in Google AI Studio and Groq console before launch.
5. **Privacy.** On Google's free Gemini tier, prompts may be used to improve Google's products. Customer names and amounts go into those prompts. For real shops use the paid Gemini tier, or set only `GROQ_API_KEY` (Groq says it does not train on your data). The app now has generic Terms and Privacy pages and a consent box at sign-up; they describe what the software does, so have a lawyer review them before public launch.
6. **Backups.** Run `python scripts/backup.py --keep 14` on a schedule and keep a copy off the server. Test one restore. See `docs/BACKUP.md`.
7. **Uptime.** Free Spaces sleep when idle. Use a free uptime pinger, and expect a slow first request.

## Now built in (added in v1.1)
- Server time zone is Pakistan time (`DUKANDAR_TZ`, set to `system` to turn it off), so the shop's day does not roll over at 5 am.
- Sign out everywhere, and a password change or reset ends every other login. Login history on the Security page.
- Sign-up limit per connection (`DUKANDAR_SIGNUP_LIMIT`, default 5 an hour) and a required terms box (`DUKANDAR_REQUIRE_TERMS=0` turns it off for tests).
- Duplicate-sale protection: Confirm and save sends an Idempotency-Key, so a double tap or a retry on a bad network records one sale.
- Download all data (zip of CSV files), delete account, change e-mail with a confirmation link.
- Help page with FAQ and a feedback form that reaches the admin; admin overview numbers and a yes/no system status.
- `GET /api/health/ready` for an uptime monitor (checks the database), `scripts/backup.py`, and automatic cleanup of old technical logs.

## Rolling out v1.1 safely
1. **Back up first** (`python scripts/backup.py`). The new version adds columns and tables by itself at start (schema version 7: `token_ver`, terms and pending e-mail columns, `login_events`, `feedback`, `idempotency_keys`). Nothing is removed or renamed.
2. **Secrets:** `DUKANDAR_SECRET` must be 32 or more random characters. On a Hugging Face Space, with `DATABASE_URL` set, or with `DUKANDAR_ENV=production`, the app now refuses to start without it (before, it silently used a published default key, which would let anyone forge a login). Set it before deploying.
3. Optional settings: `DUKANDAR_SIGNUP_LIMIT` (default 5 an hour per connection), `DUKANDAR_TZ`, `DUKANDAR_REQUIRE_TERMS`.
4. **After deploy:** open `/api/health/ready` (200), sign up once, check the confirmation mail, make one sale and press confirm twice (one sale only), open Settings, Security and data.
5. **Alerts to set** on your uptime monitor: `/api/health/ready` not 200 for 2 minutes; Admin overview "AI errors" above 5 percent of requests; free Groq limit close to the daily cap.
6. **Rollback:** deploy the previous version and, if data looks wrong, restore the backup (`docs/BACKUP.md`). The old code ignores the new columns and tables. Login tokens issued by v1.1 carry an extra field that the old version ignores, so nobody is locked out, but "sign out everywhere" then stops working until you upgrade again.

## Still not built
- Offline sales queue (sales need a connection), real online payments for paid plans, SMS or WhatsApp sending from the server (the app only opens a WhatsApp link), two-factor login, a full audit trail of who changed what, role permissions for staff (every login is the owner), Urdu text inside PDFs, error monitoring such as Sentry.

## Known limits (not bugs)
- No limit on how fast new accounts are created; login limit is per server process.
- Login token lives in browser storage.
- Urdu text in PDFs prints as `?`.
- Load tested at 300 users on a laptop, not on Hugging Face's free CPU.

## What the AI costs
Only voice and typed-sentence understanding use outside AI. The forecast, risk, anomaly, segment, price and basket models run on your own server with no API.
- **Speech (Groq Whisper).** Free plan limits are per organisation, not per shop: about 20 requests per minute, 2,000 per day, 7,200 audio seconds per hour. All your shops share them. Paid is about $0.111 per audio hour for large-v3 ($0.04 for turbo), with a 10 second minimum per request. One 5 to 8 second voice entry is billed as 10 seconds, so about $0.0003. Even 5,000 voice entries a month is roughly $1.5.
- **Understanding (Gemini or Groq Llama).** Each call sends the shop's item and customer lists, so it uses a few thousand tokens. Per-token prices change; read the current price on the Gemini pricing page and multiply by the token numbers shown in each shop's usage card.
- So: free tiers are enough for a pilot of roughly 20 to 50 active shops (the per minute limit is reached first when many speak at once). Beyond that the paid cost is small compared with the plan prices (Rs. 2,500 to 6,000), but check it with the real token numbers.

## Running without any outside AI
- Everything except voice already works without it (forms, buttons, reports, all ML models).
- Same-quality voice without an API is not possible on free hosting. Self-hosting Whisper large-v3 needs a GPU (costs more than the API at this size). Small Whisper models run on CPU but understand Urdu and Punjabi much worse.
- A middle path (not built yet): a rule-based parser for simple typed or spoken sentences, so the basics work when the API is down or the limit is reached.

## Real usage numbers
Plan page, "Your usage this month": voice entries against the plan limit (for example 38 of 50), AI tokens, average speed, service errors, requests per day and the latest calls. The server writes these numbers on every call (`usage_events` table), the counter restarts on the 1st of each month, and a call that failed because the AI service was down is not counted against the shop. The admin page shows every shop's voice entries and tokens for the month.

## Super admin approval
- Production default: new sign-ups wait for approval (`DUKANDAR_REQUIRE_APPROVAL=1`). Change the seeded admin password (`admin12345`) before going online.
