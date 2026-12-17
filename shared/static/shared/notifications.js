(() => {
    "use strict";
    // In-app notification inbox shared by the farmer, buyer and movers
    // dashboards. Needs window.portal (the page's portal.js). The panel loads
    // when #notifications is shown; the unread badge refreshes every minute.
    const root = document.querySelector("[data-notifications-root]");
    if (!root) return;
    const base = `${root.dataset.api}/notifications/`;
    const routes = JSON.parse(root.dataset.routes || "{}");
    const list = root.querySelector("[data-notification-list]");
    const status = root.querySelector("[data-notification-status]");
    const more = root.querySelector("[data-notification-more]");
    const PAGE = 20;
    let offset = 0;
    const text = (tag, content, cls) => { const element = document.createElement(tag); element.textContent = content; if (cls) element.className = cls; return element; };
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
    function render(item) {
        const entry = text("li", "", item.read_at ? "notification" : "notification unread");
        const open = document.createElement("button");
        open.type = "button";
        open.append(text("strong", item.title), text("span", new Date(item.created_at).toLocaleString(), "muted"));
        if (item.body) open.append(text("p", item.body));
        open.addEventListener("click", async () => {
            try {
                if (!item.read_at) { await api(`${base}${item.notification_id}/read/`, {method: "POST", body: "{}"}); item.read_at = true; entry.classList.remove("unread"); refreshCount(); }
                // A full kind ("delivery.assigned") wins over its prefix ("delivery").
                const target = routes[item.kind] || routes[item.kind.split(".")[0]];
                if (target) location.hash = target;
            } catch (error) { status.textContent = error.message; }
        });
        entry.append(open);
        return entry;
    }
    async function load(reset) {
        if (reset) { offset = 0; list.replaceChildren(); }
        status.textContent = "Loading...";
        try {
            const page = await api(`${base}?limit=${PAGE}&offset=${offset}`);
            page.results.forEach((item) => list.append(render(item)));
            offset += page.results.length;
            more.hidden = !page.next;
            status.textContent = page.count ? "" : "No notifications yet.";
        } catch (error) { status.textContent = error.message; }
    }
    root.querySelector("[data-read-all]").addEventListener("click", async () => {
        try {
            await api(`${base}read-all/`, {method: "POST", body: "{}"});
            await load(true); refreshCount();
        } catch (error) { status.textContent = error.message; }
    });
    more.addEventListener("click", () => load(false));
    function onView() { if (location.hash === "#notifications") load(true); }
    window.addEventListener("hashchange", onView);
    window.notifications = {refresh: () => { refreshCount(); onView(); }};
    if (portal.hasSession && !portal.hasSession()) return;
    onView(); refreshCount();
    setInterval(() => { if (!document.hidden) refreshCount(); }, 60000);
})();
