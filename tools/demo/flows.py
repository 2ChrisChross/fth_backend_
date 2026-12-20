"""The 26 scripted browser flows: walk the stateful flows through the real pages
and check each result on the server. Prints PASS or FAIL per flow; exits 1 if
any fail, with a screenshot of each failure in OUT."""

import json
import re
import tempfile
import time
from pathlib import Path

from .api import Api
from .browser import PlaywrightTimeout, sign_in, sign_in_staff, sync_playwright
from .orders import JPEG, make_order
from .pages import PORTALS
from .skip_ahead import skip_ahead_in_thread

# A phone held upright, as the owner's (capstone ticket 49): touch, not a mouse.
PHONE = {
    "viewport": {"width": 360, "height": 640},
    "has_touch": True,
    "is_mobile": True,
}
# The same phone held sideways: wide enough for Staff tables, with the tab bar.
PHONE_SIDEWAYS = {**PHONE, "viewport": {"width": 740, "height": 360}}


def more_items_reachable(page):
    """Open the phone's More panel and touch-scroll it both ways. Returns
    (first item reached, last item reached, still open): each item counts as
    reached once it is wholly on the screen and above the bottom tab bar."""
    page.locator("[data-fth-more-toggle]").tap()
    panel = page.locator("[data-fth-more]")
    panel.wait_for(state="visible")
    items = panel.locator(".fth-nav-item")
    cdp = page.context.new_cdp_session(page)

    def shown(item):
        box = item.bounding_box()
        tabbar = page.locator(".fth-tabbar").bounding_box()
        return box["y"] >= 0 and box["y"] + box["height"] <= tabbar["y"]

    def swipe(x, y, finger_moves):
        """A finger drags `finger_moves` px down (up if negative) from (x, y).
        Real touch events: headless Chromium ignores a synthesized touch
        scroll gesture."""
        touch = "Input.dispatchTouchEvent"
        cdp.send(touch, {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for step in range(1, 11):
            point = {"x": x, "y": y + finger_moves * step / 10}
            cdp.send(touch, {"type": "touchMove", "touchPoints": [point]})
            page.wait_for_timeout(16)
        cdp.send(touch, {"type": "touchEnd", "touchPoints": []})
        page.wait_for_timeout(300)

    def reach(item, finger_moves):
        for _ in range(8):
            if shown(item):
                return True
            box = panel.bounding_box()
            # A finger on the middle of the panel's part on the screen.
            top = max(box["y"], 0)
            bottom = min(box["y"] + box["height"], page.viewport_size["height"])
            swipe(box["x"] + box["width"] / 2, (top + bottom) / 2, finger_moves)
        return shown(item)

    first = reach(items.first, 200)  # finger down: back to the top
    last = reach(items.last, -200)  # finger up: on to the end
    return first, last, panel.is_visible()


# The focused item, if a bar covers it: [entirely hidden, its name].
FOCUS_HIDDEN = """() => {
    const item = document.activeElement;
    const bars = ".fth-tabbar, .fth-topbar, [data-fth-more]";
    if (!item || item === document.body || item.closest(bars)) return null;
    const edge = (selector) => document.querySelector(selector).getBoundingClientRect();
    const box = item.getBoundingClientRect();
    const top = Math.max(box.top, edge(".fth-topbar").bottom);
    const bottom = Math.min(box.bottom, edge(".fth-tabbar").top);
    const name = (item.innerText || item.name || item.tagName).trim();
    return [bottom - top <= 0, name.slice(0, 40)];
}"""


def focus_hidden_by_bars(page, presses=60):
    """Tab forward through the page, then back: the names of focused items
    the sticky top bar or the fixed tab bar hid entirely (WCAG 2.4.11)."""
    hidden = []
    for key in ["Tab"] * presses + ["Shift+Tab"] * (presses // 2):
        page.keyboard.press(key)
        found = page.evaluate(FOCUS_HIDDEN)
        if found and found[0]:
            hidden.append(found[1])
    return hidden


# Boxes inside `root` that stick out sideways past the box holding them,
# where that box doesn't scroll: cut off or overlapping on a narrow screen.
STICKING_OUT = """(root) => {
    const found = [];
    for (const item of document.querySelector(root).querySelectorAll("*")) {
        const holder = item.parentElement;
        const style = getComputedStyle(holder);
        if (/(auto|scroll)/.test(style.overflowX)) continue;
        const box = item.getBoundingClientRect();
        const edge = holder.getBoundingClientRect();
        if (!box.width || item.closest("svg")) continue;
        const right = edge.right - parseFloat(style.borderRightWidth);
        const left = edge.left + parseFloat(style.borderLeftWidth);
        const name = item.name || item.tagName.toLowerCase();
        if (box.right > right + 1.5 || box.left < left - 1.5) found.push(name);
    }
    return found;
}"""


def sticking_out(page, root):
    """The names of boxes in `root` wider than their place (STICKING_OUT)."""
    return page.evaluate(STICKING_OUT, root)


# Bottom-tab label words cut in two: a line of the label that is only part
# of a word (the label's lines, as the browser broke them).
TAB_WORDS_CUT = """() => {
    const cut = [];
    for (const label of document.querySelectorAll(".fth-tab-label")) {
        const words = label.textContent.trim().split(/\\s+/);
        const range = document.createRange();
        const text = label.firstChild;
        let line = "", top = null;
        const lines = [];
        for (let i = 0; i < text.length; i += 1) {
            range.setStart(text, i);
            range.setEnd(text, i + 1);
            const y = Math.round(range.getBoundingClientRect().top);
            if (top !== null && y !== top) { lines.push(line); line = ""; }
            top = y;
            line += text.data[i];
        }
        lines.push(line);
        const pieces = lines.flatMap((one) => one.trim().split(/\\s+/));
        if (pieces.some((piece) => piece && !words.includes(piece))) {
            cut.push(lines.map((one) => one.trim()).join(" | "));
        }
    }
    return cut;
}"""


def run(options, out=None):
    origin = options.origin
    out = Path(out or Path(tempfile.gettempdir()) / f"fth-demo-flows-{options.db}")
    out.mkdir(parents=True, exist_ok=True)
    photo = out / "photo.jpg"
    photo.write_bytes(JPEG)
    api = Api(origin)
    report = []

    def make(*args, **kwargs):
        return make_order(api, *args, **kwargs)

    # Waits for a condition instead of a fixed sleep. A wait that runs out
    # does not fail the flow by itself: the check after it decides.
    tokens = {}

    def order_now(order_id, buyer="demo_buyer"):
        """The Order as its Buyer's API shows it now (one sign-in per Buyer)."""
        if buyer not in tokens:
            tokens[buyer] = api.login("businesses", buyer)
        path = f"/api/businesses/v3/orders/{order_id}/"
        return api.call("GET", path, tokens[buyer])[1]

    def until(page, read, done, seconds=15):
        """Read until `done(value)` or `seconds` pass; return the last value.

        Pauses through `page`, not time.sleep: Playwright's sync API runs
        event handlers (the file chooser, dialogs) only during its own calls."""
        give_up = time.monotonic() + seconds
        while True:
            value = read()
            if done(value) or time.monotonic() > give_up:
                return value
            page.wait_for_timeout(300)

    def payment_status(order_id):
        return (order_now(order_id).get("payment") or {}).get("status")

    def wait_for(locator, state="visible", seconds=15):
        try:
            locator.wait_for(state=state, timeout=seconds * 1000)
        except PlaywrightTimeout:
            pass

    def loaded(page):
        """The page has loaded and its scripts have fetched what they show."""
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except PlaywrightTimeout:
            pass

    def back_on_dashboard(page):
        """Fake GCash has sent the Buyer back to the dashboard, loaded."""
        try:
            page.wait_for_url("**/dashboard/**", timeout=15000)
        except PlaywrightTimeout:
            return
        loaded(page)

    def check(name, ok, detail="", page=None):
        report.append(("PASS" if ok else "FAIL", name, detail))
        print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not ok and page:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower())[:50]
            page.screenshot(path=str(out / f"flow-{slug}.png"), full_page=True)

    def portal(browser, kind, user):
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.on(
            "dialog",
            lambda d: d.accept("Demo reason") if d.type == "prompt" else d.accept(),
        )
        page.on("filechooser", lambda fc: fc.set_files(str(photo)))
        sign_in(page, origin, PORTALS[kind], user)
        page.dash = origin + PORTALS[kind].dashboard
        return page

    def show(page, panel):
        page.goto(f"{page.dash}#{panel}")
        page.reload()
        loaded(page)

    def card(page, order_id):
        # Orders in look D (UI refresh ticket 06): open the Order by its link,
        # #orders/<order_id>, freshly loaded, and use the open Order.
        if page.locator(".fth-orders").count():
            page.goto(f"{page.dash}#orders/{order_id}")
            page.reload()
            loaded(page)
            title = page.locator(
                ".fth-orders-sub", has_text=re.compile(rf"^Order #{order_id}( |$)")
            )
            return page.locator(".fth-orders-detail", has=title).first
        title = page.locator("h2", has_text=re.compile(rf"^(Order )?#{order_id} "))
        return page.locator("article", has=title).first

    def staff(browser):
        page = browser.new_context().new_page()
        page.on("dialog", lambda d: d.accept())
        sign_in_staff(page, origin)
        return page

    def confirm_dialog(page):
        """Answer yes in the shared confirm dialog (fthLook.confirm), which
        Staff buttons with data-confirm open instead of window.confirm()."""
        page.locator("dialog[open] .fth-dialog-actions button").last.click()

    def report_problem(page, target, kind, note):
        card(page, target).get_by_role("button", name="Report a problem").click()
        dialog = page.locator("dialog[open]")
        dialog.locator("select[name=kind]").select_option(kind)
        dialog.locator("textarea, input[name=note]").first.fill(note)
        dialog.get_by_role("button", name="Send report").click()
        until(page, lambda: order_now(target).get("problem_reported_at"), bool)

    def propose(buyer, key):
        token = api.login("businesses", buyer)
        body = {
            "listing_id": 1,
            "quantity_kg": "5",
            "agreed_price_per_kg": "40",
            "idempotency_key": key,
        }
        return api.call("POST", "/api/businesses/v3/orders/", token, body)[0]

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # 1. Mover: Add to a Trip -> Create trip -> Picked up -> Arrived (photo)
        oid = make("chosen")
        mover = portal(browser, "mover", "demo_mover")
        show(mover, "orders")
        # Mine in look D (UI refresh ticket 11): Add to a Trip opens the Trip
        # dialog with this Delivery ticked.
        card(mover, oid).get_by_role("button", name="Add to a Trip").click()
        mover.locator("dialog[open]").get_by_role("button", name="Create trip").click()
        wait_for(mover.locator("#v3-trip-dialog"), "hidden")  # closes once saved
        check(
            "Mover: Create trip puts the Delivery on a Trip",
            "Trip #" in card(mover, oid).inner_text(),
            page=mover,
        )
        card(mover, oid).get_by_role("button", name=re.compile("Picked up")).click()
        confirm_dialog(mover)
        until(mover, lambda: order_now(oid)["status"], lambda s: s == "picked_up")
        status = api.order(oid)["status"]
        check("Mover: Picked up", status == "picked_up", status, mover)
        card(mover, oid).get_by_role("button", name=re.compile("Arrived")).click()
        until(mover, lambda: order_now(oid)["status"], lambda s: s == "arrived")
        loaded(mover)
        status = api.order(oid)["status"]
        check("Mover: Arrived (take photo)", status == "arrived", status, mover)
        vehicle_text = mover.locator("select").nth(1).inner_text()
        check(
            "Mover: Vehicle names read well",
            "null" not in vehicle_text,
            vehicle_text.strip()[:60],
            mover,
        )

        # 2. Buyer pays on the Fake GCash page (Pay) and declines another (Decline)
        buyer = portal(browser, "buyer", "demo_buyer")
        for action, expected in (("Pay", "succeeded"), ("Decline", None)):
            target = oid if action == "Pay" else make("arrived")
            show(buyer, "orders")
            pay = re.compile("Pay .* with GCash")
            card(buyer, target).get_by_role("button", name=pay).click()
            buyer.wait_for_url("**/fake-gcash/**")
            has_qr = buyer.locator(".qr svg").count() == 1
            buyer.get_by_role("button", name=re.compile(f"^{action}")).click()
            back_on_dashboard(buyer)
            until(buyer, lambda: payment_status(target), lambda s: s == expected)
            status = (api.order(target).get("payment") or {}).get("status")
            check(
                f"Buyer: Fake GCash {action} (QR shown: {has_qr})",
                status == expected and "/dashboard/" in buyer.url,
                f"{status} → {buyer.url.split('?')[-1]}",
                buyer,
            )
            shown = buyer.locator("main").inner_text()
            check(
                f"Buyer: dashboard says how {action} went",
                bool(re.search("paid|Payment|not paid|failed", shown, re.I)),
                page=buyer,
            )
        status = api.order(oid)["status"]
        check("Order completes once paid", status == "completed", status)

        # 3. Fake GCash Payouts page: Received and Failed; Staff retry the failed one
        st = staff(browser)
        st.goto(origin + "/api/payments/fake-gcash/payouts/")
        waiting = st.locator("table").first
        received = st.get_by_role("button", name="Received")
        rows = waiting.locator("tr", has=received)
        count = rows.count()
        rows.first.get_by_role("button", name="Received").click()
        st.wait_for_timeout(800)
        failed = st.get_by_role("button", name="Failed")
        waiting.locator("tr", has=failed).first.get_by_role(
            "button", name="Failed"
        ).click()
        st.wait_for_timeout(800)
        finished = st.locator("table").last.inner_text()
        check(
            "Fake Payouts: Received and Failed",
            count == 2 and "Paid out" in finished and "Failed" in finished,
            f"{count} waiting before",
            st,
        )
        st.goto(origin + "/dashboard/payouts/")
        retry = st.get_by_role("button", name="Retry")
        had_retry = retry.count() > 0
        if had_retry:
            retry.first.click()
            confirm_dialog(st)
            st.wait_for_timeout(1000)
        st.goto(origin + "/api/payments/fake-gcash/payouts/")
        check(
            "Staff: Retry a failed Payout",
            had_retry and st.get_by_role("button", name="Received").count() == 1,
            f"retry button: {had_retry}",
            st,
        )

        # 4. Unchosen Delivery: Buyer chooses Buyer Pickup on one, cancels another
        buyer2 = portal(browser, "buyer", "demo_buyer2")
        for choice in ("buyer_pickup", "cancel"):
            name = f"Buyer: Cancel or collect it ({choice})"
            target = make("accepted", "demo_buyer2")
            skip_ahead_in_thread(target, 49)
            show(buyer2, "orders")
            button = card(buyer2, target).get_by_role(
                "button", name="Cancel or collect it"
            )
            if not button.count():
                check(name, False, "button not shown", buyer2)
                continue
            button.click()
            wait_for(buyer2.locator("dialog[open]"))
            buyer2.locator(f"dialog[open] input[value={choice}]").check()
            buyer2.locator("dialog[open]").get_by_role(
                "button", name="Confirm choice"
            ).click()
            until(
                buyer2,
                lambda: order_now(target, "demo_buyer2"),
                lambda o: o["status"] == "cancelled" or o["fulfilment"] == choice,
            )
            o = api.order(target, "demo_buyer2")
            if choice == "cancel":
                ok = o["status"] == "cancelled"
            else:
                ok = o["fulfilment"] == "buyer_pickup"
            check(name, ok, f"{o['status']} / {o['fulfilment']}", buyer2)

        # 5. Report a problem -> Staff settle -> Buyer pays the settled amount
        target = make("arrived")
        show(buyer, "orders")
        report_problem(buyer, target, "short", "5 kg missing")
        check(
            "Buyer: Report a problem",
            bool(api.order(target).get("problem_reported_at")),
            page=buyer,
        )
        st.goto(f"{origin}/dashboard/marketplace-orders/{target}/")
        form = st.locator("form", has=st.get_by_role("button", name="Settle"))
        form.locator("input[name=amount]").fill("700.00")
        form.locator("input[name=farmer_shortfall]").fill("100.00")
        form.get_by_role("button", name="Settle").click()
        confirm_dialog(st)
        until(st, lambda: order_now(target).get("problem_settled_at"), bool)
        o = api.order(target)
        check(
            "Staff: Settle the reported problem",
            bool(o.get("problem_settled_at")),
            str(o.get("total")),
            st,
        )
        show(buyer, "orders")
        pay = card(buyer, target).get_by_role("button", name=re.compile("Pay"))
        check(
            "Buyer: pay button shows the settled amount",
            "700.00" in pay.inner_text(),
            pay.inner_text(),
            buyer,
        )

        # 6. A Payment that clears while a Problem is open is flagged; Staff sort it
        target = make("arrived")
        show(buyer, "orders")
        card(buyer, target).get_by_role(
            "button", name=re.compile("Pay .* with GCash")
        ).click()
        buyer.wait_for_url("**/fake-gcash/**")
        checkout = buyer.url
        skip_ahead_in_thread(target, 2)
        show(buyer, "orders")
        report_problem(buyer, target, "damaged", "Bruised")
        buyer.goto(checkout)
        buyer.get_by_role("button", name=re.compile("^Pay")).click()
        back_on_dashboard(buyer)
        st.goto(origin + "/dashboard/marketplace-orders/")
        sort = st.get_by_role("button", name="Mark sorted out")
        had = sort.count() > 0
        if had:
            notes = st.locator("form", has=sort.first).locator(
                "input[name=note], textarea"
            )
            if notes.count():
                notes.first.fill("Refunded by hand")
            sort.first.click()
            st.wait_for_timeout(1000)
        check(
            "Staff: Mark sorted out a flagged Payment",
            had and st.get_by_role("button", name="Mark sorted out").count() == 0,
            f"flagged shown: {had}",
            st,
        )

        # 7. Unpaid: close, Buyer blocked, Staff lift the block
        target = make("arrived", "demo_buyer2")
        skip_ahead_in_thread(target, 25)
        st.goto(f"{origin}/dashboard/marketplace-orders/{target}/")
        st.get_by_role("button", name="Close as Unpaid").click()
        confirm_dialog(st)
        st.wait_for_timeout(1000)
        blocked = propose("demo_buyer2", "11111111-1111-4111-8111-%012d" % target)
        check(
            "Staff: Close as Unpaid blocks the Buyer", blocked >= 400, str(blocked), st
        )
        st.goto(f"{origin}/dashboard/marketplace-orders/{target}/")
        lift = st.get_by_role("button", name="Lift the block")
        form = st.locator("form", has=lift)
        form.locator("input[name=note]").fill("Paid in cash")
        form.get_by_role("button", name="Lift the block").click()
        confirm_dialog(st)
        st.wait_for_timeout(1000)
        again = propose("demo_buyer2", "22222222-2222-4222-8222-%012d" % target)
        check("Staff: Lift the block", again == 201, str(again), st)

        # 8. Farmer: Operating expense and Growth photo with valid values
        farmer = portal(browser, "farmer", "demo_farmer")
        show(farmer, "farms")
        # Rarely used Crop actions are under the Crop card's "More" (ticket 10).
        crop_more = farmer.locator(".farms-crop .farms-more-button").first
        crop_more.click()
        farmer.get_by_role("button", name="Operating expenses").first.click()
        d = farmer.locator("dialog[open]")
        wait_for(d)
        d.locator("[name=tag]").fill("Fertiliser")
        d.locator("[name=amount]").fill("250")
        d.get_by_role("button", name="Add expense").click()
        # Not "Fertiliser": the field's hint says "For example Fertiliser."
        until(farmer, d.inner_text, lambda t: "Expense saved" in t)
        text = d.inner_text()
        check(
            "Farmer: Add expense",
            "Expense saved" in text,
            text[-120:].replace("\n", " "),
            farmer,
        )
        farmer.keyboard.press("Escape")
        crop_more.click()
        farmer.get_by_role("button", name="Growth photos").first.click()
        d = farmer.locator("dialog[open]")
        wait_for(d)
        d.locator("input[type=file]").set_input_files(str(photo))
        d.get_by_role("button", name="Upload photo").click()
        until(
            farmer,
            d.inner_text,
            lambda t: "Photo added" in t and "No growth photos yet" not in t,
        )
        text = d.inner_text()
        check(
            "Farmer: Upload growth photo",
            "No growth photos yet" not in text,
            text[-150:].replace("\n", " "),
            farmer,
        )

        # 9. Phone: the Staff dashboard's More panel (18 items, taller than
        # the screen) scrolls to its first and last items, and Tab never
        # leaves the focused item under the top bar or tab bar (ticket 49)
        phone = browser.new_context(**PHONE).new_page()
        sign_in_staff(phone, origin)
        phone.goto(origin + "/dashboard/")
        first, last, still_open = more_items_reachable(phone)
        check(
            "Phone: More menu scrolls to its first and last items",
            first and last and still_open,
            f"first: {first}, last: {last}, open: {still_open}",
            phone,
        )
        # The Farmers list is longer than the screen: Tab past its bottom edge
        # and back past its top edge.
        phone.keyboard.press("Escape")
        phone.goto(origin + "/dashboard/farmers/")
        hidden = focus_hidden_by_bars(phone)
        check(
            "Phone: Tab never hides the focused item behind the bars",
            not hidden,
            ", ".join(sorted(set(hidden)))[:120],
            phone,
        )

        # 10. Phone: the Farmer's Crop calendar fits a 360px screen (its Start
        # and End dates stuck out of the dialog side by side; ticket 49)
        farmer_phone = browser.new_context(**PHONE).new_page()
        sign_in(farmer_phone, origin, PORTALS["farmer"], "demo_farmer")
        farmer_phone.dash = origin + PORTALS["farmer"].dashboard
        show(farmer_phone, "farms")
        add = farmer_phone.get_by_role("button", name="Add crop calendar")
        if not add.count():
            farmer_phone.locator(".farms-crop .farms-more-button").first.tap()
            add = farmer_phone.get_by_role("button", name="Edit crop calendar")
        add.first.tap()
        wait_for(farmer_phone.locator("#calendar-dialog[open]"))
        wide = sticking_out(farmer_phone, "#calendar-dialog")
        check(
            "Phone: the Crop calendar's fields fit the screen",
            farmer_phone.locator("#calendar-dialog[open]").count() == 1 and not wide,
            ", ".join(wide)[:120],
            farmer_phone,
        )

        # 11. Phone: no bottom-tab label is cut in two mid-word (the Buyer's
        # "Marketplace" read "Marketplac / e" at 360px; ticket 49)
        buyer_phone = browser.new_context(**PHONE).new_page()
        sign_in(buyer_phone, origin, PORTALS["buyer"], "demo_buyer")
        cut = buyer_phone.evaluate(TAB_WORDS_CUT)
        check(
            "Phone: tab labels are never cut mid-word",
            not cut,
            "; ".join(cut),
            buyer_phone,
        )

        # 12. Phone sideways: the Staff Columns menu opens between the top bar
        # and the tab bar (it ran under the tab bar; ticket 49)
        sideways = browser.new_context(**PHONE_SIDEWAYS).new_page()
        sign_in_staff(sideways, origin)
        sideways.goto(origin + "/dashboard/farmers/")
        sideways.get_by_role("button", name="Columns").tap()
        menu = sideways.locator(".column-menu").bounding_box()
        top = sideways.locator(".fth-topbar").bounding_box()
        bar = sideways.locator(".fth-tabbar").bounding_box()
        menu_top, menu_end = menu["y"], menu["y"] + menu["height"]
        top_end = top["y"] + top["height"]
        check(
            "Phone sideways: the Columns menu stays between the bars",
            menu_top >= top_end and menu_end <= bar["y"],
            f"menu {menu_top:.0f}-{menu_end:.0f}, bars {top_end:.0f}, {bar['y']:.0f}",
            sideways,
        )

        for pg in (mover, buyer, buyer2, farmer):
            if pg.errors:
                check("No JavaScript errors", False, "; ".join(pg.errors)[:200])
        browser.close()

    passed = sum(r[0] == "PASS" for r in report)
    failed = len(report) - passed
    print(json.dumps({"pass": passed, "fail": failed}))
    if failed:
        print(f"Screenshots of failures: {out}")
    return 1 if failed else 0
