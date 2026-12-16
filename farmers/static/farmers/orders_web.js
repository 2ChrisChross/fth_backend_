(() => {
    "use strict";
    // The Farmer's v3 Orders page and the money on Home. dashboard_web.js
    // shows and hides the panels; this file fills #orders and the Home stats.
    const API = "/api/farmers";
    const orders = window.ordersV3;
    const banner = document.getElementById("banner");
    const list = document.getElementById("farmer-orders");
    const acceptDialog = document.getElementById("accept-dialog");
    const acceptForm = document.getElementById("accept-form");
    const declineDialog = document.getElementById("decline-dialog");
    const declineForm = document.getElementById("decline-form");
    const needsYou = (order) => order.status === "proposed"
        || (["accepted", "paid"].includes(order.status) && order.fulfilment === "farmer_delivers")
        // A Buyer Pickup is marked collected whether or not it was paid first (ticket 39).
        || (["accepted", "paid"].includes(order.status) && order.fulfilment === "buyer_pickup")
        || (order.status === "picked_up" && order.fulfilment === "farmer_delivers");
    const FILTERS = {
        todo: needsYou,
        active: (order) => orders.ACTIVE.includes(order.status),
        completed: (order) => order.status === "completed",
        ended: (order) => orders.ENDED.includes(order.status),
        all: () => true,
    };
    let filter = "todo", current = null;

    const node = (tag, text, className) => {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    };
    function showError(error) {
        banner.classList.remove("is-info");
        banner.textContent = error.message || "Could not reach the server.";
        banner.hidden = false;
        window.scrollTo({top: 0, behavior: "smooth"});
    }
    function showInfo(message) { banner.classList.add("is-info"); banner.textContent = message; banner.hidden = false; }
    async function api(url, options = {}) {
        const result = await portal.api(url, options);
        if (!result.ok) throw new Error(portal.flatten(result.data || {}) || `Request failed (${result.status}).`);
        return result.data;
    }
    const post = (url, body = {}) => api(url, {method: "POST", body: JSON.stringify(body)});
    const today = () => {
        const now = new Date();
        return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    };
    const summary = (order) => `Order #${order.order_id}: ${orders.kg(order.quantity_kg)} of ${order.crop_name || "your crop"} at ${orders.peso(order.agreed_price_per_kg)}/kg (${orders.peso(order.produce_total)}), ${orders.FULFILMENT[order.fulfilment] || order.fulfilment}.`;

    async function openAccept(order) {
        current = order;
        acceptForm.reset();
        acceptForm.querySelector("[data-result]").textContent = "";
        document.getElementById("accept-summary").textContent = summary(order);
        const input = acceptForm.elements.pickup_date;
        input.min = today(); input.max = "";
        let hint = order.is_preorder
            ? "This is a Preorder: no stock is held now. The Pickup Date must fall within your harvesting window."
            : "Stock is held for the Buyer, who then has 24 hours to pay.";
        if (order.is_preorder) {
            const calendar = await portal.api(`${API}/listings/${order.listing_id}/calendar/`);
            const data = calendar.ok ? calendar.data : null;
            if (data && data.harvesting_start && data.harvesting_end) {
                input.min = data.harvesting_start > today() ? data.harvesting_start : today();
                input.max = data.harvesting_end;
                hint += ` Harvest: ${data.harvesting_start} to ${data.harvesting_end}.`;
            }
        }
        document.getElementById("accept-hint").textContent = hint;
        acceptDialog.showModal();
    }
    acceptForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!acceptForm.reportValidity() || !current) return;
        try {
            await post(`${API}/v3/orders/${current.order_id}/accept/`, {pickup_date: acceptForm.elements.pickup_date.value});
            acceptDialog.close();
            showInfo(`Order #${current.order_id} accepted. The Buyer has 24 hours to pay.`);
            await refresh();
        } catch (error) { acceptForm.querySelector("[data-result]").textContent = error.message; }
    });
    declineForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!current) return;
        try {
            await post(`${API}/v3/orders/${current.order_id}/decline/`, {reason: declineForm.elements.reason.value.trim()});
            declineDialog.close();
            await refresh();
        } catch (error) { declineForm.querySelector("[data-result]").textContent = error.message; }
    });

    async function arrived(order) {
        const file = await orders.pickImage();
        if (!file) return;
        const token = await orders.uploadArrivalPhoto(api, `${API}/v3/orders/${order.order_id}/photo-slot/`, file);
        await post(`${API}/v3/orders/${order.order_id}/arrived/`, {photo: token});
        showInfo(`Order #${order.order_id} marked arrived. The Buyer is asked to pay; your Payouts follow their Payment.`);
        await refresh();
    }

    function actionsFor(order) {
        const base = `${API}/v3/orders/${order.order_id}`;
        const map = {
            accept: {label: "Accept", kind: "primary", run: () => openAccept(order)},
            decline: {label: "Decline", kind: "danger", run: () => {
                current = order; declineForm.reset(); declineForm.querySelector("[data-result]").textContent = "";
                document.getElementById("decline-summary").textContent = summary(order);
                declineDialog.showModal();
            }},
            picked_up: {label: "Picked up: I'm setting off", kind: "primary", run: async () => {
                if (!window.confirm(`Mark Order #${order.order_id} picked up? Do this when the produce leaves your Farm.`)) return;
                await post(`${base}/picked-up/`); await refresh();
            }},
            collected: {label: "Buyer collected it", kind: "primary", run: async () => {
                if (!window.confirm(`Did the Buyer collect Order #${order.order_id}? ${order.status === "paid" ? "This completes the Order." : "The Buyer is then asked to pay, and the Order completes when they do."}`)) return;
                await post(`${base}/picked-up/`); await refresh();
            }},
            arrived: {label: "Arrived (take photo)", kind: "primary", run: () => arrived(order)},
            photo: {label: "Arrival photo", run: async () => {
                const photo = await api(`${base}/photo/`);
                window.open(photo.url, "_blank", "noopener");
            }},
        };
        const actions = orders.farmerActions(order).map((key) => map[key]);
        actions.push({label: "Message buyer", run: () => window.messaging.start(order.buyer_id)});
        if (order.mover) actions.push({label: "Message Mover", run: () => window.messaging.start(order.mover.user_id)});
        return actions;
    }

    function renderOrders(items) {
        document.querySelectorAll("#order-filters [data-filter]").forEach((element) => element.classList.toggle("active", element.dataset.filter === filter));
        const shown = items.filter(FILTERS[filter]);
        list.replaceChildren();
        if (!shown.length) {
            list.append(node("p", items.length ? "Nothing here right now." : "No orders yet. Buyers can order once a crop is listed with stock and a price, or with an expected harvest for Preorders.", "muted"));
        }
        shown.forEach((order) => list.append(orders.card(order, {role: "farmer", actions: actionsFor(order), onError: showError})));
    }
    function renderStats(items, money) {
        const active = items.filter((order) => orders.ACTIVE.includes(order.status));
        const waiting = items.filter(needsYou).length;
        document.getElementById("stat-active").textContent = String(active.length);
        document.getElementById("stat-active-note").textContent = waiting ? `${waiting} need${waiting === 1 ? "s" : ""} you. See Orders.` : "Orders in progress.";
        if (!money) return;
        document.getElementById("stat-earnings").textContent = orders.peso(money.paid_out_total);
        const totals = document.getElementById("payout-totals");
        totals.replaceChildren();
        [[money.paid_out_total, "Paid out"], [money.upcoming_total, "On the way"]].forEach(([value, label]) => {
            const box = node("div"); box.append(node("strong", orders.peso(value)), node("span", label)); totals.append(box);
        });
        const owed = document.getElementById("owed-note");
        owed.hidden = !money.owed_total;
        owed.textContent = money.owed_total ? `You owe ${orders.peso(money.owed_total)} for cancelled Orders you were already paid for. It is taken out of your next Payouts.` : "";
        const box = document.getElementById("payout-list");
        box.replaceChildren();
        if (!money.payouts.length) { box.append(node("p", "No Payouts yet.", "muted")); return; }
        const table = node("table", undefined, "money-table");
        const head = node("tr");
        ["Order", "For", "Amount", "Status", "Date"].forEach((label) => head.append(node("th", label)));
        table.append(head);
        money.payouts.slice(0, 20).forEach((payout) => {
            const row = node("tr");
            const amount = `${orders.peso(payout.amount)}${payout.deducted ? ` (${orders.peso(payout.deducted)} owed taken out)` : ""}`;
            [`#${payout.order_id}`, payout.kind === "farmer" ? "Produce" : "Delivery Fee", amount, payout.status_label, new Date(payout.completed_at || payout.created_at).toLocaleDateString()].forEach((value) => row.append(node("td", value)));
            table.append(row);
        });
        box.append(table);
    }
    async function refresh() {
        const [items, money] = await Promise.all([api(`${API}/v3/orders/`), portal.api(`${API}/payouts/`)]);
        renderOrders(items);
        renderStats(items, money.ok ? money.data : null);
    }
    document.querySelectorAll("#order-filters [data-filter]").forEach((element) => element.addEventListener("click", () => {
        filter = element.dataset.filter; refresh().catch(showError);
    }));
    function onView() {
        const view = location.hash.slice(1) || "home";
        if ((view === "orders" || view === "home") && portal.hasSession()) refresh().catch(showError);
    }
    window.addEventListener("hashchange", onView);
    onView();
})();
