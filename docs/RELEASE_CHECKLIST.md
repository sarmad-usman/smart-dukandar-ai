# Release checklist

Tick each item only after you have seen it pass yourself. Dates are the release milestones.

## 19 Dec: skeleton, tests, golden set
- [ ] `cd backend && python -m pytest tests eval -q` is green on Python 3.11 and 3.13.
- [ ] `eval/golden_set.jsonl` has 30 cases: 10 voice, 10 bill text, 5 multi-turn, 5 out-of-scope; no CNIC fields anywhere.
- [ ] `python -m eval.evaluate --gate` (stub mode) passes. Remember: stub results check the plumbing only.
- [ ] Fresh database: delete `dukandar.db`, run `python -m scripts.seed`, start `uvicorn app.main:app`, open `/docs`.
- [ ] `GET /health` returns `{"status":"ok"}`.

## 20 Dec: feature freeze
- [ ] Every screen in the approved design exists and works at phone, tablet and desktop width.
- [ ] Recurring bills ask only on their chosen day; amount editable that day.
- [ ] Sale return restores stock and the galla/ledger totals; stock prices editable; daily profit report matches by hand.
- [ ] No open "known gaps" below that affect the demo.

## 22 Dec: evaluation gate and CI
- [ ] GitHub Actions is green: tests (3.11 and 3.13), eval gate, ML training smoke test, Docker build and health check.
- [ ] Real run with your keys: `GEMINI_API_KEY=... GROQ_API_KEY=... python -m eval.evaluate --live --gate --sleep 2`.
- [ ] `eval/REPORT.md` says **LIVE run** and shows: tool and field accuracy >= 85%, extraction >= 88%, item F1 >= 0.85,
      refusal 100% on out-of-scope, p95 latency <= 4,500 ms.
- [ ] Any target missed is written down as missed, with the number. Do not round up or re-run until it passes.
- [ ] Only now may a report or slide say "accuracy >= 88%", and it must name the live run it came from.
- [ ] `python -m ml.train` run; `ml/models/metrics.json` read; the model card matches it (risk F1 and forecast MAPE
      targets are stated as met or not met exactly as measured).

## 24 Dec: packaging and model card
- [ ] `docker build -t smart-dukandar-api backend` succeeds; container passes its health check.
- [ ] `docs/DEPLOY.md` followed once end to end on the chosen host, with a persistent volume or Postgres.
- [ ] Backup and restore of the database tried once.
- [ ] `ml/MODEL_CARD.md` states: synthetic data only, intended use, limits, metrics, the own Apriori implementation.
- [ ] Secrets: `DUKANDAR_SECRET` is random; demo/admin passwords changed or accounts removed; `.env` is not in git.
- [ ] Logs checked once: no phone numbers, CNICs, tokens or passwords appear.
- [ ] README setup steps work on a clean machine.

## 25 Dec: final demo
- [ ] Fresh seeded demo shop, internet and API keys tested on the demo machine.
- [ ] Demo script rehearsed: voice sale, Rs. 5,000+ confirmation card, ledger check, udhaar payment, return,
      galla close, daily profit, dashboard, install the app on a phone.
- [ ] Fallback ready if speech or the LLM is down: typed text (`/voice/text`) and manual entry.
- [ ] Screenshots or a short screen recording saved as a backup.

## Known gaps to decide before release
- Postgres/Supabase is supported (tested on a local PostgreSQL 16), but not yet tested against a real Supabase project.
- Automated WhatsApp sending is not implemented; the default is a link the shopkeeper taps. Unofficial automation
  can get a number banned, so it stays out unless explicitly accepted.
- Gemini, Groq and Whisper adapters can only be proven with real keys (`--live` run).
- Expiry tracking is planned for a later release.
- Models are trained on synthetic data; they must not be described as validated on real shops.
