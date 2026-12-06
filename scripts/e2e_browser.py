r"""Real-browser end-to-end check of the whole UI against RUNNING servers (optional; needs Playwright).
One-time setup:   backend\.venv\Scripts\python.exe -m pip install playwright   then   backend\.venv\Scripts\python.exe -m playwright install chromium
Run order:        start backend (8000) and frontend (5173); run scripts\verify_day2.py and scripts\verify_day3.py once; then this script.
Screenshots are written to docs\screenshots. Registers a throw-away user `ui_tester` (re-run needs a fresh database or that user deleted)."""
import json, re, sys, time
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright, expect

BASE, API = "http://localhost:5173", "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"; SHOTS.mkdir(parents=True, exist_ok=True)
bad = 0
def check(label, ok, detail=""):
    global bad; bad += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {label}" + (f"  [{detail}]" if detail else ""), flush=True)

# --- ground truth straight from the API, to compare with what the UI shows
tok = httpx.post(f"{API}/api/auth/login", json={"username": "demo_admin", "password": "DemoPass123"}).json()["access_token"]
H = {"Authorization": f"Bearer {tok}"}
summary = httpx.get(f"{API}/api/dashboard/summary", headers=H).json()
print("API summary:", {k: summary[k] for k in ("decisions_total", "pending_reviews", "conflicts_total", "missing_evidence_total", "outcomes_total")}, flush=True)

PAGES = [("/", "Dashboard"), ("/documents", "Documents"), ("/documents/upload", "Upload documents"), ("/evidence", "Evidence explorer"), ("/decisions", "Decisions"),
         ("/contradictions", "Contradiction viewer"), ("/graph", "Evidence graph"), ("/audit", "Audit trail"), ("/reviews", "Review queue"), ("/outcomes", "Outcomes"),
         ("/analytics", "Analytics and calibration"), ("/policies", "Policies"), ("/team", "Team and roles"), ("/settings", "Settings")]

with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    errors, net = [], []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "ERR_NAME_NOT_RESOLVED" not in m.text else None)  # Google Fonts need internet; the sandbox has none
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("response", lambda r: net.append((r.status, r.url)) if r.status >= 500 else None)

    # 1 login form validation + success
    pg.goto(BASE + "/decisions")
    expect(pg.get_by_role("heading", name="Sign in")).to_be_visible()
    check("signed-out visit to a protected page redirects to sign-in", "/login" in pg.url)
    pg.get_by_role("button", name="Sign in").click()
    check("empty login shows inline errors", pg.get_by_text("Enter your username.").is_visible() and pg.get_by_text("Enter your password.").is_visible())
    pg.get_by_label("Username").fill("demo_admin"); pg.get_by_label("Password", exact=True).fill("wrong-password")
    pg.get_by_role("button", name="Sign in").click()
    expect(pg.get_by_role("alert")).to_contain_text("Invalid username or password")
    check("wrong password shows the server message (and stays on sign-in)", "/login" in pg.url)
    pg.get_by_label("Password", exact=True).fill("DemoPass123"); pg.get_by_role("button", name="Sign in").click()
    expect(pg.get_by_role("heading", name="Decisions", exact=True)).to_be_visible()
    check("after sign-in the user returns to the page they asked for", pg.url.endswith("/decisions"))

    # 2 dashboard vs API
    pg.goto(BASE + "/"); expect(pg.get_by_role("heading", name="Dashboard")).to_be_visible()
    def card(name): return pg.get_by_role("link", name=f"{name}: open")
    expect(card("Total decisions")).to_contain_text(str(summary["decisions_total"]))
    for name, key in (("Pending reviews", "pending_reviews"), ("Detected conflicts", "conflicts_total"), ("Missing evidence", "missing_evidence_total")):
        expect(card(name)).to_contain_text(str(summary[key]))
        check(f"dashboard '{name}' equals the API value ({summary[key]})", True)
    expect(card("Audit integrity")).to_contain_text("Valid" if summary["audit_integrity"]["valid"] else "BROKEN")
    check("dashboard audit integrity matches the API", True, "valid" if summary["audit_integrity"]["valid"] else "broken")
    time.sleep(1.2)
    figs = pg.get_by_role("figure").count()
    svgs = pg.locator("figure .recharts-surface").count()
    check("six chart cards present and charts drawn", figs == 6 and svgs >= 5, f"{figs} cards, {svgs} chart surfaces")
    pg.screenshot(path=str(SHOTS / "dashboard_desktop.png"), full_page=True)

    # 3 every page loads without errors
    for path, heading in PAGES:
        errors.clear(); pg.goto(BASE + path)
        try:
            expect(pg.get_by_role("heading", name=heading, exact=True).first).to_be_visible(timeout=6000); ok = True
        except Exception: ok = False
        time.sleep(0.4)
        check(f"page {path:20} renders '{heading}'", ok and not errors, "; ".join(errors)[:120])
    # 4 decision detail + graph + audit with real data
    first = httpx.get(f"{API}/api/decisions", headers=H, params={"page_size": 1}).json()["items"][0]
    pg.goto(f"{BASE}/decisions/{first['decision_id']}")
    expect(pg.get_by_role("heading", name=first["decision_id"])).to_be_visible()
    pg.screenshot(path=str(SHOTS / "decision_detail.png"), full_page=True)
    pg.goto(BASE + "/graph"); expect(pg.get_by_role("img", name="Evidence graph")).to_be_visible(); time.sleep(0.5)
    check("graph page draws nodes", pg.locator("svg [data-node-type]").count() > 5, f"{pg.locator('svg [data-node-type]').count()} nodes")
    pg.screenshot(path=str(SHOTS / "graph.png"))
    pg.goto(BASE + "/audit"); pg.get_by_role("button", name="Verify chain").click()
    expect(pg.get_by_text(re.compile("Chain valid"))).to_be_visible(); check("audit page verifies the real chain", True)
    pg.goto(BASE + "/analytics"); pg.screenshot(path=str(SHOTS / "analytics.png"), full_page=True)
    pg.goto(BASE + "/settings"); expect(pg.get_by_role("button", name="Test Gemini connection")).to_be_visible()
    pg.get_by_role("button", name="Test Gemini connection").click()
    expect(pg.get_by_text(re.compile("GEMINI_API_KEY is empty"))).to_be_visible(timeout=8000); check("admin Gemini test reports 'not configured' honestly (no key in this sandbox)", True)
    pg.screenshot(path=str(SHOTS / "settings.png"), full_page=True)

    # 5 upload page through the real UI
    pg.goto(BASE + "/documents/upload")
    pg.get_by_label(re.compile("Upload invoices")).set_input_files({"name": "ui_invoice.txt", "mimeType": "text/plain",
        "buffer": b"TAX INVOICE\nVendor Name: Bright Tools LLP\nVendor ID: VND-2002\nInvoice Number: INV-UI-1\nInvoice Amount: Rs 50,000\nPurchase Order: PO-UI-1\n"})
    pg.get_by_label(re.compile("Upload invoices")).set_input_files([{"name": "bad.exe", "mimeType": "application/octet-stream", "buffer": b"MZ"}])
    check("unsupported file is rejected client-side", pg.get_by_role("alert").first.is_visible())
    pg.get_by_role("button", name=re.compile(r"Upload \d+ file")).click()
    expect(pg.get_by_text(re.compile("processed as invoice"))).to_be_visible(timeout=8000)
    check("upload shows extraction result and an 'analyse' link", pg.get_by_role("link", name="analyse").is_visible())
    pg.get_by_role("link", name="analyse").click()
    expect(pg.get_by_label("Invoice to analyse")).to_have_value(re.compile(r"\d+")); check("'analyse' deep-links to the decision form with the invoice preselected", True)

    # 6 registration + analyst restrictions + password change
    pg.get_by_role("button", name="Sign out").click(); expect(pg.get_by_role("heading", name="Sign in")).to_be_visible()
    pg.get_by_role("button", name="Need an account? Register").click()
    pg.get_by_label("Username").fill("ui tester"); pg.get_by_label("Password", exact=True).fill("short"); pg.get_by_label("Confirm password").fill("different")
    pg.get_by_role("button", name="Create account").click()
    check("registration validation (bad name, short password, mismatch)", pg.get_by_text("The passwords do not match.").is_visible() and pg.get_by_text(re.compile("letters, digits")).is_visible())
    pg.get_by_label("Username").fill("ui_tester"); pg.get_by_label("Password", exact=True).fill("Tester#12345"); pg.get_by_label("Confirm password").fill("Tester#12345")
    pg.get_by_role("button", name="Create account").click()
    expect(pg.get_by_role("heading", name="Dashboard")).to_be_visible()
    nav = pg.get_by_role("navigation", name="Main")
    check("a new account is an analyst: no Audit trail / Review queue / Team links", nav.get_by_text("Audit trail").count() == 0 and nav.get_by_text("Review queue").count() == 0 and nav.get_by_text("Team").count() == 0)
    pg.goto(BASE + "/audit"); expect(pg.get_by_text("Access denied")).to_be_visible(); check("typing a staff URL shows 'Access denied'", True)
    r = httpx.get(f"{API}/api/audit", headers={"Authorization": "Bearer " + pg.evaluate("localStorage.getItem('trustchain_token')")})
    check("the API itself also refuses (403), not only the UI", r.status_code == 403)
    pg.goto(BASE + "/settings")
    pg.get_by_label("Current password", exact=True).fill("Tester#12345"); pg.get_by_label("New password", exact=True).fill("Tester#12345"); pg.get_by_label("Confirm new password", exact=True).fill("Tester#12345")
    pg.get_by_role("button", name="Change password").click()
    expect(pg.get_by_text(re.compile("must differ"))).to_be_visible(); check("password change rejects an unchanged password", True)
    pg.get_by_label("New password", exact=True).fill("Changed#98765"); pg.get_by_label("Confirm new password", exact=True).fill("Changed#98765")
    pg.get_by_role("button", name="Change password").click()
    expect(pg.get_by_text("Password changed")).to_be_visible(); check("password change succeeds with a notification", True)
    pg.get_by_role("button", name="Sign out").click()
    pg.get_by_label("Username").fill("ui_tester"); pg.get_by_label("Password", exact=True).fill("Tester#12345"); pg.get_by_role("button", name="Sign in").click()
    expect(pg.get_by_role("alert")).to_be_visible(); check("the old password no longer works", True)
    pg.get_by_label("Password", exact=True).fill("Changed#98765"); pg.get_by_role("button", name="Sign in").click()
    expect(pg.get_by_role("heading", name="Dashboard")).to_be_visible(); check("the new password works", True)

    # 7 mobile
    m = br.new_context(viewport={"width": 390, "height": 844}); mp = m.new_page(); merr = []
    mp.on("pageerror", lambda e: merr.append(str(e)))
    mp.goto(BASE + "/login"); mp.get_by_label("Username").fill("demo_admin"); mp.get_by_label("Password", exact=True).fill("DemoPass123"); mp.get_by_role("button", name="Sign in").click()
    expect(mp.get_by_role("heading", name="Dashboard")).to_be_visible()
    check("mobile: navigation is hidden until opened", mp.get_by_role("navigation", name="Main").count() == 0)
    mp.get_by_role("button", name="Open navigation menu").click(); expect(mp.get_by_role("navigation", name="Main")).to_be_visible()
    time.sleep(0.6); mp.screenshot(path=str(SHOTS / "mobile_menu.png"))  # wait for the slide-in animation to finish
    mp.get_by_role("navigation", name="Main").get_by_text("Documents", exact=True).click()
    expect(mp.get_by_role("heading", name="Documents", exact=True)).to_be_visible()
    over = []
    for path, heading in PAGES:
        mp.goto(BASE + path); time.sleep(0.5)
        w = mp.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        if w[0] > w[1] + 1: over.append((path, w[0]))
    check("mobile: no page scrolls sideways (tables scroll inside their own container)", not over, str(over))
    mp.goto(BASE + "/"); time.sleep(1.2); mp.screenshot(path=str(SHOTS / "dashboard_mobile.png"), full_page=True)
    check("no JavaScript errors on mobile", not merr, "; ".join(merr)[:150])
    check("no 5xx responses at all during the whole browser session", not net, str(net[:3]))
    br.close()
print("\nALL BROWSER CHECKS PASSED" if not bad else f"\n{bad} BROWSER CHECK(S) FAILED"); sys.exit(1 if bad else 0)
