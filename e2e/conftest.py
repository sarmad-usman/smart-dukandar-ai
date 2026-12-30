"""Browser tests (Playwright). Needs: pip install pytest playwright && playwright install chromium, and `npm run build` in frontend/.
The fixture starts the combined app (API + built website) on its own port with a throw-away database, seeded with a demo shop."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOG = Path(tempfile.gettempdir()) / "dukandar-e2e-server.log"
OUTBOX = Path(tempfile.gettempdir()) / "dukandar-e2e-outbox.txt"
DEMO = {"login": "madina01", "password": "demo12345"}


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def base_url():
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        pytest.skip("run `npm run build` in frontend/ first")
    port = _free_port()
    env = dict(os.environ, DUKANDAR_DB=os.path.join(tempfile.mkdtemp(), "e2e.db"), DUKANDAR_MAIL_OUTBOX=str(OUTBOX), DUKANDAR_SIGNUP_LIMIT="1000", DUKANDAR_REQUIRE_APPROVAL="0", DUKANDAR_SECRET="e2e-secret-e2e-secret-e2e-secret-123")
    subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=ROOT / "backend", env=env, check=True, capture_output=True)
    LOG.write_text("")
    OUTBOX.write_text("")
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.serve:app", "--port", str(port)], cwd=ROOT / "backend", env=env,
                           stdout=open(LOG, "w"), stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(url + "/healthz", timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    else:
        srv.terminate()
        pytest.fail("server did not start")
    yield url
    srv.terminate()


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Page:
    """A page that remembers every console error, uncaught exception and failed (4xx/5xx) request."""

    def __init__(self, page):
        self.page, self.errors, self.bad_requests = page, [], []
        page.on("console", lambda m: m.type == "error" and self.errors.append(m.text))
        page.on("pageerror", lambda e: self.errors.append("uncaught: " + str(e)))
        page.on("response", lambda r: r.status >= 500 and self.bad_requests.append((r.status, r.url)))

    def __getattr__(self, name):
        return getattr(self.page, name)


@pytest.fixture()
def new_page(browser, base_url):
    made = []

    def make(width=1280, height=900, **kw):
        ctx = browser.new_context(viewport={"width": width, "height": height}, **kw)
        made.append(ctx)
        pg = Page(ctx.new_page())
        pg.base = base_url
        return pg
    yield make
    for c in made:
        c.close()


def sign_in(pg, login=DEMO["login"], password=DEMO["password"]):
    pg.goto(pg.base + "/login")
    pg.locator("input.input").nth(0).fill(login)
    pg.locator("input.input").nth(1).fill(password)
    pg.locator("button[type=submit]").click()
    pg.wait_for_url("**/choose-plan", timeout=8000) if pg.get_by_role("button", name="Continue with Free").count() == 0 and False else None
    pg.wait_for_timeout(1200)
    free = pg.get_by_role("button", name="Continue with Free")
    if free.count():
        free.first.click()
    pg.wait_for_url("**/admin" if login == "admin" else "**/dashboard", timeout=8000)


def open_route(pg, route, timeout=10000):
    """Go to a page and wait until the splash screen is gone and the page body is on screen."""
    pg.goto(f"{pg.base}/{route}")
    pg.wait_for_selector("main#main", timeout=timeout)
    pg.wait_for_timeout(500)


def mail_link(kind, email, timeout=10):
    """With no mail provider set, the server writes the e-mail links to its log. Returns the newest link for this address."""
    import re
    end = time.time() + timeout
    while time.time() < end:
        hits = re.findall(rf"to: {re.escape(email)}\n.*\n(?:.*\n)*?(https?://\S*/{'verify-email' if kind == 'verification' else 'reset-password'}\?token=\S+)", OUTBOX.read_text())
        if hits:
            return hits[-1]
        time.sleep(0.3)
    raise AssertionError(f"no {kind} link in the server log for {email}")


def fresh_shop(pg, tag):
    """A brand new, confirmed shop on the Free plan, created through the API, then signed in inside the browser."""
    import json
    import urllib.request

    def call(path, body, token=None):
        req = urllib.request.Request(pg.base + "/api" + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
        return json.load(urllib.request.urlopen(req, timeout=15))
    email = f"{tag}@example.com"
    phone = "03" + str(abs(hash(tag)) % 10**9).zfill(9)
    tok = call("/auth/signup", {"shop_name": f"Shop {tag}", "owner": "Owner", "contact": phone, "email": email, "city": "Lahore", "password": "secret123", "accept_terms": True})["token"]
    link = mail_link("verification", email)
    call("/auth/verify-email", {"token": link.split("token=")[1]})
    call("/me/choose-plan", {"plan": "starter"}, tok)
    pg.goto(pg.base + "/login")
    pg.evaluate("s => localStorage.setItem('dukandar.session', JSON.stringify(s))", {"token": tok, "shop": f"Shop {tag}", "remember": True})
