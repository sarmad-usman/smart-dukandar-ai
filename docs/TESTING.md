# Testing guide

## What is automated

| Layer | Command (from folder) | What it checks |
|---|---|---|
| API and logic | `cd backend && python -m pytest tests -q` | Accounts, plans, stock, reports, ML (after you train) |
| E-mail links | same, file `tests/test_email_links.py` | Confirm and reset links: once, expiry, forged, no account leak, rate limit |
| Voice language | same, files `tests/test_voice_lang.py`, `tests/test_adapters.py` | Chosen speech language and shop names reach the transcriber |
| Stock value, start of day | same, file `tests/test_stock_value.py` | Optional records, validation, privacy |
| PDFs | same, file `tests/test_pdfs.py` | Bill, daily and profit PDFs, long bills, odd text, privacy |
| Security | same, file `tests/test_security_audit.py` | Login required, fake tokens, shop isolation, SQL injection, XSS text, hostile input, rate limit, headers |
| Browser | `cd frontend && npm run build`, then `cd ../e2e && python -m pytest -q` | Signup, duplicate account, plans, every page, every button, sidebar, 7 screen sizes, Urdu RTL, offline, server error, page speed |
| Load | `cd backend && python scripts/loadtest.py` | 300 users at once (results in `docs/PERFORMANCE.md`) |
| Memory | `cd backend && python scripts/soak.py` | Memory stays flat over a long run |

Browser tests need `pip install pytest playwright` and `playwright install chromium`. They start their own server and database, so your real data is never touched. The full browser run takes about 10 minutes.

Manual list: `docs/Manual_Test_Checklist.xlsx` (every page, button and validation, with a Status column).

### Added with the account and reliability work

- `backend/tests/test_account.py`: Pakistan time, sign out everywhere, password change and reset ending old logins, login
  history, terms and sign-up throttle, e-mail change, data export (own data only), account delete (every table checked,
  other shops untouched, a test fails if a new table with `shop_id` is not covered by the delete), feedback, health and admin
  numbers, housekeeping, duplicate-sale protection (same key, failed request, per shop, in-flight request) and the backup script.
- `e2e/test_ui.py`: terms and privacy pages, consent box, Security page (sign out everywhere, export, delete), Help and
  feedback, double tap on Confirm and save, admin overview.
- The suite runs on SQLite and on Postgres (`DUKANDAR_TEST_PG=...`); the Postgres run found a real bug (an INSERT into a table
  without an id column) that SQLite did not show.

### Hardening pass (second audit)
Found and fixed: a published default signing key was used when `DUKANDAR_SECRET` was missing (P0, now refuses to start on a real deployment); voice uploads were read whole before the size check (P1, now read in pieces and refused at 10 MB with 413); customer lists asked the database once per customer (P2, now one grouped query). Parallel tests prove that eight simultaneous sales of three items sell exactly three, and that one tap sent eight times records one sale, on SQLite and on Postgres.

## Tools for memory leaks
- **Chrome DevTools, Memory tab**: take a snapshot, use the app for 10 to 15 minutes (open every page, add and delete records), force garbage collection, take a second snapshot, compare. A heap that keeps growing means a leak.
- **Chrome DevTools, Performance monitor**: watch JS heap, DOM nodes and event listeners while you move between pages. They should come back down.
- **Backend**: `scripts/soak.py` (already done, flat), `psutil` to watch process memory, `tracemalloc` to find which line allocates.

## Tools for speed
- **Lighthouse** (Chrome DevTools, Lighthouse tab, Mobile): look at LCP, TBT, CLS.
- **Chrome DevTools Network tab**: throttle to Slow 3G and check the loading states.
- **Locust** or **k6** for heavier load than `loadtest.py`.
- **Postgres**: `EXPLAIN ANALYZE` and `pg_stat_statements` for slow queries.

## Findings fixed during this audit
1. Very large ids in a URL (for example `/sales/99999999999999999999`) returned a 500 error. Now 422.
2. No limit on wrong passwords. Now 10 wrong tries per 5 minutes per user and address.
3. No security headers. Added nosniff, referrer policy, permissions policy, CSP frame-ancestors.
4. Recording voice and leaving the page kept the microphone on and sent the audio. Fixed.
6. Accounts could be used without proving the e-mail. Now a confirmation link is required, and forgot password works by e-mail link.
5. If the connection dropped while a page file was loading, the whole screen went blank. Added an error screen with a Try again button.

7. On Postgres, a text value containing the NUL character crashed the login with a 500 error. It is now dropped before saving.

Test totals at the last run: see the end of this chapter list; run the commands above to reproduce.

## Known gaps
- No limit on how fast new accounts can be created.
- The login limit is per server process, so with several servers it is weaker.
- The login token is kept in browser storage, so a cross-site scripting bug would expose it (none found).
- Sending real e-mail (Brevo or Gmail) is untested here; add your own keys and try one signup.
- Urdu text inside PDFs prints as ? (the PDF library does not shape Urdu). Use Roman Urdu item names for bills.
- Voice in Urdu, Punjabi and other languages is built and tested up to the call to the speech service. How well real speech is understood depends on Groq Whisper and your microphone and can only be judged with a real key and real voices.
- Not verified: Docker build, real Groq or Gemini keys, real Supabase, live Hugging Face deploy, Safari and Firefox, real phones.
- Voice recording and the Install button need a real device.

## New in this version
- Approval flow, suspended, blocked and deleting states, admin pages, supplier bills with goods, entry edits: covered by backend/tests/test_admin_system.py and e2e/test_ui.py.
