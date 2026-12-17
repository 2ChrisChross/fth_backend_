"""Screenshot every page of every portal at phone and computer size, into OUT
with an index (index.json, and index.html to look through)."""

import html
import json
import re

from .browser import sign_in, sign_in_staff, sync_playwright
from .pages import PORTALS, STAFF_LOGIN

# (list, pattern of the pages it links to): Staff pages no menu item opens.
ACCOUNT_PAGES = (
    ("/dashboard/farmers/", r"/dashboard/farmers/\d+/$"),
    ("/dashboard/businesses/", r"/dashboard/businesses/\d+/$"),
    ("/dashboard/movers/", r"/dashboard/movers/\d+/$"),
    ("/dashboard/verification-requests/?status=all", r"code-requests/(\w+/)?\d+/$"),
)

SIZES = {
    "phone": {"width": 390, "height": 844},
    "desktop": {"width": 1366, "height": 860},
}


def run(options, out, only):
    origin = options.origin
    out.mkdir(parents=True, exist_ok=True)
    index = []

    def shot(page, portal, name, size):
        path = out / portal / f"{name}-{size}.png"
        path.parent.mkdir(exist_ok=True)
        page.screenshot(path=str(path), full_page=True)
        words = page.evaluate(
            "() => document.body.innerText.split(/\\s+/).filter(Boolean).length"
        )
        index.append(
            {
                "portal": portal,
                "page": name,
                "size": size,
                "file": path.relative_to(out).as_posix(),
                "url": page.url.replace(origin, ""),
                "words": words,
            }
        )

    def run_portal(browser, name, size):
        portal = PORTALS[name]
        context = browser.new_context(viewport=SIZES[size])
        page = context.new_page()
        for public_name, url in portal.public:
            page.goto(origin + url)
            page.wait_for_timeout(1200)
            shot(page, name, "public-" + public_name, size)
        sign_in(page, origin, portal, portal.user)
        for panel in portal.panels:
            page.goto(f"{origin}{portal.dashboard}#{panel}")
            page.reload()
            page.wait_for_timeout(2000)
            shot(page, name, panel, size)
        context.close()

    def run_staff(browser, size):
        context = browser.new_context(viewport=SIZES[size])
        page = context.new_page()
        page.goto(origin + STAFF_LOGIN)
        page.wait_for_timeout(800)
        shot(page, "staff", "login", size)
        sign_in_staff(page, origin)
        page.goto(origin + "/dashboard/marketplace-orders/")
        page.wait_for_timeout(1000)
        links = page.eval_on_selector_all(
            ".sidebar a[href], .fth-sidebar .fth-nav a[href]",
            "as => [...new Set(as.map(a => a.getAttribute('href')))]",
        )
        links = [h for h in links if "logout" not in h]
        page.goto(origin + "/dashboard/marketplace-orders/all/")
        page.wait_for_timeout(800)
        details = page.eval_on_selector_all(
            "a[href*='/dashboard/marketplace-orders/']",
            "as => [...new Set(as.map(a => a.getAttribute('href')))]",
        )
        links += [h for h in details if re.search(r"/marketplace-orders/\d+/$", h)][:3]
        links.append("/dashboard/marketplace-orders/all/")
        # One Account page of each kind and a Code Request, from their lists.
        for listing, pattern in ACCOUNT_PAGES:
            page.goto(origin + listing)
            page.wait_for_timeout(600)
            found = page.eval_on_selector_all(
                "main a[href]", "as => as.map(a => a.getAttribute('href'))"
            )
            links += [h for h in found if re.search(pattern, h.split("?")[0])][:1]
        links += ["/api/payments/fake-gcash/payouts/"]
        for url in links:
            page.goto(origin + url)
            page.wait_for_timeout(1000)
            name = re.sub(r"[^a-z0-9]+", "-", url.lower()).strip("-") or "home"
            shot(page, "staff", name, size)
        context.close()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size in SIZES:
            for name in PORTALS:
                if only and name not in only:
                    continue
                try:
                    run_portal(browser, name, size)
                except Exception as exc:
                    index.append(
                        {"portal": name, "size": size, "error": str(exc)[:300]}
                    )
            if not only or "staff" in only:
                try:
                    run_staff(browser, size)
                except Exception as exc:
                    index.append(
                        {"portal": "staff", "size": size, "error": str(exc)[:300]}
                    )
        browser.close()

    # Keep earlier screens of portals not taken this time.
    old_path = out / "index.json"
    old = json.loads(old_path.read_text()) if old_path.exists() else []
    taken = {(i["portal"], i.get("page"), i["size"]) for i in index}
    index = [
        i
        for i in old
        if (i["portal"], i.get("page"), i["size"]) not in taken and "error" not in i
    ] + index
    old_path.write_text(json.dumps(index, indent=1))
    (out / "index.html").write_text(index_html(index), encoding="utf-8")
    errors = [i for i in index if "error" in i]
    print(f"{len(index)} screens in {out}; {len(errors)} errors")
    for i in errors:
        print(i)
    return 1 if errors else 0


def index_html(index):
    rows = []
    for i in index:
        if "error" in i:
            rows.append(
                f"<p><b>{html.escape(i['portal'])} {i['size']}:</b> "
                f"{html.escape(i['error'])}</p>"
            )
            continue
        caption = f"{i['portal']} · {i['page']} · {i['size']} · {i['words']} words"
        rows.append(
            f'<figure><a href="{i["file"]}"><img src="{i["file"]}" loading="lazy"></a>'
            f"<figcaption>{html.escape(caption)}<br>{html.escape(i['url'])}"
            "</figcaption></figure>"
        )
    return (
        "<!DOCTYPE html><meta charset=utf-8><title>Demo screens</title><style>"
        "body{font:14px system-ui;margin:16px}"
        "figure{display:inline-block;vertical-align:top;width:220px;margin:8px}"
        "img{width:100%;max-height:400px;object-fit:cover;object-position:top;"
        "border:1px solid #ccc}</style>" + "".join(rows)
    )
