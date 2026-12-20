// Shared Notifications (UI refresh ticket 07), used by the Farmer, Buyer and
// Mover portals. Needs window.portal (the page's portal.js) and
// window.fthFormat / window.fthLook (the shared look). The list loads when
// #notifications is shown; the unread badge refreshes every minute.
//
// data-routes maps a kind, or its prefix, to the view a tap opens; a full kind
// ("delivery.assigned") wins over its prefix ("delivery"). A route may name a
// field of the notification's data, as in "orders/{order_id}": a tap on an
// Order's notification then opens that Order. Without the field (an older
// notification) it opens the part before the "/", here "orders".
//
// An Order notification carries the Order as the reader sees it now
// (item.order, UI refresh ticket 19); under its text go the Order's stage as
// a label and two short lines from ordersV3.noteDetails (orders_v3.js, loaded
// by every portal): money and Pickup Date; Farm, place and travel. It spans
// the row's width under the text, so a phone keeps it to two lines. There a
// notification with details shows only two lines of its own text (ticket 18).
(() => {
    "use strict";
    const root = document.querySelector("[data-notifications-root]");
    if (!root) return;
    const look = window.fthLook;
    const format = window.fthFormat;
    const base = `${root.dataset.api}/notifications/`;
    const routes = JSON.parse(root.dataset.routes || "{}");
    const role = root.dataset.portal;
    const list = root.querySelector("[data-notification-list]");
    const status = root.querySelector("[data-notification-status]");
    const more = root.querySelector("[data-notification-more]");
    const PAGE = 20;
    let offset = 0;
    const node = (tag, className, content) => {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (content !== undefined) element.textContent = content;
        return element;
    };
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    async function refreshCount() {
        try {
            const {unread} = await api(`${base}unread-count/`);
            document.querySelectorAll("[data-notification-count]").forEach((badge) => { badge.textContent = unread ? (badge.classList.contains("fth-count") ? String(unread) : `(${unread})`) : ""; });
        } catch { /* the badge is optional; the inbox shows errors */ }
    }

    // The view a tap opens, or "" for none.
    function target(item) {
        const route = routes[item.kind] || routes[item.kind.split(".")[0]];
        if (!route) return "";
        const data = item.data || {};
        let missing = false;
        const filled = route.replace(/\{(\w+)\}/g, (_, key) => {
            if (data[key] === undefined || data[key] === null || data[key] === "") { missing = true; return ""; }
            return encodeURIComponent(String(data[key]));
        });
        return missing ? route.split("/")[0] : filled;
    }

    // The server writes plain values ("₱16554.20", "20.00 kg", "2026-12-18");
    // show them through the format helper like every other screen.
    function tidy(text) {
        return String(text || "")
            .replace(/₱\s?(-?[\d,]+(?:\.\d+)?)/g, (_, amount) => format.money(amount.replace(/,/g, "")))
            .replace(/(\d[\d,]*(?:\.\d+)?) kg\b/g, (_, kg) => format.weight(kg.replace(/,/g, "")))
            .replace(/(\bon )?\b(\d{4}-\d{2}-\d{2})\b(?![\d:T])/g, (_, on, value) => {
                const shown = format.date(value);
                if (["Today", "Tomorrow", "Yesterday"].includes(shown)) return on ? shown.toLowerCase() : shown;
                return `${on || ""}${shown}`;
            });
    }
    const ICONS = {order: "package", delivery: "truck", load: "truck", trip: "route", message: "message-circle", payout: "wallet", payout_number: "wallet", account: "badge-check", documents: "file-text", preorder: "sprout", strike: "flag"};
    const icon = (name) => (look && look.icon ? look.icon(name) : node("span"));

    // What the Order is about now, or null for a notification without one.
    function orderDetails(item) {
        if (!item.order || !role || !window.ordersV3 || !window.ordersV3.noteDetails) return null;
        let shown;
        try { shown = window.ordersV3.noteDetails(item.order, role); } catch { return null; }
        const box = node("span", "fth-note-order");
        const texts = shown.lines.map((parts) => parts.join(" · "));
        shown.lines.forEach((parts, index) => {
            const line = node("span", "fth-note-line");
            if (index === 0) line.append(node("span", `fth-badge tone-${shown.tone} fth-note-stage`, shown.stage));
            const words = node("span", "fth-note-text");
            parts.forEach((text, at) => {
                const part = node("span", "fth-note-part");
                if (at) part.append(node("span", "fth-note-dot", " · "));
                part.append(node("span", "", text));
                words.append(part);
            });
            line.append(words);
            box.append(line);
        });
        // A phone drops the parts that don't fit; the whole stays on hover.
        box.title = [shown.stage, ...texts].join(" · ");
        return box;
    }

    function render(item) {
        const entry = node("li", item.read_at ? "fth-note" : "fth-note is-unread");
        const view = target(item);
        const open = node("button", "fth-note-open");
        open.type = "button";
        const badge = node("span", "fth-note-icon");
        badge.append(icon(ICONS[item.kind] || ICONS[item.kind.split(".")[0]] || "bell"));
        const words = node("span", "fth-note-words");
        words.append(node("strong", "fth-note-title", tidy(item.title)));
        if (item.body) words.append(node("span", "fth-note-body", tidy(item.body)));
        const meta = node("span", "fth-note-meta");
        const time = node("span", "fth-note-time", format.time(item.created_at));
        meta.append(time);
        if (!item.read_at) meta.append(node("span", "fth-note-new", "New"));
        open.append(badge, words, meta);
        if (view) open.append(icon("chevron-right"));
        const about = orderDetails(item);
        // A phone cuts the text of an Order notification to two lines: its
        // details and the Order a tap opens say the rest (ticket 18).
        if (about) { open.append(about); entry.classList.add("has-order"); }
        open.addEventListener("click", async () => {
            try {
                if (!item.read_at) {
                    await api(`${base}${item.notification_id}/read/`, {method: "POST", body: "{}"});
                    item.read_at = true;
                    entry.classList.remove("is-unread");
                    meta.replaceChildren(time);
                    refreshCount();
                }
                if (view) location.hash = view;
            } catch (error) { status.textContent = error.message; }
        });
        entry.append(open);
        return entry;
    }
    // One group per day, newest first: "Today", "Yesterday", "Mon, Dec 14".
    let day = null;
    let group = null;
    function add(item) {
        const label = format.date(item.created_at);
        if (label !== day) {
            day = label;
            const section = node("section", "fth-note-day");
            group = node("ul", "fth-note-list");
            section.append(node("h3", "fth-note-day-title", label), group);
            list.append(section);
        }
        group.append(render(item));
    }
    async function load(reset) {
        if (reset) { offset = 0; day = null; group = null; list.replaceChildren(); }
        status.textContent = "Loading…";
        try {
            const page = await api(`${base}?${unreadOnly ? "unread=1&" : ""}limit=${PAGE}&offset=${offset}`);
            page.results.forEach(add);
            offset += page.results.length;
            more.hidden = !page.next;
            status.textContent = page.count ? "" : (unreadOnly ? "You're all caught up: nothing unread." : "No notifications yet.");
        } catch (error) { status.textContent = error.message; }
    }
    root.querySelector("[data-read-all]").addEventListener("click", async () => {
        try {
            await api(`${base}read-all/`, {method: "POST", body: "{}"});
            await load(true); refreshCount();
        } catch (error) { status.textContent = error.message; }
    });
    more.addEventListener("click", () => load(false));
    // All, or only the unread ones.
    let unreadOnly = false;
    const showButtons = ["all", "unread"].map((name) => root.querySelector(`[data-show="${name}"]`));
    showButtons.forEach((button) => button.addEventListener("click", () => {
        unreadOnly = button === showButtons[1];
        showButtons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
        load(true);
    }));
    function onView() { if (location.hash === "#notifications") load(true); }
    window.addEventListener("hashchange", onView);
    window.notifications = {refresh: () => { refreshCount(); onView(); }};
    if (portal.hasSession && !portal.hasSession()) return;
    onView(); refreshCount();
    setInterval(() => { if (!document.hidden) refreshCount(); }, 60000);
})();
