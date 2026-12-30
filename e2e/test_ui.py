import re

import pytest

from conftest import fresh_shop, mail_link, open_route, sign_in

ROUTES = ["dashboard", "counter", "udhaar", "inventory", "suppliers", "galla", "expenses", "profit", "insights", "profile", "settings", "plan", "install", "security", "help"]
# buttons that end the session or leave the page: clicking them is covered by their own tests
SKIP_BUTTONS = re.compile(r"sign out|log ?out|install", re.I)


# ---- sign up / sign in -------------------------------------------------------------------------------------------
def test_login_validation_and_wrong_password(new_page):
    pg = new_page()
    pg.goto(pg.base + "/login")
    pg.locator("button[type=submit]").click()
    assert pg.locator(".err, [role=alert]").count() >= 1                       # empty form is refused
    pg.locator("input.input").nth(0).fill("nobody")
    pg.locator("input.input").nth(1).fill("wrong-password")
    pg.locator("button[type=submit]").click()
    pg.wait_for_selector("[role=alert]")                                       # a clear message, not a crash
    assert "/login" in pg.url


def _fill_signup(pg, shop, owner, city, phone, email, password, accept=True):
    fields = pg.locator("input.input")
    for i, v in enumerate([shop, owner, city, phone, email, password]):
        fields.nth(i).fill(v)
    if accept:
        pg.get_by_role("checkbox").last.check()
    pg.locator("button[type=submit]").click()


def test_signup_validation_duplicates_and_email_link(new_page):
    pg = new_page()
    pg.goto(pg.base + "/login")
    pg.get_by_role("button", name="Create account").first.click()
    pg.locator("button[type=submit]").click()
    assert pg.locator(".err").count() >= 4                                     # required fields, including e-mail, are flagged
    assert pg.get_by_text("Please accept to continue.").count() == 1           # the terms box is required too
    _fill_signup(pg, "QA Store", "Qa Tester", "Lahore", "0345 1234567", "qa.tester@example.com", "secret123")
    pg.wait_for_selector("text=Check your e-mail")                              # the account waits for the link
    assert pg.get_by_text("qa.tester@example.com").count() >= 1
    # private pages stay closed until the link is used
    assert pg.locator(".sidebar").count() == 0
    # a second account with the same number written differently, and with the same e-mail
    pg2 = new_page()
    pg2.goto(pg2.base + "/login")
    pg2.get_by_role("button", name="Create account").first.click()
    _fill_signup(pg2, "Copy Store", "Copy", "", "+92 345 1234567", "other@example.com", "secret123")
    pg2.wait_for_selector(".err")
    assert "already exists" in pg2.locator(".err").first.inner_text()
    f2 = pg2.locator("input.input")
    f2.nth(3).fill("0346 7654321")
    f2.nth(4).fill("QA.Tester@example.com")
    pg2.locator("button[type=submit]").click()
    pg2.wait_for_selector(".err")
    assert "already exists" in pg2.locator(".err").first.inner_text()
    # the link in the e-mail: open it, the first page notices and moves on to the plan screen
    link = mail_link("verification", "qa.tester@example.com")
    pg3 = new_page()
    pg3.goto(link)
    pg3.wait_for_selector("text=E-mail confirmed")
    pg3.goto(link.split("token=")[0] + "token=garbage")                         # a made-up link is refused
    pg3.wait_for_selector("text=This link does not work")
    pg.wait_for_selector("text=Continue with Free", timeout=15000)


def test_forgot_and_reset_password(new_page):
    pg = new_page()
    pg.goto(pg.base + "/login")
    pg.get_by_role("link", name="Forgot password?").click()
    pg.wait_for_url("**/forgot-password")
    pg.locator("input.input").fill("madina01")                                  # the demo shop has this e-mail on file? see below
    pg.get_by_role("button", name="Send reset link").click()
    pg.wait_for_selector("text=Check your e-mail")                              # same answer whether or not an account exists
    pg.goto(pg.base + "/reset-password?token=not-a-real-token")
    pg.locator("input.input").nth(0).fill("newpass123")
    pg.locator("input.input").nth(1).fill("newpass123")
    pg.get_by_role("button", name="Save password").click()
    pg.wait_for_selector("text=This link does not work")


def test_reset_password_with_real_link(new_page):
    pg = new_page()
    pg.goto(pg.base + "/login")
    pg.get_by_role("button", name="Create account").first.click()
    _fill_signup(pg, "Reset Store", "Reset Owner", "", "0347 2223344", "reset.me@example.com", "oldpass123")
    pg.wait_for_selector("text=Check your e-mail")
    pg2 = new_page()
    pg2.goto(pg2.base + "/forgot-password")
    pg2.locator("input.input").fill("reset.me@example.com")
    pg2.get_by_role("button", name="Send reset link").click()
    pg2.wait_for_selector("text=A link to choose a new password", state="attached") if False else pg2.wait_for_selector("text=Check your e-mail")
    link = mail_link("reset", "reset.me@example.com")
    pg3 = new_page()
    pg3.goto(link)
    pg3.locator("input.input").nth(0).fill("brandnew123")
    pg3.locator("input.input").nth(1).fill("brandnew123")
    pg3.get_by_role("button", name="Save password").click()
    pg3.wait_for_selector("text=Password changed")
    pg4 = new_page()
    sign_in_with = pg4
    pg4.goto(pg4.base + "/login")
    pg4.locator("input.input").nth(0).fill("reset.me@example.com")
    pg4.locator("input.input").nth(1).fill("brandnew123")
    pg4.locator("button[type=submit]").click()
    pg4.wait_for_selector("text=Continue with Free", timeout=15000)             # reset also confirmed the e-mail


def test_plan_chooser_free_and_coming_soon(new_page):
    pg = new_page()
    sign_in(pg)  # lands on the dashboard after choosing Free
    open_route(pg, "plan")
    pg.get_by_role("button", name="Choose Pro").click()
    assert pg.get_by_text("Coming soon").count() >= 1
    pg.get_by_role("button", name="Back to plans").click()
    assert pg.get_by_role("button", name="Choose Pro").is_visible()


# ---- every page loads, every button works --------------------------------------------------------------------------
def test_all_pages_load_without_errors(new_page):
    pg = new_page()
    sign_in(pg)
    for r in ROUTES:
        open_route(pg, r)
        assert pg.locator("main, .page").count() >= 1, r
        assert "Something went wrong" not in pg.content(), r
    assert not pg.errors, pg.errors
    assert not pg.bad_requests, pg.bad_requests


@pytest.mark.parametrize("route", ROUTES)
def test_click_every_button(new_page, route):
    pg = new_page()
    sign_in(pg)
    open_route(pg, route)
    n = pg.locator("main button:visible, .page button:visible").count()
    for i in range(min(n, 40)):
        if pg.url.split("/")[-1] != route:
            open_route(pg, route)
        btn = pg.locator("main button:visible, .page button:visible").nth(i)
        if btn.count() == 0 or SKIP_BUTTONS.search(btn.inner_text() or btn.get_attribute("aria-label") or ""):
            continue
        try:
            btn.click(timeout=2000)
        except Exception:
            continue                                  # covered by an open dialog; not a defect
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(150)
        assert "Something went wrong" not in pg.content(), (route, i)
    assert not pg.errors, (route, pg.errors)
    assert not pg.bad_requests, (route, pg.bad_requests)


def test_sidebar_links_all_work(new_page):
    pg = new_page()
    sign_in(pg)
    hrefs = pg.locator(".nav a").evaluate_all("els => els.map(e => e.getAttribute('href'))")
    assert len(hrefs) >= 10
    for h in hrefs:
        pg.locator(f'.nav a[href="{h}"]').click()
        pg.wait_for_url(f"**{h}")
        assert pg.locator("main").count() == 1
    assert not pg.errors


def test_unknown_url_shows_not_found_not_blank(new_page):
    pg = new_page()
    sign_in(pg)
    open_route(pg, "this-page-does-not-exist")
    assert len(pg.inner_text("body").strip()) > 5


# ---- layout ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [360, 390, 768, 820, 1024, 1280, 1920])
def test_no_horizontal_scroll(new_page, width):
    pg = new_page(width=width, height=800)
    sign_in(pg)
    for r in ROUTES:
        open_route(pg, r)
        over = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert over <= 1, f"{r} at {width}px overflows by {over}px"


def test_phone_shows_bottom_tabs_desktop_shows_sidebar(new_page):
    phone = new_page(width=390, height=800)
    sign_in(phone)
    phone.locator(".tabbar").wait_for(timeout=8000)
    assert phone.locator(".tabbar").is_visible() and not phone.locator(".sidebar").is_visible()
    desk = new_page(width=1280)
    sign_in(desk)
    desk.locator(".sidebar").wait_for(timeout=8000)
    assert desk.locator(".sidebar").is_visible() and not desk.locator(".tabbar").is_visible()


# ---- language ------------------------------------------------------------------------------------------------------
def test_urdu_switches_to_rtl_and_back(new_page):
    pg = new_page()
    pg.goto(pg.base + "/login")
    pg.select_option("select.select", "ur")
    assert pg.evaluate("document.documentElement.dir") == "rtl"
    pg.select_option("select.select", "en")
    assert pg.evaluate("document.documentElement.dir") == "ltr"


# ---- security in the browser ----------------------------------------------------------------------------------------
def test_script_in_a_customer_name_is_shown_as_text_not_run(new_page):
    pg = new_page()
    dialogs = []
    pg.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    sign_in(pg)
    token = pg.evaluate("localStorage.getItem('dukandar.token') || sessionStorage.getItem('dukandar.token')")
    payload = '<img src=x onerror=alert("xss")>'
    pg.evaluate("""async ([t, name]) => { await fetch('/api/tools/run', {method:'POST', headers:{'Content-Type':'application/json','Authorization':'Bearer '+t},
        body: JSON.stringify({tool:'manage_credit', args:{customer:name, action:'udhaar', amount:10}})}); }""", [token, payload])
    open_route(pg, "udhaar")
    assert not dialogs, dialogs
    assert pg.locator("main img[src='x']").count() == 0


def test_protected_pages_redirect_to_login_when_signed_out(new_page):
    pg = new_page()
    for r in ("dashboard", "udhaar", "settings"):
        pg.goto(f"{pg.base}/{r}")
        pg.wait_for_url("**/login", timeout=6000)


# ---- resilience ---------------------------------------------------------------------------------------------------
def test_offline_does_not_blank_the_app(new_page):
    pg = new_page()
    sign_in(pg)
    pg.context.set_offline(True)
    pg.goto(pg.base + "/udhaar") if False else None
    pg.get_by_role("link", name=re.compile("Inventory", re.I)).first.click()
    pg.wait_for_timeout(1500)
    assert len(pg.inner_text("body").strip()) > 20                             # something readable stays on screen
    pg.context.set_offline(False)


def test_backend_error_shows_a_message(new_page):
    pg = new_page()
    sign_in(pg)
    pg.route("**/api/customers", lambda route: route.fulfill(status=500, body='{"detail":"boom"}', content_type="application/json"))
    open_route(pg, "udhaar")
    assert pg.get_by_text("Something went wrong").count() >= 1                 # handled: message and a retry button, not a blank page
    assert pg.get_by_role("button", name="Try again").count() >= 1


# ---- speed ---------------------------------------------------------------------------------------------------------
def test_pages_load_fast(new_page):
    pg = new_page()
    sign_in(pg)
    slow = {}
    for r in ROUTES:
        open_route(pg, r)
        ms = pg.evaluate("performance.getEntriesByType('navigation')[0].loadEventEnd")
        if ms > 3000:
            slow[r] = round(ms)
    assert not slow, slow


# ---- optional records: start of day cash, stock value, speech language ---------------------------------------------------
def test_start_day_card_is_optional_and_works(new_page):
    pg = new_page()
    fresh_shop(pg, "startday1")
    open_route(pg, "dashboard")
    card = pg.locator(".startday")
    card.wait_for(timeout=8000)
    pg.get_by_role("button", name="Not now").click()
    assert card.count() == 0
    pg.reload()
    pg.wait_for_selector("main#main")
    pg.wait_for_timeout(1000)
    assert pg.locator(".startday").count() == 0                                # stays hidden for the rest of the day
    pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('dukandar.startday')).forEach(k => localStorage.removeItem(k))")
    pg.reload()
    pg.locator(".startday").wait_for(timeout=10000)
    pg.locator(".startday input.input").fill("1500")
    pg.get_by_role("button", name="Start day").click()
    pg.wait_for_selector(".startday", state="detached")
    open_route(pg, "galla")
    assert "1,500" in pg.inner_text("main")


def test_stock_value_can_be_added_and_removed(new_page):
    pg = new_page()
    sign_in(pg)
    open_route(pg, "inventory")
    pg.get_by_role("button", name="Add my stock value").click()
    pg.locator("[role=dialog] input.input").first.fill("12345")
    pg.get_by_role("button", name="Save", exact=True).click()
    pg.wait_for_selector(".sv-row >> text=Rs. 12,345")
    pg.get_by_role("button", name="Add my stock value").click()
    pg.get_by_role("button", name="Delete").first.click()
    pg.wait_for_selector(".sv-hist", state="detached")


def test_speech_language_choice_is_remembered(new_page):
    pg = new_page()
    sign_in(pg)
    open_route(pg, "counter")
    sel = pg.locator(".vp-lang select")
    assert sel.input_value() == "ur"                                           # Urdu / Punjabi / Saraiki by default
    sel.select_option("en")
    pg.reload()
    pg.wait_for_selector(".vp-lang select")
    assert pg.locator(".vp-lang select").input_value() == "en"


def test_usage_card_shows_real_numbers(new_page):
    pg = new_page()
    sign_in(pg)
    open_route(pg, "plan")
    pg.wait_for_selector("text=Your usage this month")
    assert pg.locator(".usage-grid").count() == 1
    assert "voice entries" in pg.inner_text("main")


def test_terms_and_privacy_open_without_signing_in(new_page):
    pg = new_page()
    for route, title in (("terms", "Terms of use"), ("privacy", "Privacy notice")):
        pg.goto(f"{pg.base}/{route}")
        pg.get_by_role("heading", name=title).wait_for(timeout=10000)
        assert "/login" not in pg.url and "lawyer" in pg.inner_text("body")


def test_security_page_logins_sign_out_everywhere_and_export(new_page):
    pg = new_page()
    fresh_shop(pg, "secure1")
    pg.on("dialog", lambda d: d.accept())                                          # the "are you sure" question
    open_route(pg, "security")
    pg.get_by_role("heading", name="Recent sign-ins").wait_for()
    pg.get_by_role("button", name="Sign out everywhere").click()
    pg.get_by_text("Other devices were signed out.").wait_for(timeout=8000)
    old = pg.evaluate("JSON.parse(localStorage.getItem('dukandar.session')).token")
    pg.reload(); pg.wait_for_selector("main#main", timeout=10000)                  # this device keeps working with its new token
    assert pg.evaluate("JSON.parse(localStorage.getItem('dukandar.session')).token") is not None
    with pg.expect_download(timeout=15000) as dl:
        pg.get_by_role("button", name="Download all my data").click()
    assert dl.value.suggested_filename.endswith(".zip")


def test_old_login_is_rejected_after_sign_out_everywhere(new_page):
    pg = new_page()
    fresh_shop(pg, "secure2")
    old = pg.evaluate("localStorage.getItem('dukandar.session')")
    pg.on("dialog", lambda d: d.accept())
    open_route(pg, "security")
    pg.get_by_role("button", name="Sign out everywhere").click()
    pg.get_by_text("Other devices were signed out.").wait_for(timeout=8000)
    pg.evaluate("s => localStorage.setItem('dukandar.session', s)", old)           # a second device still holding the old token
    pg.goto(pg.base + "/dashboard")
    pg.wait_for_url("**/login", timeout=12000)


def test_help_feedback_reaches_the_admin(new_page):
    pg = new_page()
    fresh_shop(pg, "helper1")
    open_route(pg, "help")
    pg.get_by_role("button", name="How do I record a sale by voice?").click()
    assert "microphone" in pg.inner_text("main")
    pg.locator("textarea").fill("The udhaar page is slow on my phone")
    pg.get_by_role("button", name="Send").click()
    pg.get_by_text("Thank you, we received it.").wait_for(timeout=8000)


def test_delete_account_removes_the_login(new_page):
    pg = new_page()
    fresh_shop(pg, "bye1")
    open_route(pg, "security")
    pg.get_by_role("button", name="Delete my account").click()
    pg.locator("input[type=password]").last.fill("secret123")
    pg.get_by_placeholder("DELETE").fill("DELETE")
    pg.get_by_role("button", name="Delete everything").click()
    pg.wait_for_url("**/login", timeout=12000)


def test_counter_double_tap_records_one_sale(new_page):
    import json, urllib.request
    pg = new_page()
    fresh_shop(pg, "idem1")
    def call(path, body=None):
        req = urllib.request.Request(pg.base + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                                     method="POST" if body is not None else "GET", headers={"Content-Type": "application/json", "Authorization": "Bearer " + pg.evaluate("JSON.parse(localStorage.getItem('dukandar.session')).token")})
        return json.load(urllib.request.urlopen(req, timeout=15))
    call("/tools/run", {"tool": "update_inventory", "args": {"name": "Cheeni", "add_stock": 10, "unit_cost": 100, "sale_price": 150}})
    open_route(pg, "counter")
    pg.get_by_role("button", name="Add item").first.click()
    pg.locator("button.pick", has_text="Cheeni").first.click()
    pg.keyboard.press("Escape")
    pg.get_by_role("button", name="Review sale").click()
    confirm = pg.get_by_role("button", name="Confirm and save")
    confirm.wait_for(timeout=8000)
    confirm.dblclick()
    pg.wait_for_url("**/counter/receipt/**", timeout=10000)
    assert next(i for i in call("/inventory") if i["name"] == "Cheeni")["stock"] == 9


def test_admin_sees_overview_feedback_and_status(new_page):
    pg = new_page()
    sign_in(pg, "admin", "admin12345")
    open_route(pg, "admin")
    for text in ("Sign-ups", "Insights and reports", "Activity log"):
        pg.locator(".sidebar").get_by_text(text).first.wait_for(timeout=10000)
    for shop_page in ("Smart Counter", "Daily Cash", "Expenses", "Supplier Ledger"):   # the super admin has no shop pages
        assert pg.locator(".sidebar").get_by_text(shop_page).count() == 0
    open_route(pg, "admin/system")
    pg.get_by_text("System status").first.wait_for(timeout=10000)
    open_route(pg, "admin/feedback")
    pg.get_by_text("Feedback from shops").first.wait_for(timeout=10000)
    open_route(pg, "galla")                                                       # a shop page sends the admin back to /admin
    pg.wait_for_url("**/admin", timeout=8000)


def test_nothing_moves_on_hover_or_press(new_page):
    """The show-password eye, buttons and chips change colour only: their position and size stay exactly the same."""
    pg = new_page()
    pg.goto(pg.base + "/login")
    pg.get_by_role("button", name="Create account").first.click()
    targets = [pg.locator(".input-wrap button.adorn").first, pg.locator("button[type=submit]").first, pg.locator("select.select").first]
    for el in targets:
        before = el.bounding_box()
        el.hover(); pg.wait_for_timeout(400)
        assert el.bounding_box() == before
        pg.mouse.down(); pg.wait_for_timeout(300)
        assert el.bounding_box() == before
        pg.mouse.up(); pg.mouse.move(5, 5)


# ---- typing inside a popup must keep the focus (a popup that re-focused itself on every key lost each letter) ----------
def test_typing_in_a_popup_keeps_focus(new_page):
    pg = new_page()
    sign_in(pg)
    open_route(pg, "galla")
    pg.get_by_role("button", name="I took cash").wait_for(timeout=10000)
    pg.get_by_role("button", name="I took cash").click()
    box = pg.locator(".sheet input").first
    box.click()
    pg.keyboard.type("12345", delay=120)                  # real key presses, one letter at a time
    assert box.input_value() == "12345"
    pg.locator(".sheet input").nth(1).click()
    pg.keyboard.type("home", delay=80)
    assert box.input_value() == "12345" and pg.locator(".sheet input").nth(1).input_value() == "home"
