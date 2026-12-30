"""Memory-leak soak: python -m scripts.soak --pid PID --seconds 90 --users 50  (server must be running and seeded)."""
import argparse, asyncio, time
from scripts.loadtest import login, worker, rss_mb


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:7860")
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--seconds", type=int, default=90)
    ap.add_argument("--users", type=int, default=50)
    a = ap.parse_args()
    import httpx, psutil
    async with httpx.AsyncClient(base_url=a.url, timeout=30) as c:
        h = await login(c)
    lat, errs, writes = [], [], []
    stop = time.time() + a.seconds
    tasks = [asyncio.create_task(worker(a.url, h, stop, lat, errs, writes)) for _ in range(a.users)]
    p = psutil.Process(a.pid)
    samples = []
    while time.time() < stop:
        await asyncio.sleep(15)
        samples.append(rss_mb(a.pid))
        print(f"t+{len(samples)*15:3d}s rss={samples[-1]}MB threads={p.num_threads()} fds={p.num_fds()} requests={len(lat)} errors={len(errs)}")
    await asyncio.gather(*tasks)
    growth = samples[-1] - samples[1] if len(samples) > 2 else 0
    print(f"RSS growth after warm-up: {growth:.1f} MB over {a.seconds}s; errors={len(errs)}; requests={len(lat)}")
    print("RESULT:", "PASS" if growth < 60 and not errs else "CHECK")

asyncio.run(main())
