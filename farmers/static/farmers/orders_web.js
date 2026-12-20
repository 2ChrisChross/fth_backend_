(() => {
    "use strict";
    // The Farmer's Home ("what needs you") and Orders pages (UI refresh
    // ticket 09). Orders use the shared look-D list (orders_list.js) from the
    // Farmer's side; "#orders/<order_id>" opens the Orders page with that
    // Order open (notifications link there). dashboard_web.js shows and hides
    // the panels; this file fills Home and Orders.
    const API = "/api/farmers";
    const orders = window.ordersV3;
    const wording = window.farmerOrderWording;
    const format = window.fthFormat;
    const {say} = window.farmerPage;
    const acceptDialog = document.getElementById("accept-dialog");
    const acceptForm = document.getElementById("accept-form");
    const declineDialog = document.getElementById("decline-dialog");
    const declineForm = document.getElementById("decline-form");
    let current = null, shownView = null;

    const node = (tag, text, className) => {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    };
    // The banner says what just happened; its × closes it (farmer_page.js).
    const showError = (error) => say(error.message || "Could not reach the server.", false);
    const showInfo = (message) => say(message, true);
    async function api(url, options = {}) {
        const result = await portal.api(url, options);
        if (!result.ok) throw new Error(portal.flatten(result.data || {}) || `Request failed (${result.status}).`);
        return result.data;
    }
    const post = (url, body = {}) => api(url, {method: "POST", body: JSON.stringify(body)});
    // Today in the Philippines, whatever the device's zone (code review S3).
    const today = () => format.today();
    const cropOf = (order) => order.crop_name || order.listing_title || "your crop";
    const named = (order) => `Order #${order.order_id} (${cropOf(order)})`;
    const summary = (order) => `${named(order)}: ${format.weight(order.quantity_kg)} at ${format.money(order.agreed_price_per_kg)} per kg (${format.money(order.produce_total)}). ${orders.FULFILMENT[order.fulfilment] || order.fulfilment}.`;
    // "today", "tomorrow" or "Sun, Dec 20", for the middle of a line.
    const day = (value) => format.date(value).replace(/^(Today|Tomorrow|Yesterday)$/, (word) => word.toLowerCase());
    const ask = (options) => window.fthLook.confirm({cancelLabel: "Not yet", tone: "primary", ...options});

    // ---- Accept and Decline: dialogs with a field each ----
    async function openAccept(order) {
        current = order;
        acceptForm.reset();
        acceptForm.querySelector("[data-result]").textContent = "";
        document.getElementById("accept-summary").textContent = summary(order);
        const input = acceptForm.elements.pickup_date;
        input.min = today(); input.max = "";
        let calendar = null;
        if (order.is_preorder) {
            const found = await portal.api(`${API}/listings/${order.listing_id}/calendar/`);
            calendar = found.ok ? found.data : null;
            if (calendar && calendar.harvesting_start && calendar.harvesting_end) {
                input.min = calendar.harvesting_start > today() ? calendar.harvesting_start : today();
                input.max = calendar.harvesting_end;
            }
        }
        document.getElementById("accept-hint").textContent = wording.acceptHint(order, calendar);
        acceptDialog.showModal();
    }
    acceptForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!acceptForm.reportValidity() || !current) return;
        try {
            await post(`${API}/v3/orders/${current.order_id}/accept/`, {pickup_date: acceptForm.elements.pickup_date.value});
            acceptDialog.close();
            showInfo(wording.accepted(current));
            await load();
        } catch (error) { acceptForm.querySelector("[data-result]").textContent = error.message; }
    });
    function openDecline(order) {
        current = order;
        declineForm.reset();
        declineForm.querySelector("[data-result]").textContent = "";
        document.getElementById("decline-summary").textContent = summary(order);
        declineDialog.showModal();
    }
    declineForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!current) return;
        try {
            await post(`${API}/v3/orders/${current.order_id}/decline/`, {reason: declineForm.elements.reason.value.trim()});
            declineDialog.close();
            showInfo(`${named(current)} declined. ${orders.party(current, "buyer", {start: true})} is told.`);
            await load();
        } catch (error) { declineForm.querySelector("[data-result]").textContent = error.message; }
    });

    // ---- The Farmer's action map for the Orders list ----
    function actionsFor(order) {
        const base = `${API}/v3/orders/${order.order_id}`;
        // The Buyer by their Business, as on the Order (ticket 18).
        const buyer = orders.party(order, "buyer"), Buyer = orders.party(order, "buyer", {start: true});
        const about = {order_id: order.order_id, crop_name: order.crop_name};
        return {
            accept: {label: "Accept", run: () => openAccept(order)},
            decline: {label: "Decline", run: () => openDecline(order)},
            picked_up: {label: "Picked up: I'm setting off", run: async () => {
                const yes = await ask({title: `Mark ${named(order)} picked up?`, message: `Do this when the produce leaves your Farm. ${Buyer} is told it is on the way.`, confirmLabel: "Picked up"});
                if (!yes) return;
                await post(`${base}/picked-up/`);
                showInfo(`${named(order)} is on the way. Mark it arrived with a photo at the business.`);
                await load();
            }},
            collected: {label: `${order.buyer_name || "Buyer"} collected it`, run: async () => {
                const yes = await ask({title: `Did ${buyer} collect ${named(order)}?`, message: `${Buyer} is then asked to pay, and the Order completes when they do. Your Payout follows their Payment.`, confirmLabel: "Yes, collected"});
                if (!yes) return;
                await post(`${base}/picked-up/`);
                showInfo(`${named(order)} collected. ${Buyer} is asked to pay.`);
                await load();
            }},
            arrived: {label: "Arrived (take photo)", run: async (progress) => {
                const yes = await ask({title: `Mark ${named(order)} arrived?`, message: `Take a photo of the produce at the business. ${Buyer} is then asked to pay; your Payout follows their Payment.`, confirmLabel: "Take photo"});
                if (!yes) return;
                const file = await orders.pickImage();
                if (!file) return;
                // The buttons wait until it is done, so a double tap sends
                // once (code review P5, as the Mover's).
                progress("Sending the photo…");
                const token = await orders.uploadArrivalPhoto(api, `${base}/photo-slot/`, file);
                progress("Marking it arrived…");
                await post(`${base}/arrived/`, {photo: token});
                showInfo(`${named(order)} marked arrived. ${Buyer} is asked to pay; your Payout follows their Payment.`);
                await load();
            }},
            photo: {label: "Arrival photo", run: async () => {
                const photo = await api(`${base}/photo/`);
                window.open(photo.url, "_blank", "noopener");
            }},
            message_buyer: {label: orders.messageLabel(order, "message_buyer"), run: () => window.messaging.start(order.buyer_id, about)},
            message_mover: {label: orders.messageLabel(order, "message_mover"), run: () => window.messaging.start(order.mover.user_id, about)},
        };
    }
    // ---- Group pooling (capstone ticket 12) ----
    // An Accepted Order a Mover carries: how many nearby Farms ship to the
    // same town in one window (counts only, never which), and whether the
    // Farmer is open to a shared pickup.
    function pooling(order) {
        if (order.status !== "accepted" || order.fulfilment !== "mover") return null;
        const box = node("section", undefined, "farmer-pooling");
        box.append(node("h3", "Shared pickup"));
        const pool = order.pooling;
        if (pool && pool.nearby_farms > 0) {
            const farms = pool.nearby_farms === 1 ? "1 nearby Farm is" : `${pool.nearby_farms} nearby Farms are`;
            const where = format.place(pool.dropoff_area) || "the same town";
            const when = pool.window_start === pool.window_end ? `on ${day(pool.window_start)}` : `between ${day(pool.window_start)} and ${day(pool.window_end)}`;
            box.append(node("p", `${farms} shipping ${format.weight(pool.total_kg)} to ${where} ${when}.`, "farmer-pooling-line"));
        }
        // Capstone ticket 28: the owner's words; never promise a faster pickup.
        box.append(node("p", "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner.", "farmer-pooling-why"));
        box.append(node("p", "A Mover may carry Orders from nearby Farms together. Farm to Home never shows which Farms or whose they are.", "fth-hint"));
        const open = Boolean(order.open_to_shared_pickup);
        const toggle = node("button", open ? "Not open to a shared pickup" : "I'm open to a shared pickup", `fth-btn${open ? "" : " is-primary"}`);
        toggle.type = "button";
        toggle.addEventListener("click", async () => {
            if (toggle.disabled) return;
            toggle.disabled = true;
            try {
                await api(`${API}/v3/orders/${order.order_id}/shared-pickup/`, {method: "PUT", body: JSON.stringify({open_to_shared_pickup: !open})});
                showInfo(open ? `${named(order)}: not open to a shared pickup.` : `${named(order)}: you're open to a shared pickup. Movers see its group first.`);
                await load();
            } catch (error) { showError(error); } finally { toggle.disabled = false; }
        });
        box.append(toggle);
        return box;
    }
    const orderList = window.fthOrdersList.create(document.getElementById("farmer-orders"), {
        role: "farmer",
        actions: actionsFor,
        extra: (order) => pooling(order),
        onError: showError,
        onSelect: (orderId) => { location.hash = orderId ? `orders/${orderId}` : "orders"; },
        empty: "No orders yet. Buyers can order once a crop is listed with stock and a price.",
    });

    // ---- Home: what needs the Farmer, and their money ----
    // From the Order view-model (code review S6): proposals at stage
    // "proposed"; Accepted Orders the Farmer hands over (to a Mover, to the
    // Buyer, or by delivering it), and their own deliveries still on the
    // road (picked up, and the Farmer's move: mark it arrived).
    const farmerView = (order) => orders.view(order, "farmer");
    const proposal = (order) => farmerView(order).stage === "proposed";
    const toHandOver = (order) => { const view = farmerView(order); return view.stage === "accepted" || (view.stage === "picked_up" && view.bucket === "you"); };
    function homeList(id, list, none) {
        const box = document.getElementById(id);
        box.replaceChildren();
        if (!list.length) { box.append(node("li", none, "farmer-home-none")); return; }
        list.forEach((order) => {
            const shown = orders.view(order, "farmer");
            const link = node("a", undefined, `farmer-home-row tone-${shown.tone}`);
            link.href = `#orders/${order.order_id}`;
            const main = node("span", undefined, "farmer-home-main");
            main.append(node("span", shown.title, "farmer-home-title"), node("span", `#${order.order_id}${order.pickup_date ? ` · Pickup ${day(order.pickup_date)}` : ""}`, "farmer-home-sub"));
            const side = node("span", undefined, "farmer-home-side");
            side.append(node("span", shown.headline, `fth-badge tone-${shown.tone}`), node("span", shown.total, "farmer-home-amount"));
            link.append(main, side);
            const item = node("li");
            item.append(link);
            box.append(item);
        });
    }
    function renderMoney(money) {
        const box = document.getElementById("home-money");
        const list = document.getElementById("home-payouts");
        box.replaceChildren();
        list.replaceChildren();
        if (!money) { box.append(node("p", "Your Payouts could not be loaded.", "farmer-home-none")); return; }
        [[money.paid_out_total, "Paid out"], [money.upcoming_total, "On the way"]].forEach(([value, label]) => {
            const total = node("div", undefined, "farmer-home-total");
            total.append(node("strong", format.money(value)), node("span", label));
            box.append(total);
        });
        if (!money.payouts.length) { list.append(node("li", "No Payouts yet.", "farmer-home-none")); return; }
        money.payouts.slice(0, 10).forEach((payout) => {
            const item = node("li");
            const link = node("a", undefined, "farmer-home-payout");
            link.href = `#orders/${payout.order_id}`;
            link.append(
                node("span", `#${payout.order_id} · ${payout.kind === "farmer" ? "Produce" : "Delivery Fee"}`),
                node("span", format.money(payout.amount), "farmer-home-amount"),
                node("span", `${payout.status_label} · ${format.date(payout.completed_at || payout.created_at)}`, "farmer-home-sub"),
            );
            item.append(link);
            list.append(item);
        });
    }
    function renderHome(items, money) {
        const byPickup = (a, b) => String(a.pickup_date || "").localeCompare(String(b.pickup_date || "")) || a.order_id - b.order_id;
        homeList("home-proposals", items.filter(proposal).sort((a, b) => a.order_id - b.order_id), "No proposals waiting.");
        homeList("home-handover", items.filter(toHandOver).sort(byPickup), "Nothing to hand over.");
        renderMoney(money);
    }
    // The Orders menu item counts the Orders that need the Farmer.
    function renderBadge(items) {
        const count = items.filter((order) => orders.view(order, "farmer").bucket === "you").length;
        document.querySelectorAll("[data-orders-count]").forEach((element) => { element.textContent = count ? String(count) : ""; });
    }

    // Each Order carries the Farmer's own Payouts for it, so it can say
    // whether its Payout was paid out.
    async function load() {
        const [items, money] = await Promise.all([api(`${API}/v3/orders/`), portal.api(`${API}/payouts/`)]);
        const payouts = money.ok ? money.data.payouts : [];
        const withPayouts = items.map((order) => ({...order, payouts: payouts.filter((payout) => payout.order_id === order.order_id)}));
        orderList.render(withPayouts);
        renderHome(withPayouts, money.ok ? money.data : null);
        renderBadge(withPayouts);
    }

    function route() {
        const [view, id] = location.hash.slice(1).split("/");
        return {view: view || "home", orderId: view === "orders" && /^\d+$/.test(id || "") ? Number(id) : null};
    }
    function onView() {
        const {view, orderId} = route();
        const stayed = shownView === "orders" && view === "orders";
        shownView = view;
        if (!portal.hasSession()) return;
        // Opening or leaving an Order only moves the selection.
        if (stayed) { orderList.select(orderId); return; }
        if (view === "orders") load().then(() => orderList.select(orderId)).catch(showError);
        else if (view === "home") load().catch(showError);
    }
    // dashboard_web.js wires every dialog's [data-close] button.
    window.addEventListener("hashchange", onView);
    onView();
})();
