// The Orders list, look D (UI refresh ticket 06): window.fthOrdersList.
// One component for the Buyer, Farmer and Mover Orders pages: a searchable
// list with a stage filter behind the arrow in the search box, a small
// tracker on every row, and the chosen Order in full beside the list on a
// computer, or full screen on a phone. It draws only what the Order
// view-model (ordersV3.view, in orders_v3.js) returns.
//
//   const list = fthOrdersList.create(box, {
//       role: "buyer",                       // "buyer" | "farmer" | "mover"
//       actions: (order) => ({pay: {label, run}, withdraw: {label, run}, …}),
//                                            // run(progress): progress(text) shows what it is
//                                            // doing and holds the Order's other buttons;
//                                            // optional icon: a Lucide name, instead of the
//                                            // view-model's icon for that action
//       onError: (error) => …,               // anything an action's run throws
//       onSelect: (orderId | null) => …,     // the person opened or left an Order
//       empty: "No orders yet. …",
//       // Optional (ticket 11, the Mover):
//       groups: [{key, label}], groupOf: (view) => key,   // rows under headings
//       extra: (order, view) => Node | null,   // drawn in the open Order, under its buttons
//       noun: "deliveries",                   // "Search … deliveries", "3 deliveries"
//   });
//   list.render(orders);   // draw (again), keeping stage, search and selection
//   list.select(orderId);  // open an Order (a deep link); null for the list
//   list.notice(orderId, text, tone);  // a closable result next to the Order's
//                          // buttons (tone "done" or "danger"); with null, or an
//                          // Order no longer listed, above the rows; text "" clears
//
//   fthOrdersList.noticeBox(text, tone, onClose)  // the same closable notice, as an
//                          // element, for a result next to a form or a card
//
// How to use it is in docs/ARCHITECTURE.md §14 "Orders in look D".
(() => {
    "use strict";
    const STAGES = [
        ["all", "All"], ["you", "Needs you"], ["proposed", "Proposed"], ["accepted", "Accepted"],
        ["picked_up", "Picked up"], ["arrived", "Arrived"], ["completed", "Completed"], ["ended", "Ended"],
    ].map(([key, label]) => ({key, label}));
    const WIDE = "(min-width: 1024px)"; // the same width as orders_list.css

    // ---- Pure parts (tested in shared/test_orders_list.js) ----
    const inStage = (view, stage) => stage === "all" || (stage === "you" ? view.bucket === "you" : view.stage === stage);
    const labelOf = (stage) => (STAGES.find((item) => item.key === stage) || STAGES[0]).label;

    // The stage menu: every stage with its count. Empty stages are hidden,
    // except All and the one showing now.
    function menu(views, stage) {
        return STAGES.map(({key, label}) => ({key, label, count: views.filter((view) => inStage(view, key)).length, current: key === stage}))
            .filter((item) => item.count || item.key === "all" || item.current);
    }
    // The rows to show: in the stage, matching the search (crop, Farm or
    // Order number), what needs you first, newest first within each group.
    function arrange(views, {stage = "all", query = ""} = {}) {
        const words = query.trim().toLowerCase();
        return views.filter((view) => inStage(view, stage) && (!words || view.search.includes(words)))
            .sort((a, b) => a.rank - b.rank || b.id - a.id);
    }
    function placeholder(stage, noun = "orders") {
        if (stage === "all") return "Search crop, Farm or #";
        if (stage === "you") return `Search ${noun} that need you`;
        return `Search ${labelOf(stage).toLowerCase()} ${noun}`;
    }
    // Arranged rows under group headings, in the groups' order; empty groups
    // are left out. Without groups, one group with every row.
    function grouped(shown, groups = null, groupOf = () => null) {
        if (!groups || !groups.length) return [{key: "", label: "", views: shown}];
        return groups.map(({key, label}) => ({key, label, views: shown.filter((view) => groupOf(view) === key)}))
            .filter((group) => group.views.length);
    }

    // ---- Drawing ----
    function node(tag, className, text) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined && text !== null) element.textContent = text;
        return element;
    }
    const icon = (name, className = "") => window.fthLook.icon(name, {className});
    const STATE_WORDS = {done: "done", now: "now", todo: "not yet", off: "did not happen"};

    // A result or error next to what the person did, with a close button
    // that removes it (and then calls onClose).
    function noticeBox(text, tone = "done", onClose = () => {}) {
        const box = node("div", `fth-orders-notice tone-${tone}`);
        box.setAttribute("role", tone === "danger" ? "alert" : "status");
        const close = node("button", "fth-close fth-orders-notice-close");
        close.type = "button";
        close.setAttribute("aria-label", "Close");
        close.append(icon("x"));
        close.addEventListener("click", () => { box.remove(); onClose(); });
        box.append(icon(tone === "danger" ? "circle-alert" : tone === "wait" ? "clock" : "circle-check"), node("p", "", text), close);
        return box;
    }

    function create(box, {role, actions = () => ({}), onError = () => {}, onSelect = () => {}, empty = "No orders yet.", groups = null, groupOf = () => null, extra = () => null, noun = "orders"} = {}) {
        let orders = new Map(), views = [], stage = "all", query = "", selected = null, heading = null;
        const notices = new Map(); // orderId (or "list") -> {text, tone}
        let noticeSlot = null; // where the open Order's notice goes
        const wide = () => Boolean(window.matchMedia && window.matchMedia(WIDE).matches);
        const menuId = `fth-orders-menu-${Math.random().toString(36).slice(2, 8)}`;

        const root = node("div", "fth-orders");
        const listPane = node("div", "fth-orders-list");
        const field = node("div", "fth-orders-search");
        const input = node("input");
        input.type = "search";
        input.setAttribute("aria-label", `Search ${noun}`);
        input.setAttribute("autocomplete", "off");
        const toggle = node("button", "fth-orders-drop");
        toggle.type = "button";
        toggle.setAttribute("aria-haspopup", "menu");
        toggle.setAttribute("aria-expanded", "false");
        toggle.setAttribute("aria-controls", menuId);
        toggle.append(icon("chevron-down"));
        const menuBox = node("ul", "fth-orders-menu");
        menuBox.id = menuId;
        menuBox.setAttribute("role", "menu");
        menuBox.hidden = true;
        field.append(icon("search", "fth-orders-search-icon"), input, toggle, menuBox);
        const count = node("p", "fth-sr-only");
        count.setAttribute("aria-live", "polite");
        const rows = node("ul", "fth-orders-rows");
        rows.setAttribute("aria-label", noun.charAt(0).toUpperCase() + noun.slice(1));
        const listNotice = node("div", "fth-orders-notices");
        listPane.append(field, count, listNotice, rows);
        const detail = node("section", "fth-orders-detail");
        detail.setAttribute("aria-label", "Order");
        root.append(listPane, detail);
        box.replaceChildren(root);

        // The stage menu opens from the arrow; Escape or a click elsewhere closes it.
        const menuItems = () => [...menuBox.querySelectorAll("button")];
        function openMenu(open) {
            menuBox.hidden = !open;
            toggle.setAttribute("aria-expanded", String(open));
            if (open) { const items = menuItems(); const on = items.find((item) => item.getAttribute("aria-checked") === "true") || items[0]; if (on) on.focus(); }
        }
        toggle.addEventListener("click", (event) => { event.stopPropagation(); openMenu(menuBox.hidden); });
        document.addEventListener("click", (event) => { if (!menuBox.hidden && !field.contains(event.target)) openMenu(false); });
        field.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !menuBox.hidden) { event.preventDefault(); openMenu(false); toggle.focus(); return; }
            if (menuBox.hidden || !["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const items = menuItems();
            const at = items.indexOf(document.activeElement);
            const next = {ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: items.length - 1}[event.key];
            items[(next + items.length) % items.length].focus();
        });
        input.addEventListener("input", () => { query = input.value; drawRows(); });

        function chooseStage(key) {
            stage = key;
            openMenu(false);
            drawFilter(); drawRows(); drawDetail();
            toggle.focus();
        }
        function drawFilter() {
            const filtered = stage !== "all";
            input.placeholder = placeholder(stage, noun);
            toggle.classList.toggle("is-filtered", filtered);
            toggle.setAttribute("aria-label", `Filter by stage: ${labelOf(stage)}`);
            toggle.title = filtered ? `Showing: ${labelOf(stage)}` : "Filter by stage";
            menuBox.replaceChildren();
            menu(views, stage).forEach((item) => {
                const li = node("li");
                li.setAttribute("role", "none");
                const button = node("button", `fth-orders-menu-item${item.current ? " is-on" : ""}`);
                button.type = "button";
                button.setAttribute("role", "menuitemradio");
                button.setAttribute("aria-checked", String(item.current));
                button.append(icon("check", "fth-orders-menu-check"), node("span", "fth-orders-menu-label", item.label),
                    node("span", `fth-orders-menu-count${item.key === "you" && item.count ? " is-you" : ""}`, String(item.count)));
                button.addEventListener("click", () => chooseStage(item.key));
                li.append(button);
                menuBox.append(li);
            });
        }

        function mini(view) {
            const track = node("span", `fth-orders-mini${view.tone === "ended" ? " is-ended" : ""}`);
            track.setAttribute("role", "img");
            track.setAttribute("aria-label", view.tracker.map((step) => `${step.label}: ${STATE_WORDS[step.state]}`).join(", "));
            view.tracker.forEach((step) => { const dot = node("span", `is-${step.state}`); dot.append(icon(step.icon)); track.append(dot); });
            return track;
        }
        const sub = (view) => [`#${view.id}`, view.farm, view.route].filter(Boolean).join(" · ");
        function savedNotice(key) {
            const item = notices.get(key);
            return item ? noticeBox(item.text, item.tone, () => notices.delete(key)) : null;
        }
        function drawListNotice() {
            const box = savedNotice("list");
            listNotice.replaceChildren(...(box ? [box] : []));
        }
        function drawRows() {
            const sections = grouped(arrange(views, {stage, query}), groups, groupOf);
            const shown = sections.flatMap((group) => group.views);
            if (wide() && (selected === null || !orders.has(selected)) && shown.length) selected = shown[0].id;
            const one = noun.replace(/ies$/, "y").replace(/s$/, "");
            count.textContent = `${shown.length} ${shown.length === 1 ? one : noun}`;
            rows.replaceChildren();
            drawListNotice();
            if (!views.length) {
                const none = node("li", "fth-empty fth-orders-none");
                none.append(icon("package"), node("h3", "", empty));
                rows.append(none);
                return;
            }
            if (!shown.length) {
                const none = node("li", "fth-orders-none");
                const clear = node("button", "fth-btn is-quiet", `Show all ${noun}`);
                clear.type = "button";
                clear.addEventListener("click", () => { query = ""; input.value = ""; chooseStage("all"); });
                none.append(node("p", "", stage === "all" ? `No ${noun} match your search.` : `No ${labelOf(stage).toLowerCase()} ${noun} match.`), clear);
                rows.append(none);
                return;
            }
            sections.forEach((group) => {
                if (group.label) rows.append(node("li", "fth-orders-group", group.label));
                group.views.forEach(drawRow);
            });
        }
        function drawRow(view) {
            const li = node("li");
            const row = node("button", `fth-orders-row tone-${view.tone}`);
            row.type = "button";
            if (view.id === selected) row.setAttribute("aria-current", "true");
            const main = node("span", "fth-orders-row-main");
            main.append(node("span", "fth-orders-crop", view.title), node("span", "fth-orders-sub", sub(view)));
            const side = node("span", "fth-orders-row-side");
            side.append(node("span", `fth-badge tone-${view.tone}`, view.headline), node("span", "fth-orders-amount", view.total));
            row.append(main, side, mini(view));
            row.addEventListener("click", () => { open(view.id, true); onSelect(view.id); });
            li.append(row);
            rows.append(li);
        }

        // `run(progress)`: the button is disabled while run works. A run that
        // calls progress("Sending the photo…") shows that on its button and
        // disables the Order's other buttons too, until it ends (ticket 12).
        // An action the server says is briefly out of reach (architecture
        // ticket 01) stays off; its reason is drawn under the buttons.
        function actionButton(action, handler, siblings = () => []) {
            const kind = {primary: " is-primary", danger: " is-danger"}[action.kind] || "";
            const button = node("button", `fth-btn${kind}`);
            button.type = "button";
            const name = handler.icon || action.icon;
            if (name) button.append(icon(name));
            const label = node("span", "", handler.label);
            button.append(label);
            if (action.available === false) {
                button.disabled = true;
                button.title = action.reason;
                return button;
            }
            button.addEventListener("click", async () => {
                if (button.disabled) return;
                button.disabled = true;
                let held = [];
                const progress = (text) => {
                    label.textContent = text;
                    button.setAttribute("aria-busy", "true");
                    if (!held.length) held = siblings().filter((other) => other !== button && !other.disabled);
                    held.forEach((other) => { other.disabled = true; });
                };
                try { await handler.run(progress); } catch (error) { onError(error); } finally {
                    button.disabled = false;
                    if (button.getAttribute("aria-busy")) { label.textContent = handler.label; button.removeAttribute("aria-busy"); }
                    held.forEach((other) => { other.disabled = false; });
                }
            });
            return button;
        }
        function drawDetail() {
            const view = views.find((item) => item.id === selected);
            root.classList.toggle("has-selection", Boolean(view));
            detail.replaceChildren();
            noticeSlot = null;
            if (!view) {
                if (views.length) { const none = node("div", "fth-empty"); none.append(icon("clipboard-list"), node("p", "", "Choose an Order to see it here.")); detail.append(none); }
                return;
            }
            const back = node("button", "fth-btn is-quiet fth-orders-back");
            back.type = "button";
            back.append(icon("arrow-left"), node("span", "", `All ${noun}`));
            back.addEventListener("click", () => { open(null, true); onSelect(null); });
            const hero = node("div", `fth-orders-hero tone-${view.tone}`);
            const badge = node("span", "fth-orders-hero-icon");
            badge.append(icon(view.icon));
            const words = node("div");
            const title = node("h2", "", view.title);
            title.tabIndex = -1;
            heading = title;
            words.append(node("p", "fth-orders-state", view.headline), title, node("p", "fth-orders-sub", view.farm ? `Order #${view.id} from ${view.farm}` : `Order #${view.id}`));
            hero.append(badge, words);
            detail.append(back, hero);

            const track = node("ol", `fth-orders-track tone-${view.tone}`);
            track.setAttribute("aria-label", "Progress");
            view.tracker.forEach((step) => {
                const li = node("li", `is-${step.state}`);
                if (step.state === "now") li.setAttribute("aria-current", "step");
                const dot = node("span", "fth-orders-node");
                dot.append(icon(step.icon));
                li.append(dot, node("span", "fth-orders-step", step.label), node("span", "fth-sr-only", `: ${STATE_WORDS[step.state]}`), node("span", "fth-orders-day", step.day));
                track.append(li);
            });
            detail.append(track);
            if (view.next) detail.append(node("p", "fth-orders-next", view.next));
            view.notes.forEach((note) => detail.append(node("p", "fth-orders-note", note)));

            const handlers = actions(orders.get(view.id)) || {};
            const drawn = view.actions.filter((action) => handlers[action.key]);
            const buttons = drawn.map((action) => actionButton(action, handlers[action.key], () => buttons));
            if (buttons.length) { const row = node("div", "fth-actions fth-orders-actions"); row.append(...buttons); detail.append(row); }
            drawn.filter((action) => action.available === false && action.reason).forEach((action) => detail.append(node("p", "fth-orders-note fth-orders-why", action.reason)));
            noticeSlot = node("div", "fth-orders-notice-slot");
            const notice = savedNotice(view.id);
            if (notice) noticeSlot.append(notice);
            detail.append(noticeSlot);
            const more = extra(orders.get(view.id), view);
            if (more) detail.append(more);

            const grid = node("div", "fth-orders-grid");
            const facts = node("section");
            const list = node("dl", "fth-orders-facts");
            view.details.forEach(([label, value]) => list.append(node("dt", "", label), node("dd", "", value)));
            facts.append(node("h3", "", "Details"), list);
            const history = node("section");
            const steps = node("ol", "fth-orders-timeline");
            view.timeline.forEach((item) => {
                const li = node("li");
                li.append(node("strong", "", item.label), node("span", "", [item.when, item.by, item.note].filter(Boolean).join(" · ")));
                steps.append(li);
            });
            history.append(node("h3", "", "Timeline"), view.timeline.length ? steps : node("p", "fth-orders-sub", "Nothing yet."));
            grid.append(facts, history);
            detail.append(grid);
            if (view.credit) detail.append(node("p", "fth-orders-credit", view.credit));
        }

        // Open an Order (or the list, with null). A deep link to an Order the
        // filter or search hides clears them first.
        function open(orderId, byPerson = false) {
            selected = orderId === null || orderId === undefined ? null : Number(orderId);
            const view = views.find((item) => item.id === selected);
            if (view && !arrange([view], {stage, query}).length) { stage = "all"; query = ""; input.value = ""; drawFilter(); }
            drawRows(); drawDetail();
            if (!wide() && typeof window.scrollTo === "function") window.scrollTo(0, 0);
            if (byPerson && view && !wide() && heading) heading.focus();
        }

        return {
            render(items) {
                const now = Date.now();
                orders = new Map(items.map((order) => [order.order_id, order]));
                views = items.map((order) => window.ordersV3.view(order, role, now));
                if (selected !== null && !orders.has(selected)) selected = null;
                [...notices.keys()].forEach((key) => { if (key !== "list" && !orders.has(key)) notices.delete(key); });
                drawFilter(); drawRows(); drawDetail();
            },
            select(orderId) { open(orderId); },
            notice(orderId, text, tone = "done") {
                const key = orderId !== null && orderId !== undefined && orders.has(Number(orderId)) ? Number(orderId) : "list";
                if (text) notices.set(key, {text, tone}); else notices.delete(key);
                // Only the notice is drawn again, so a button that is still
                // working stays disabled.
                drawListNotice();
                if (key !== "list" && key === selected && noticeSlot) { const box = savedNotice(key); noticeSlot.replaceChildren(...(box ? [box] : [])); }
            },
            get selected() { return selected; },
        };
    }

    window.fthOrdersList = {STAGES, menu, arrange, placeholder, grouped, create, noticeBox};
})();
