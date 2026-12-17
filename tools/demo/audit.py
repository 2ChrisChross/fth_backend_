"""Click every visible button in the three portals and the Staff pages and
record what each click did, in OUT/results.json (with screenshots of trouble)."""

import hashlib
import json
import re

from .browser import sign_in, sign_in_staff, sync_playwright
from .orders import JPEG
from .pages import PASSWORD, PORTALS

# The audit also signs in as the second Buyer, who has the unchosen Orders.
AUDITED = {
    "buyer": (PORTALS["buyer"], PORTALS["buyer"].user, PORTALS["buyer"].panels),
    "buyer2": (PORTALS["buyer"], "demo_buyer2", ("orders",)),
    "farmer": (PORTALS["farmer"], PORTALS["farmer"].user, PORTALS["farmer"].panels),
    "mover": (PORTALS["mover"], PORTALS["mover"].user, PORTALS["mover"].panels),
}
SKIP = re.compile(r"sign ?out|log ?out", re.I)

FILL = """(root) => {
    const today = new Date(); const later = new Date(today.getTime() + 2 * 86400000);
    root.querySelectorAll('input, textarea, select').forEach(el => {
        if (el.disabled || el.type === 'hidden' || el.type === 'file'
            || el.closest('[hidden]')) return;
        if (el.type === 'radio') {
            const group = root.querySelectorAll(`input[name="${el.name}"]`);
            if (![...group].some(r => r.checked)) group[0].checked = true;
            return;
        }
        if (el.type === 'checkbox') {
            if (el.required || el.name.endsWith('ids') || el.name === 'order_ids'
                || el.name === 'order') el.checked = true;
            return;
        }
        if (el.value && el.checkValidity()) return;
        if (el.tagName === 'SELECT') {
            if (el.options.length > 1 && !el.value) el.selectedIndex = 1;
        } else if (el.type === 'number') {
            const max = el.max ? Number(el.max) : 5;
            const min = Number(el.min || 0) > 0 ? Number(el.min) : 1;
            el.value = String(Math.max(min, Math.min(5, max)));
        } else if (el.type === 'date') el.value = later.toISOString().slice(0, 10);
        else if (el.type === 'tel' || /phone|gcash|number/i.test(el.name))
            el.value = '+639171234567';
        else if (el.type === 'email') el.value = 'demo@example.com';
        else if (el.type === 'password') el.value = 'PASSWORD';
        else el.value = el.maxLength > 0 && el.maxLength < 9
            ? 'Demo'.slice(0, el.maxLength) : 'Demo';
        el.dispatchEvent(new Event('input', {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
    });
}""".replace("'PASSWORD'", json.dumps(PASSWORD))

VISIBLE_LABELS = """(sel) => [...new Set([...document.querySelectorAll(sel + ' button')]
    .filter(b => b.offsetParent !== null && !b.closest('dialog'))
    .map(b => (b.innerText || b.getAttribute('aria-label') || '?')
        .replace(/\\s+/g, ' ').trim()))]"""

MARK_BUTTON = """([sel, label]) => {
    document.querySelectorAll('[data-audit-target]')
        .forEach(b => b.removeAttribute('data-audit-target'));
    const b = [...document.querySelectorAll(sel + ' button')]
        .find(b => b.offsetParent !== null && !b.closest('dialog')
            && (b.innerText || b.getAttribute('aria-label') || '?')
                .replace(/\\s+/g, ' ').trim() === label);
    if (b) b.setAttribute('data-audit-target', '1');
    return !!b; }"""

INVALID_SUBMIT = "b => !!(b.form && b.type === 'submit' && !b.form.checkValidity())"

STAFF_FILL = """() => document
    .querySelectorAll('form input, form textarea, form select').forEach(el => {
        if (el.type === 'hidden' || el.value) return;
        if (el.tagName === 'SELECT') {
            if (el.options.length > 1) el.selectedIndex = 1;
            return;
        }
        if (el.type === 'number')
            el.value = el.min && Number(el.min) > 0 ? el.min : '1';
        else if (el.type === 'date') el.value = new Date().toISOString().slice(0, 10);
        else if (['text', 'textarea', ''].includes(el.type)
                 || el.tagName === 'TEXTAREA') el.value = 'Demo note';
    })"""


class Audit:
    def __init__(self, origin, out):
        self.origin = origin
        self.out = out
        self.photo = out / "photo.jpg"
        self.photo.write_bytes(JPEG)
        self.results = []

    def instrument(self, page):
        events = page._audit_events = []
        origin = self.origin

        def response(r):
            wanted = "/api/" in r.url or "/dashboard/" in r.url
            if wanted and r.request.resource_type in ("fetch", "xhr", "document"):
                path = r.url.replace(origin, "")[:90]
                events.append(["response", r.status, r.request.method, path])

        def dialog(d):
            events.append(["asks", d.type, d.message[:100]])
            if d.type == "prompt":
                d.accept("Demo reason")
            else:
                d.accept()

        def console(m):
            if m.type == "error":
                events.append(["console error", m.text[:200]])

        def file_chooser(fc):
            events.append(["file picker"])
            fc.set_files(str(self.photo))

        page.on("pageerror", lambda e: events.append(["JS ERROR", str(e)[:200]]))
        page.on("console", console)
        page.on("response", response)
        page.on("dialog", dialog)
        page.on("filechooser", file_chooser)

    @staticmethod
    def snapshot(page, scope):
        markup = page.evaluate(
            """(sel) => { const el = document.querySelector(sel) || document.body;
            return el.innerHTML + '|' + [...document.querySelectorAll('dialog[open]')]
                .map(d => d.id).join(',') + '|' + location.href; }""",
            scope,
        )
        return hashlib.md5(markup.encode()).hexdigest()

    @staticmethod
    def open_dialogs(page):
        return page.evaluate(
            "[...document.querySelectorAll('dialog[open]')]"
            ".map(d => (d.querySelector('h2')||{}).textContent || d.id)"
        )

    @staticmethod
    def classify(events, changed, dialogs, invalid):
        errors = [e for e in events if e[0] == "JS ERROR"]
        responses = [e for e in events if e[0] == "response"]
        bad = [r for r in responses if r[1] >= 400]
        if errors:
            return "BROKEN", errors
        if invalid:
            return "form validation", []
        if bad:
            return "SERVER REFUSED", bad
        if dialogs:
            return "opens dialog", dialogs
        if responses or [e for e in events if e[0] == "file picker"]:
            return "ok", responses[:3]
        if changed:
            return "ok (page changed)", []
        return "NOTHING HAPPENED", events

    def fill(self, page, root):
        page.evaluate(f"(sel) => ({FILL})(document.querySelector(sel))", root)
        for handle in page.locator(f"{root} input[type=file]").all():
            try:
                handle.set_input_files(str(self.photo))
            except Exception:
                pass
        page.wait_for_timeout(1200)  # live quotes and similar

    def press(self, page, portal, where, label, button, scope):
        events = page._audit_events
        events.clear()
        invalid = button.evaluate(INVALID_SUBMIT)
        before = self.snapshot(page, scope)
        try:
            button.click(timeout=3000)
        except Exception as exc:
            self.results.append(
                [portal, where, label, "NOT CLICKABLE", [str(exc)[:120]]]
            )
            return []
        page.wait_for_timeout(1800)
        dialogs = self.open_dialogs(page)
        changed = self.snapshot(page, scope) != before
        verdict, detail = self.classify(list(events), changed, dialogs, invalid)
        trouble = ("BROKEN", "NOTHING HAPPENED", "SERVER REFUSED", "form validation")
        if verdict in trouble:
            message = page.evaluate(
                "() => [...document.querySelectorAll('[data-result], [role=status], "
                "[role=alert], .error, .errorlist')].map(e => e.textContent.trim())"
                ".filter(Boolean).slice(-3)"
            )
            detail = list(detail) + ([["shown", message]] if message else [])
            slug = re.sub(r"[^a-z0-9]+", "-", (where + "-" + label).lower())[:60]
            page.screenshot(path=str(self.out / f"{portal}-{slug}.png"), full_page=True)
        self.results.append([portal, where, label, verdict, detail])
        return dialogs

    def click_all(self, page, portal, where, scope, dashboard_url):
        origin = self.origin
        tried = set()
        for _ in range(4):
            labels = page.evaluate(VISIBLE_LABELS, scope)
            new = [lb for lb in labels if lb not in tried and not SKIP.search(lb)]
            if not new:
                break
            for label in new:
                tried.add(label)
                if dashboard_url and page.url != origin + dashboard_url:
                    page.goto(origin + dashboard_url)
                    page.wait_for_timeout(1500)
                found = page.evaluate(MARK_BUTTON, [scope, label])
                button = page.locator('[data-audit-target="1"]').first
                if not found:
                    self.results.append([portal, where, label, "gone before click", []])
                    continue
                if button.is_disabled():
                    self.results.append([portal, where, label, "disabled", []])
                    continue
                if button.evaluate(INVALID_SUBMIT):
                    form_id = button.evaluate(
                        "b => { if (!b.form.id) b.form.id = 'audit-' + "
                        "Math.random().toString(36).slice(2); return b.form.id; }"
                    )
                    self.fill(page, f"#{form_id}")
                dialogs = self.press(page, portal, where, label, button, scope)
                if dialogs:
                    dialog = page.locator("dialog[open]").first
                    dialog_id = dialog.evaluate(
                        "d => { if (!d.id) d.id = 'audit-dialog'; return d.id; }"
                    )
                    self.fill(page, f"#{dialog_id}")
                    submit = page.locator(
                        f"#{dialog_id} button[type=submit]:visible, "
                        f"#{dialog_id} button:not([type]):visible"
                    ).last
                    if submit.count():
                        name = " ".join(submit.inner_text().split())
                        self.press(
                            page, portal, where, f"{label} → {name}", submit, "body"
                        )
                page.evaluate(
                    "document.querySelectorAll('dialog[open]').forEach(d => d.close())"
                )
                if dashboard_url and page.url != origin + dashboard_url:
                    if not page.url.startswith(origin + dashboard_url.split("#")[0]):
                        went = [page.url.replace(origin, "")]
                        self.results.append(
                            [portal, where, f"{label} (went to)", "ok", went]
                        )
                    page.goto(origin + dashboard_url)
                    page.wait_for_timeout(1500)

    def portal_run(self, browser, name):
        portal, user, panels = AUDITED[name]
        page = browser.new_context().new_page()
        self.instrument(page)
        sign_in(page, self.origin, portal, user)
        for panel in panels:
            page.goto(f"{self.origin}{portal.dashboard}#{panel}")
            page.wait_for_timeout(1500)
            if not page.locator(f'[data-panel="{panel}"]').is_visible():
                self.results.append([name, panel, "(tab)", "TAB DOES NOT OPEN", []])
                continue
            scope = f'[data-panel="{panel}"]'
            self.click_all(page, name, panel, scope, f"{portal.dashboard}#{panel}")
        page.context.close()

    def staff_run(self, browser):
        page = browser.new_context().new_page()
        self.instrument(page)
        sign_in_staff(page, self.origin, next_url="/dashboard/marketplace-orders/")
        pages = [
            "/dashboard/marketplace-orders/",
            "/dashboard/marketplace-orders/all/",
            "/dashboard/payouts/",
            "/dashboard/rate-card/",
            "/dashboard/payout-numbers/",
            "/api/payments/fake-gcash/payouts/",
        ]
        page.goto(self.origin + "/dashboard/marketplace-orders/all/")
        links = page.eval_on_selector_all(
            "a[href*='/dashboard/marketplace-orders/']",
            "as => [...new Set(as.map(a => a.getAttribute('href')))]",
        )
        pages += [h for h in links if re.search(r"/marketplace-orders/\d+/$", h)]
        for url in pages:
            page.goto(self.origin + url)
            page.wait_for_timeout(800)
            # Fill every required field so each form can really be sent.
            page.evaluate(STAFF_FILL)
            self.click_all(page, "staff", url, "main, body", url)
        page.context.close()


def run(options, out, only):
    out.mkdir(parents=True, exist_ok=True)
    audit = Audit(options.origin, out)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name in only or [*AUDITED, "staff"]:
            try:
                if name == "staff":
                    audit.staff_run(browser)
                else:
                    audit.portal_run(browser, name)
            except Exception as exc:
                audit.results.append(
                    [name, "-", "-", "AUDIT CRASHED", [str(exc)[:300]]]
                )
        browser.close()
    results = audit.results
    (out / "results.json").write_text(json.dumps(results, indent=1))
    for r in results:
        detail = "" if r[3] in ("ok", "ok (page changed)") else json.dumps(r[4])[:160]
        print(f"{r[3]:<18} {r[0]:<7} {r[1][:38]:<38} {r[2][:40]:<40} {detail}")
