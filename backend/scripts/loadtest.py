"""Load, memory and race test. Usage: python -m scripts.loadtest [--url http://127.0.0.1:7860] [--seconds 15] [--pid PID]
Runs against a RUNNING server seeded with `python -m scripts.seed` (login madina01 / demo12345)."""
import argparse, asyncio, random, statistics, time
import httpx

READS = ["/api/dashboard", "/api/customers", "/api/inventory", "/api/stock", "/api/galla/today", "/api/reports/daily",
         "/api/insights/risk", "/api/ml/sales-forecast", "/api/ml/anomalies", "/api/ml/segments", "/api/me", "/api/recurring/due"]


def rss_mb(pid):
    if not pid:
        return None
    import psutil
    p = psutil.Process(pid)
    return round(sum(c.memory_info().rss for c in [p, *p.children(recursive=True)]) / 1048576, 1)


async def login(c):
    r = await c.post("/api/auth/login", json={"login_id": "madina01", "password": "demo12345"})
    r.raise_for_status()
    return {"authorization": "Bearer " + r.json()["token"]}


async def worker(base, h, stop, lat, errs, writes):
    async with httpx.AsyncClient(base_url=base, headers=h, timeout=30) as c:
        while time.time() < stop:
            roll = random.random()
            t = time.perf_counter()
            try:
                if roll < 0.10:
                    r = await c.post("/api/tools/run", json={"tool": "log_expense", "args": {"category": "other", "amount": 10, "note": "load"}})
                    writes.append(r.status_code)
                elif roll < 0.25:
                    r = await c.get("/")
                else:
                    r = await c.get(random.choice(READS))
                lat.append((time.perf_counter() - t) * 1000)
                if r.status_code >= 500 or (r.status_code >= 400 and r.status_code != 429):
                    errs.append((r.request.url.path, r.status_code))
            except Exception as e:
                errs.append(("EXC", type(e).__name__))
            await asyncio.sleep(random.uniform(0.0, 0.05))


async def phase(base, h, users, seconds, pid):
    lat, errs, writes = [], [], []
    before = rss_mb(pid)
    stop = time.time() + seconds
    t0 = time.time()
    await asyncio.gather(*[worker(base, h, stop, lat, errs, writes) for _ in range(users)])
    el = time.time() - t0
    lat.sort()
    q = lambda p: round(lat[min(len(lat) - 1, int(len(lat) * p))], 1) if lat else None
    print(f"users={users:4d} req={len(lat):6d} rps={len(lat)/el:7.1f} p50={q(.5)}ms p95={q(.95)}ms p99={q(.99)}ms max={round(max(lat),1) if lat else None}ms "
          f"errors={len(errs)} rss={before}->{rss_mb(pid)}MB")
    if errs:
        print("   sample errors:", errs[:5])
    return len(errs)


async def race(base, h, n=40):
    """n simultaneous sales of the SAME item whose stock is only 10: stock must never go negative."""
    async with httpx.AsyncClient(base_url=base, headers=h, timeout=30) as c:
        items = (await c.get("/api/inventory")).json()
        items = items if isinstance(items, list) else items.get("items", items)
        it = items[0]
        r0 = await c.post(f"/api/stock/{it['id']}/adjust", json={"delta": 10 - it["stock"], "reason": "count_correction"})
        assert r0.status_code == 200, r0.text
        body = {"tool": "record_sale", "args": {"items": [{"name": it["name"], "qty": 1}], "kind": "cash"}}
        rs = await asyncio.gather(*[c.post("/api/tools/run", json=body) for _ in range(n)])
        ok = sum(1 for r in rs if r.status_code == 200 and r.json().get("sale_id"))
        inv = (await c.get("/api/inventory")).json()
        inv = inv if isinstance(inv, list) else inv.get("items", inv)
        after = [i for i in inv if i["id"] == it["id"]][0]["stock"]
        print(f"race: {n} concurrent sales, stock was 10 -> accepted={ok}, final stock={after} (must be >= 0 and accepted <= 10)")
        return after is not None and after >= 0 and ok <= 10


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:7860")
    ap.add_argument("--seconds", type=int, default=15)
    ap.add_argument("--pid", type=int, default=0)
    a = ap.parse_args()
    async with httpx.AsyncClient(base_url=a.url, timeout=30) as c:
        h = await login(c)
    bad = 0
    for users in (10, 50, 150, 300):
        bad += await phase(a.url, h, users, a.seconds, a.pid)
    ok = await race(a.url, h)
    print("RESULT:", "PASS" if bad == 0 and ok else f"ISSUES errors={bad} race_ok={ok}")

if __name__ == "__main__":
    asyncio.run(main())
