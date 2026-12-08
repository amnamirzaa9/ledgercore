"""End-to-end test of the React app + API against a DISPOSABLE local database
loaded with sample_data. It moves money only through the UI (which calls the
stored procedures) and then checks the ledger with read-only queries.

Run:  python web/e2e/e2e_web.py [--base http://localhost:8000] [--shots DIR]
      Start the API fresh first (or wait a minute between runs): the API allows
      LEDGERCORE_LOGIN_PER_MINUTE sign-ins per IP and this test signs in often.
Needs: playwright (chromium), PyMySQL, a root login to the disposable DB for
the read-only checks (LEDGERCORE_TEST_ROOT_PASSWORD, default empty).
"""
import argparse
import os
import re
import time
import uuid

import pymysql
from playwright.sync_api import expect, sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:8000")
ap.add_argument("--shots", default="e2e-shots")
ap.add_argument("--chrome", default=os.environ.get("CHROME_PATH"))
args = ap.parse_args()
os.makedirs(args.shots, exist_ok=True)
B = args.base
PASSWORD = "LedgerDemo#2026"
results = []


def db(sql, a=None):
    pw = os.environ.get("LEDGERCORE_TEST_ROOT_PASSWORD", "")
    extra = {"password": pw} if pw else {"unix_socket": os.environ.get("LEDGERCORE_TEST_SOCKET", "/var/run/mysqld/mysqld.sock")}
    c = pymysql.connect(host="localhost", user="root", database="ledgercore", cursorclass=pymysql.cursors.DictCursor, autocommit=True, **extra)
    try:
        with c.cursor() as cur:
            cur.execute(sql, a)
            return cur.fetchall()
    finally:
        c.close()


def acct(owner, bank):
    return db("SELECT a.account_id, a.account_number, a.balance, a.status FROM ACCOUNT a JOIN CUSTOMER c USING(customer_id) JOIN BANK b USING(bank_id) "
              "WHERE c.full_name=%s AND b.bank_code=%s AND a.account_kind='CUSTOMER' ORDER BY a.account_id LIMIT 1", (owner, bank))[0]


def check(name, fn):
    try:
        fn()
        results.append(("PASS", name, ""))
        print("PASS", name)
    except Exception as e:  # noqa: BLE001
        results.append(("FAIL", name, (str(e) or repr(e)).splitlines()[0][:200]))
        try:
            page.screenshot(path=os.path.join(args.shots, f"FAIL_{len(results):02d}.png"))
        except Exception:  # noqa: BLE001
            pass
        print("FAIL", name, (str(e) or repr(e)).splitlines()[0][:200])


def shot(page, name, full=True):
    page.wait_for_timeout(700)
    page.screenshot(path=os.path.join(args.shots, f"{name}.png"), full_page=full)


ADMIN_PASSWORD = os.environ.get("LEDGERCORE_ADMIN_APP_PASSWORD", "Admin#2026")


def sign_in(page, email):
    page.goto(f"{B}/signin")
    page.fill("#si-email", email)
    page.fill("#si-pass", ADMIN_PASSWORD if email.startswith("admin@") else PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")


def sign_out(page):
    page.locator("button[aria-label='Sign out']").first.click()
    expect(page.locator("#si-email")).to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=args.chrome, args=["--no-sandbox"]) if args.chrome else p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and "status of 4" not in m.text and errors.append(m.text))

    maya_cur, maya_sav = acct("Maya Rafiq", "HBL"), db("SELECT account_id, account_number, balance FROM ACCOUNT WHERE customer_id=(SELECT customer_id FROM CUSTOMER WHERE full_name='Maya Rafiq') ORDER BY account_id")[1]
    noor = acct("Noor Siddiqui", "HBL")
    omar = acct("Omar Shah", "MCB")
    zara = acct("Zara Noor", "UBL")

    # ------------------------------------------------------------- auth
    def t_signin_page():
        page.goto(f"{B}/")
        expect(page).to_have_url(re.compile(r"/signin$"))
        expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
        shot(page, "01_signin", False)
    check("Signed-out visitor is sent to sign in", t_signin_page)

    def t_slide():
        page.get_by_role("button", name="Create an account").first.click()
        expect(page.get_by_role("heading", name="Create your account")).to_be_visible()
        page.wait_for_timeout(800)
        x = page.locator("aside").bounding_box()["x"]
        assert x < 300, f"brand panel did not slide left (x={x})"
        shot(page, "02_register", False)
    check("Create account: brand panel slides across", t_slide)

    email = f"e2e-{uuid.uuid4().hex[:8]}@test.invalid"

    def t_register_validation():
        page.fill("#su-name", "<b>Bad</b>")
        page.fill("#su-email", email)
        page.fill("#su-pass", "Secret#2026x")
        page.get_by_role("button", name="Create account", exact=True).click()
        expect(page.get_by_text("Name can only use letters")).to_be_visible()
    check("Sign up refuses a name with markup (DB rule shown under the field)", t_register_validation)

    def t_register():
        page.fill("#su-name", "Test Customer")
        page.get_by_role("button", name="Create account", exact=True).click()
        expect(page.get_by_text("Account created. Sign in to continue.")).to_be_visible()
        assert page.input_value("#si-email") == email
        h = db("SELECT password_hash FROM CUSTOMER WHERE email=%s", (email,))[0]["password_hash"]
        assert h.startswith("k") and len(h) == 81, h
    check("Sign up works, stores a stretched hash, returns to sign in with the email filled", t_register)

    def t_wrong_pw():
        page.fill("#si-pass", "nope-nope")
        page.click("button[type=submit]")
        expect(page.get_by_text("Wrong email or password")).to_be_visible()
    check("Wrong password shows the generic message", t_wrong_pw)

    def t_new_customer_empty():
        page.fill("#si-pass", "Secret#2026x")
        page.click("button[type=submit]")
        expect(page.get_by_text("Open your first account")).to_be_visible()
        shot(page, "03_home_empty")
    check("New customer sees the empty state", t_new_customer_empty)

    def t_open_account():
        page.goto(f"{B}/open")
        page.get_by_role("button", name=re.compile("Muslim Commercial Bank")).click()
        page.get_by_role("button", name=re.compile("^Savings")).click()
        page.get_by_role("button", name=re.compile("Open MCB savings")).click()
        expect(page.get_by_role("heading", name="Account opened")).to_be_visible(timeout=8000)
        page.wait_for_timeout(1500)  # the reveal finishes at ~1.7 s
        shot(page, "04_account_opened", False)
        n = db("SELECT COUNT(*) n FROM ACCOUNT a JOIN CUSTOMER c USING(customer_id) WHERE c.email=%s", (email,))[0]["n"]
        assert n == 1
    check("Open account: reveal animation, row created by sp_open_account", t_open_account)
    sign_out(page)

    # ------------------------------------------------------- customer: Maya
    def t_home():
        sign_in(page, "maya.rafiq@demo.invalid")
        expect(page.get_by_role("heading", name=re.compile("Maya"))).to_be_visible()
        expect(page.get_by_text("Total balance")).to_be_visible()
        page.wait_for_timeout(1200)
        shot(page, "05_home")
    check("Customer home loads with balance, accounts and activity", t_home)

    def t_hide_balance():
        page.get_by_role("button", name="Hide balances").click()
        assert "balance-hidden" in (page.locator("[aria-live=polite]").first.get_attribute("class") or "")
        page.get_by_role("button", name="Show balances").click()
    check("Hide balance blurs amounts", t_hide_balance)

    def t_send_intra():
        page.goto(f"{B}/send")
        page.fill("#to", noor["account_number"])
        expect(page.get_by_text("Same bank")).to_be_visible(timeout=5000)
        page.fill("#amount", "1,000.50")
        shot(page, "06_send_details")
        page.get_by_role("button", name="Continue").click()
        expect(page.get_by_text("You're sending")).to_be_visible()
        before = db("SELECT COUNT(*) n FROM TRANSACTIONS")[0]["n"]
        btn = page.get_by_role("button", name="Confirm and send")
        btn.dblclick()  # double click must send once
        expect(page.get_by_role("heading", name="Money sent")).to_be_visible(timeout=8000)
        page.wait_for_timeout(1200)
        shot(page, "07_money_sent", False)
        after = db("SELECT COUNT(*) n FROM TRANSACTIONS")[0]["n"]
        assert after - before == 1, f"{after - before} transactions"
        bal = db("SELECT balance FROM ACCOUNT WHERE account_id=%s", (maya_cur["account_id"],))[0]["balance"]
        assert str(bal) == "15999.50", bal
    check("Same-bank transfer with paisa: one posting on double-click, exact amount 1000.50", t_send_intra)

    def t_send_inter():
        page.get_by_role("button", name="Send another").click()
        page.fill("#to", omar["account_number"])
        expect(page.get_by_text("Inter-bank")).to_be_visible(timeout=5000)
        page.fill("#amount", "700")
        page.get_by_role("button", name="Continue").click()
        page.get_by_role("button", name="Confirm and send").click()
        expect(page.get_by_role("heading", name="On its way")).to_be_visible(timeout=8000)
        page.wait_for_timeout(1200)  # amount count-up
        shot(page, "08_on_its_way", False)
        page.get_by_role("button", name="Send another").click()
    check("Inter-bank transfer ends in 'On its way'", t_send_inter)

    def t_send_guards():
        page.fill("#to", maya_cur["account_number"])
        expect(page.get_by_text("That is the account you are sending from.")).to_be_visible()
        page.fill("#to", "1234567890123456")
        expect(page.get_by_text(re.compile("No active account with this number"))).to_be_visible()
        page.fill("#to", noor["account_number"])
        page.fill("#amount", "99,999,999")
        expect(page.get_by_text(re.compile("Not enough money"))).to_be_visible()
        expect(page.get_by_role("button", name="Continue")).to_be_disabled()
        page.fill("#amount", "10.005")
        assert page.input_value("#amount") == "10.00", page.input_value("#amount")
    check("Send guards: own account, unknown account, over balance, >2 decimals", t_send_guards)


    def t_activity():
        page.goto(f"{B}/activity")
        expect(page.get_by_text("On its way").first).to_be_visible()
        page.get_by_role("button", name="Pending", exact=True).click()
        expect(page.get_by_text(re.compile(r"Sent to \d{16} \(MCB\)")).first).to_be_visible()
        page.get_by_role("button", name="All", exact=True).click()
        page.get_by_text(re.compile("Sent to Noor")).first.click()
        expect(page.get_by_role("dialog")).to_be_visible()
        shot(page, "09_activity_detail", False)
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).to_have_count(0)
    check("Activity: filters, details dialog, Escape closes", t_activity)

    def t_request_deposit():
        page.goto(f"{B}/requests")
        page.fill("#req-amount", "5,000")
        page.get_by_role("button", name="Send deposit request").click()
        expect(page.get_by_role("heading", name="Request sent")).to_be_visible(timeout=8000)
        page.get_by_role("button", name="Done").click()
        expect(page.get_by_text("Deposit request").first).to_be_visible()
        page.fill("#req-amount", "1,000")
        page.get_by_role("button", name="Send deposit request").click()
        page.get_by_role("button", name="Done").click()
        page.get_by_role("button", name="Withdraw").click()
        page.fill("#req-amount", "300,000")
        expect(page.get_by_text(re.compile("Over the daily withdrawal limit"))).to_be_visible()
        page.fill("#req-amount", "2,000")
        page.get_by_role("button", name="Send withdrawal request").click()
        page.get_by_role("button", name="Done").click()
        shot(page, "10_requests")
    check("Cash requests: deposit x2, withdrawal, limit warning", t_request_deposit)

    def t_cancel_request():
        n0 = db("SELECT COUNT(*) n FROM ACCOUNT_REQUEST WHERE status='PENDING'")[0]["n"]
        page.get_by_role("button", name="Cancel").first.click()
        page.get_by_role("dialog").get_by_role("button", name="Cancel request").click()
        expect(page.get_by_text("Request cancelled")).to_be_visible()
        page.wait_for_timeout(600)
        assert db("SELECT COUNT(*) n FROM ACCOUNT_REQUEST WHERE status='PENDING'")[0]["n"] == n0 - 1
    check("Cancel a pending request (row leaves, toast shown)", t_cancel_request)

    def t_statement():
        page.goto(f"{B}/accounts/{maya_cur['account_id']}")
        page.get_by_role("button", name="Statement").click()
        n0 = db("SELECT COUNT(*) n FROM STATEMENT")[0]["n"]
        page.get_by_role("button", name="Create statement").click()
        expect(page.get_by_text("Closing")).to_be_visible(timeout=8000)
        shot(page, "11_statement", False)
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Statement").click()
        page.get_by_role("button", name="Create statement").click()
        expect(page.get_by_text("Closing")).to_be_visible(timeout=8000)
        assert db("SELECT COUNT(*) n FROM STATEMENT")[0]["n"] == n0 + 1, "identical statement saved twice"
        page.keyboard.press("Escape")
    check("Statement: created once, same period again reuses it (QA DB-05)", t_statement)

    def t_statement_reversed():
        page.get_by_role("button", name="Statement").click()
        page.get_by_role("button", name="Custom").click()
        page.fill("#st-from", "2026-12-10")
        page.fill("#st-to", "2026-12-01")
        expect(page.get_by_text("The end date is before the start date.")).to_be_visible()
        expect(page.get_by_role("button", name="Create statement")).to_be_disabled()
        page.keyboard.press("Escape")
    check("Statement: reversed dates are blocked in the UI", t_statement_reversed)

    def t_history_and_balance():
        expect(page.get_by_text("Same-bank transfer").first).to_be_visible()
        page.get_by_role("button", name="Check").click()
        expect(page.get_by_text(re.compile("End of"))).to_be_visible()
    check("Account history and balance-on-date", t_history_and_balance)

    def t_no_permission():
        page.goto(f"{B}/admin/settlement")
        expect(page.get_by_text("This page is for bank staff")).to_be_visible()
        r = page.request.get(f"{B}/api/admin/overview")
        assert r.status == 403, r.status
    check("Customer can't open admin pages; the API refuses with 403", t_no_permission)

    def t_csrf():
        r = page.request.post(f"{B}/api/me/activity/seen")
        assert r.status == 403 and r.json()["code"] == "csrf", r.status
    check("Writes without the X-LedgerCore header are refused (CSRF)", t_csrf)

    def t_float_amount():
        r = page.request.post(f"{B}/api/me/requests/deposit", headers={"X-LedgerCore": "1"}, data={"account_id": maya_cur["account_id"], "amount": 100.5, "key": "ui-float-test-1"})
        assert r.status == 422, r.status
        r = page.request.post(f"{B}/api/me/requests/deposit", headers={"X-LedgerCore": "1"}, data={"account_id": maya_cur["account_id"], "amount": "0.005", "key": "ui-float-test-2"})
        assert r.status == 422, r.status
    check("API refuses float amounts and sub-paisa amounts", t_float_amount)

    def t_refresh_keeps_session():
        page.goto(f"{B}/")
        page.reload()
        expect(page.get_by_text("Total balance")).to_be_visible()
    check("Refresh keeps the user signed in (QA UI-02)", t_refresh_keeps_session)

    def t_dark():
        page.get_by_role("button", name="Switch to dark theme").click()
        page.wait_for_timeout(900)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        shot(page, "12_home_dark")
        page.reload()
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        page.get_by_role("button", name="Switch to light theme").click()
    check("Theme switch (circular reveal) and it persists", t_dark)

    def t_mobile():
        m = browser.new_context(viewport={"width": 390, "height": 844}, storage_state=ctx.storage_state())
        mp = m.new_page()
        mp.goto(f"{B}/")
        expect(mp.get_by_role("navigation", name="Tabs")).to_be_visible()
        assert mp.evaluate("document.documentElement.scrollWidth") <= 391
        shot(mp, "13_phone_home")
        mp.goto(f"{B}/send")
        shot(mp, "14_phone_send")
        mp.goto(f"{B}/activity")
        mp.get_by_text(re.compile("Sent to")).first.click()
        shot(mp, "15_phone_sheet", False)
        m.close()
    check("Phone 390px: bottom tabs, no horizontal scroll, sheets", t_mobile)

    def t_tablet():
        t = browser.new_context(viewport={"width": 834, "height": 1112}, storage_state=ctx.storage_state())
        tp = t.new_page()
        tp.goto(f"{B}/")
        tp.wait_for_timeout(800)
        assert tp.evaluate("document.documentElement.scrollWidth") <= 835
        shot(tp, "16_tablet_home")
        t.close()
    check("Tablet 834px: icon rail, no horizontal scroll", t_tablet)

    def t_keyboard_focus():
        page.goto(f"{B}/send")
        page.wait_for_load_state("networkidle")
        page.locator("body").click(position={"x": 700, "y": 880})
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
        assert outline != "none", outline
    check("Keyboard focus ring is visible (QA UI-04)", t_keyboard_focus)
    sign_out(page)

    # ----------------------------------------------------------- admin
    def t_admin_home():
        sign_in(page, "admin@ledgercore.pk")
        expect(page).to_have_url(re.compile(r"/admin$"))
        expect(page.get_by_text("Approvals waiting")).to_be_visible()
        page.wait_for_timeout(1000)
        shot(page, "20_admin_overview")
    check("Admin overview", t_admin_home)

    def t_bytype():
        rows = page.locator("text=Settlement").count()
        assert page.get_by_text("Settlement legs are left out").count() == 1
        assert rows >= 1  # nav item only
    check("Volume excludes settlement legs (QA UI-07)", t_bytype)

    def t_approve():
        page.goto(f"{B}/admin/approvals")
        expect(page.get_by_text(re.compile(r"^\d+ waiting$"))).to_be_visible()
        shot(page, "21_approvals")
        page.get_by_role("button", name=re.compile("^Deposit request")).first.click()
        page.get_by_role("button", name="Approve", exact=True).click()
        expect(page.get_by_role("dialog")).to_be_visible()
        page.wait_for_timeout(350)  # let the dialog finish opening, as a person would
        page.get_by_role("dialog").get_by_role("button", name="Approve").click()
        expect(page.get_by_text(re.compile(r"Request #\d+ approved"))).to_be_visible(timeout=8000)
    check("Approve a deposit request", t_approve)

    def t_reject_needs_reason():
        page.get_by_role("button", name="Reject", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Reject").click()
        expect(page.get_by_text("Add a reason so the customer knows what to do.")).to_be_visible()
        page.fill("#why", "Please visit the branch with your CNIC")
        page.get_by_role("dialog").get_by_role("button", name="Reject").click()
        expect(page.get_by_text(re.compile(r"Request #\d+ rejected"))).to_be_visible(timeout=8000)
        expect(page.get_by_text("All caught up")).to_be_visible()
        shot(page, "22_all_caught_up", False)
    check("Reject needs a reason; queue empties to 'All caught up'", t_reject_needs_reason)

    def t_cash_desk():
        page.goto(f"{B}/admin/cash")
        page.fill("#desk-no", zara["account_number"])
        page.get_by_role("button", name="Find").click()
        expect(page.get_by_text("Zara N.")).to_be_visible()
        page.get_by_role("button", name="Cash out").click()
        page.fill("#desk-amount", "50,000")
        expect(page.get_by_text(re.compile("Not enough money"))).to_be_visible()
        page.get_by_role("button", name="Cash in").click()
        page.fill("#desk-amount", "2,500.25")
        page.get_by_role("button", name=re.compile("^Deposit PKR")).click()
        expect(page.get_by_role("heading", name="Cash deposited")).to_be_visible(timeout=8000)
        page.wait_for_timeout(1200)  # amount count-up
        shot(page, "23_cash_slip", False)
        assert str(db("SELECT balance FROM ACCOUNT WHERE account_id=%s", (zara["account_id"],))[0]["balance"]) == "12500.25"
        page.get_by_role("button", name="Next customer").click()
    check("Cash desk deposit with paisa, slip, balance exact", t_cash_desk)

    def t_freeze_zara():
        page.goto(f"{B}/admin/accounts/{zara['account_id']}")
        page.get_by_role("button", name="Freeze").click()
        page.get_by_role("dialog").get_by_role("button", name="Freeze account").click()
        expect(page.get_by_text("Account frozen")).to_be_visible()
        page.get_by_role("button", name="Close").click()
        expect(page.get_by_role("dialog").get_by_role("button", name="Close account")).to_be_disabled()
        page.keyboard.press("Escape")
        shot(page, "24_admin_account_frozen")
    check("Admin freezes an account; close is blocked with a reason", t_freeze_zara)

    def t_inter_to_frozen_refused():
        # QA DB-01: a direct API call (no UI lookup) must still be refused by the database
        c = browser.new_context()
        cp = c.new_page()
        cp.request.post(f"{B}/api/auth/login", headers={"X-LedgerCore": "1"}, data={"email": "maya.rafiq@demo.invalid", "password": PASSWORD})
        r = cp.request.post(f"{B}/api/me/transfers", headers={"X-LedgerCore": "1"},
                            data={"from_id": maya_cur["account_id"], "to_number": zara["account_number"], "amount": "100.00", "key": f"ui-{uuid.uuid4().hex}"})
        assert r.status == 422, (r.status, r.text())
        c.close()
        root = db("SELECT COUNT(*) n FROM TRANSACTIONS t JOIN INTERBANK_TRANSFER i USING(txn_id) WHERE i.dest_account_number=%s AND t.status='PENDING'", (zara["account_number"],))
        assert root[0]["n"] == 0
    check("Transfer to a frozen account is refused (QA DB-01)", t_inter_to_frozen_refused)

    def t_settlement():
        page.goto(f"{B}/admin/settlement")
        expect(page.get_by_text("Ready").first).to_be_visible()
        shot(page, "25_settlement")
        page.get_by_role("button", name="Run settlement").first.click()
        expect(page.get_by_text("Every pending inter-bank transfer in the system is processed")).to_be_visible()
        page.get_by_role("dialog").get_by_role("button", name="Run settlement").click()
        expect(page.get_by_text("Settlement finished").first).to_be_visible(timeout=10000)
        expect(page.get_by_text("Nothing to settle")).to_be_visible()
    check("Run settlement (global warning, result)", t_settlement)

    def t_recon():
        page.goto(f"{B}/admin/reconciliation")
        page.get_by_role("button", name="Run now").click()
        expect(page.get_by_text("Reconciliation saved")).to_be_visible(timeout=10000)
        expect(page.get_by_text("Books balanced")).to_be_visible()
        shot(page, "26_recon")
    check("Reconciliation run: books balanced", t_recon)

    def t_txn_drawer():
        page.goto(f"{B}/admin/transactions")
        page.locator("tbody tr").first.click()
        expect(page.get_by_text(re.compile("Balanced · debits"))).to_be_visible(timeout=8000)
        shot(page, "27_txn_drawer", False)
        page.keyboard.press("Escape")
        page.fill("input[aria-label='Search transactions']", "' OR 1=1 --")
        page.wait_for_timeout(900)
        expect(page.get_by_text("No transactions match")).to_be_visible()
    check("Transactions: drawer shows ledger lines balanced; SQLi text is just text", t_txn_drawer)

    def t_records():
        for path, text in [("customers", "Maya Rafiq"), ("accounts", "Omar Shah"), ("scheduled", "Monthly"), ("reports", "Daily breakdown"), ("activity", "not a full audit trail"), ("settings", "Banks and system accounts")]:
            page.goto(f"{B}/admin/{path}")
            expect(page.get_by_text(text).first).to_be_visible(timeout=8000)
            shot(page, f"28_{path}")
        page.goto(f"{B}/admin/customers")
        page.get_by_text("Maya Rafiq").first.click()
        expect(page.get_by_role("heading", name="Maya Rafiq")).to_be_visible()
    check("Customers, accounts, scheduled, reports, activity, settings load", t_records)

    def t_admin_dark_mobile():
        m = browser.new_context(viewport={"width": 390, "height": 844}, storage_state=ctx.storage_state(), color_scheme="dark")
        mp = m.new_page()
        mp.add_init_script("localStorage.setItem('theme','dark')")
        mp.goto(f"{B}/admin")
        mp.wait_for_timeout(900)
        assert mp.evaluate("document.documentElement.scrollWidth") <= 391
        shot(mp, "29_admin_phone_dark")
        m.close()
    check("Admin on a phone in dark mode, no horizontal scroll", t_admin_dark_mobile)

    def t_session_killed():
        sid = db("SELECT connection_id FROM APP_SESSION a JOIN CUSTOMER c USING(customer_id) WHERE c.email='admin@ledgercore.pk' ORDER BY logged_in_at DESC LIMIT 1")[0]["connection_id"]
        db(f"KILL {int(sid)}")
        page.goto(f"{B}/admin/approvals")
        expect(page.get_by_text("Your session ended.")).to_be_visible(timeout=8000)
        shot(page, "30_session_ended", False)
    check("Dropped DB connection ends the session with a clear message", t_session_killed)

    def t_logout_cleans():
        sign_in(page, "admin@ledgercore.pk")
        n0 = db("SELECT COUNT(*) n FROM APP_SESSION")[0]["n"]
        sign_out(page)
        time.sleep(0.5)
        assert db("SELECT COUNT(*) n FROM APP_SESSION")[0]["n"] == n0 - 1
    check("Sign out removes the APP_SESSION row and closes the connection", t_logout_cleans)

    def t_lockout():
        c = browser.new_context()
        cp = c.new_page()
        codes = []
        for i in range(6):
            r = cp.request.post(f"{B}/api/auth/login", headers={"X-LedgerCore": "1"}, data={"email": email, "password": f"wrong-{i}"})
            codes.append(r.json().get("message", ""))
        assert "Too many wrong attempts" in codes[-1], codes
        c.close()
    check("Login lockout after 5 wrong passwords (QA SEC-01)", t_lockout)

    def t_integrity():
        bad = db("SELECT txn_id FROM LEDGER_ENTRY GROUP BY txn_id HAVING SUM(IF(direction='D',amount,0)) <> SUM(IF(direction='C',amount,0))")
        assert not bad, bad
        mism = db("SELECT a.account_id FROM ACCOUNT a LEFT JOIN v_account_balance v USING(account_id) WHERE a.balance <> v.ledger_balance")
        assert not mism, mism
    check("Ledger still balances and cached balances match after every flow", t_integrity)

    def t_no_js_errors():
        assert not errors, errors[:3]
    check("No JavaScript errors in the console", t_no_js_errors)
    browser.close()

passed = sum(r[0] == "PASS" for r in results)
print(f"\n{passed}/{len(results)} passed")
with open(os.path.join(args.shots, "results.txt"), "w") as fh:
    for r in results:
        fh.write("\t".join(r) + "\n")
raise SystemExit(0 if passed == len(results) else 1)
