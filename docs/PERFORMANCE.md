# Load, memory and crash testing

Measured on a 2 vCPU / 8 GB Linux machine (Hugging Face free hardware is 2 vCPU / 16 GB), one uvicorn process, the combined
API + frontend app (`uvicorn app.serve:app`), seeded demo shop. Workload: 75% reads over 12 endpoints (dashboard, ML cards, lists,
reports), 15% static page loads, 10% writes (expenses). Reproduce with:

    cd backend
    python -m scripts.seed
    uvicorn app.serve:app --port 7860 &
    python -m scripts.loadtest --seconds 10 --pid <uvicorn pid>
    python -m scripts.soak --pid <uvicorn pid> --seconds 90 --users 50

## Results (SQLite)
| Virtual users | Requests/s | p50 | p95 | Errors |
|---|---|---|---|---|
| 10 | 217 | 12 ms | 51 ms | 0 |
| 50 | 255 | 160 ms | 383 ms | 0 |
| 150 | 218 | 743 ms | 1.1 s | 0 |
| 300 | 167 | 1.6 s | 3.0 s | 0 |

## Results (PostgreSQL 16 through the connection pool)
| Virtual users | Requests/s | p50 | p95 | Errors |
|---|---|---|---|---|
| 10 | 156 | 21 ms | 136 ms | 0 |
| 50 | 170 | 251 ms | 621 ms | 0 |
| 150 | 131 | 1.3 s | 1.8 s | 0 |
| 300 | 93 | 2.4 s | 4.3 s | 0 |
Postgres was a local server, so real Supabase network latency will add to these numbers.

## Memory
- Idle process: about 66 MB; with all ML models loaded and warm: about 220 MB.
- 90 second soak at 50 users (28,000 requests): memory stayed flat (growth 0.2 MB), threads and file descriptors stable, 0 errors.
- Under 300 users memory rises by about 50 MB (thread stacks) and returns to a stable level.

## Problems found and fixed during these tests
1. Throughput was only about 17 requests per second: every ML request re-read 80 model files from disk and ran random forests
   with a thread pool. Models are now cached in memory (reloaded automatically when a file changes), run single-threaded,
   are warmed at start-up, and ML responses are cached for 60 seconds. Result: roughly 15 times more requests per second.
2. Race condition: 40 simultaneous sales of an item with stock 10 were all accepted. Stock is now decremented with one
   guarded UPDATE (`stock >= qty`), so exactly 10 succeed and stock never goes below zero (test: `tests/test_concurrency.py`,
   `scripts/loadtest.py`).
3. On Postgres every request opened a new connection and failed with HTTP 500 above about 100 users. A connection pool
   (`DUKANDAR_DB_POOL`, default 32) is now used.
4. A pool deadlock appeared under bursts (all worker threads waiting for a connection while the requests holding the
   connections waited for a thread). An admission gate now lets in at most pool size minus 4 requests at once; extra requests
   queue instead of failing.

## Limits to know
- One process serves one machine's CPU. Beyond about 300 simultaneous users latency rises (requests queue) but nothing fails.
  For more, run several workers behind a proxy; note that the ML response cache is per process.
- Supabase free direct connections are limited (about 60). Use the pooler connection string and keep `DUKANDAR_DB_POOL` below your plan's limit.
- Hugging Face free Spaces sleep after inactivity; the first request after sleep takes about 30 s to start the container.
- The real Docker image build and a test against a real Supabase project have not been run.
