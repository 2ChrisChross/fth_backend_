"""Signing in through the real pages, for the browser tools."""

try:
    from playwright.sync_api import TimeoutError as PlaywrightTimeout  # noqa: F401
    from playwright.sync_api import sync_playwright  # noqa: F401
except ImportError as missing:
    raise SystemExit(
        "The browser tools need Playwright: "
        "pip install -r tools/demo/requirements.txt, "
        "then python -m playwright install chromium"
    ) from missing

from .pages import PASSWORD, STAFF_LOGIN, STAFF_USER


def sign_in(page, origin, portal, user):
    """Sign `user` in on `portal`'s login page and wait for the dashboard."""
    page.goto(origin + portal.login)
    form = page.locator("form:visible").first
    form.locator("input[name=username]").fill(user)
    form.locator("input[name=password]").fill(PASSWORD)
    form.locator("button[type=submit], button:not([type])").last.click()
    page.wait_for_url(f"**{portal.dashboard}**", timeout=10000)
    page.wait_for_timeout(1500)


def sign_in_staff(page, origin, next_url=""):
    page.goto(origin + STAFF_LOGIN + (f"?next={next_url}" if next_url else ""))
    page.fill("input[name=username]", STAFF_USER)
    page.fill("input[name=password]", PASSWORD)
    page.click("button[type=submit], input[type=submit]")
    page.wait_for_timeout(1500)
