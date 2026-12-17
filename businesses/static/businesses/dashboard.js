(() => {
    "use strict";
    const API = "/api/businesses";
    const V3 = `${API}/v3`;
    const orders = window.ordersV3;
    const banner = document.getElementById("banner");
    const listingBox = document.getElementById("listings");
    const orderBox = document.getElementById("orders");
    const earlierBox = document.getElementById("earlier-orders");
    const pendingBox = document.getElementById("pending");
    const orderDialog = document.getElementById("order-dialog");
    const orderForm = document.getElementById("order-form");
    const quoteBox = document.getElementById("order-quote");
    const reportDialog = document.getElementById("report-dialog");
    const reportForm = document.getElementById("report-form");
    const unchosenDialog = document.getElementById("unchosen-dialog");
    const unchosenForm = document.getElementById("unchosen-form");
    const profileForm = document.getElementById("profile-form");
    const VIEWS = ["marketplace", "orders", "messages", "notifications", "profile"];
    let profile, listings = [], currentListing, currentOrder, quoteTimer, quoteSeq = 0, keepBanner = false, shownView = null;
    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    const button = (label, action) => { const element = node("button", label, "secondary small"); element.type = "button"; element.addEventListener("click", () => Promise.resolve().then(action).catch(showError)); return element; };
    function showError(error) { banner.classList.remove("is-info"); banner.textContent = error.message || "Could not reach the server."; banner.hidden = false; }
    function showInfo(message) { banner.classList.add("is-info"); banner.textContent = message; banner.hidden = false; }
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    const post = (url, body = {}) => api(url, {method: "POST", body: JSON.stringify(body)});
    // The hash names the view; "#orders/<order_id>" opens the Orders view
    // with that Order open (notifications link there).
    function route() {
        const [view, id] = location.hash.slice(1).split("/");
        const known = VIEWS.includes(view) ? view : "marketplace";
        return {view: known, orderId: known === "orders" && /^\d+$/.test(id || "") ? Number(id) : null};
    }
    function showView() {
        const {view, orderId} = route();
        shownView = view;
        document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== view; });
        window.fthLook.select(view);
        if (view === "orders") loadOrders().then(() => orderList.select(orderId)).catch(showError);
        if (view === "marketplace") loadListings().catch(showError);
        if (view === "messages") window.messaging.refresh();
    }
    // Switching tabs clears the banner; a switch the page makes itself keeps
    // it, since the banner says why ("Order #N proposed").
    function goTo(view) {
        if (location.hash === `#${view}`) { showView(); return; }
        keepBanner = true; location.hash = view;
    }

    // Marketplace
    function stockLine(listing) {
        if (listing.is_preorder) {
            const harvest = listing.harvesting_start && listing.harvesting_end ? ` · harvest ${listing.harvesting_start} to ${listing.harvesting_end}` : "";
            return `Preorder: ${orders.kg(listing.preorder_available_kg)} available${harvest}`;
        }
        return `${orders.kg(listing.available_stock_kg)} available`;
    }
    function renderListings() {
        listingBox.replaceChildren();
        if (!listings.length) listingBox.append(node("p", "No crops are available right now."));
        listings.forEach((listing) => {
            const card = node("article", undefined, "panel");
            if (listing.image_url) { const image = document.createElement("img"); image.src = listing.image_url; image.alt = listing.crop_name || "Crop"; card.append(image); }
            card.append(node("h2", listing.title || listing.crop_name || "Crop"));
            const badges = node("div", undefined, "listing-badges");
            if (listing.is_preorder) badges.append(node("span", "Preorder"));
            if (listing.farmer_delivers) badges.append(node("span", "Farmer delivers"));
            if (badges.childElementCount) card.append(badges);
            card.append(node("p", `${listing.farm_name || "Farm"} · ${stockLine(listing)}`), node("p", `${orders.peso(listing.price_per_kg)} per kg`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button(listing.is_preorder ? "Preorder" : "Order", () => openOrderDialog(listing)));
            if (listing.farmer_id) actions.append(button("Message farmer", () => window.messaging.start(listing.farmer_id)));
            card.append(actions);
            if (listing.stage_photos && listing.stage_photos.length) {
                const details = document.createElement("details"); details.append(node("summary", "Growing photos"));
                listing.stage_photos.forEach((photo) => {
                    if (!photo.photo_url) return;
                    const caption = node("p", `${photo.stage_label} · ${photo.taken_on}${photo.caption ? ` · ${photo.caption}` : ""}`);
                    const img = document.createElement("img"); img.src = photo.photo_url; img.alt = photo.caption || photo.stage_label;
                    details.append(caption, img);
                });
                card.append(details);
            }
            listingBox.append(card);
        });
    }
    async function loadListings() { listings = await api(`${V3}/listings/`); renderListings(); }

    // Proposing an Order
    function openOrderDialog(listing) {
        if (pending()) { goTo("orders"); throw new Error("Retry the pending proposal before proposing another order."); }
        currentListing = listing;
        orderForm.reset();
        orderForm.elements.agreed_price_per_kg.value = Number(listing.price_per_kg).toFixed(2);
        const max = listing.is_preorder ? listing.preorder_available_kg : listing.available_stock_kg;
        orderForm.elements.quantity_kg.max = max;
        document.getElementById("order-description").textContent = `${listing.title || listing.crop_name || "Crop"} from ${listing.farm_name || "the Farm"} · listed at ${orders.peso(listing.price_per_kg)}/kg · up to ${orders.kg(max)}${listing.is_preorder ? " (Preorder)" : ""}`;
        document.getElementById("delivery-who").textContent = listing.farmer_delivers
            ? "The Farmer carries it to your business, for a Delivery Fee by road distance."
            : "A Mover carries it to your business, for a Delivery Fee by road distance.";
        orderForm.querySelector("[data-result]").textContent = "";
        quoteBox.className = "order-quote"; quoteBox.textContent = "Enter a quantity to see the price.";
        orderDialog.showModal();
    }
    function quoteParams() {
        const e = orderForm.elements;
        if (!e.quantity_kg.value || Number(e.quantity_kg.value) <= 0) return null;
        return new URLSearchParams({quantity_kg: e.quantity_kg.value, agreed_price_per_kg: e.agreed_price_per_kg.value || "0", delivery_choice: e.delivery_choice.value});
    }
    async function refreshQuote() {
        const params = quoteParams();
        if (!params || !currentListing) { quoteBox.className = "order-quote"; quoteBox.textContent = "Enter a quantity to see the price."; return; }
        const seq = ++quoteSeq;
        quoteBox.className = "order-quote"; quoteBox.textContent = "Working out the price…";
        const response = await portal.api(`${V3}/listings/${currentListing.listing_id}/quote/?${params}`);
        if (seq !== quoteSeq) return;
        if (!response.ok) {
            quoteBox.className = "order-quote is-error";
            quoteBox.textContent = portal.flatten(response.data) || "The price could not be worked out.";
            return;
        }
        const quote = response.data;
        const lines = [`Produce: ${orders.kg(quote.quantity_kg)} × ${orders.peso(quote.agreed_price_per_kg)} = ${orders.peso(quote.produce_total)}`];
        if (quote.fulfilment !== "buyer_pickup") lines.push(`Delivery Fee: ${orders.peso(quote.delivery_fee)} (${quote.distance_km} km by road, ${quote.route_attribution})`);
        lines.push(`Total to pay ${quote.fulfilment === "buyer_pickup" ? "once you have collected it" : "once it has arrived"}: ${orders.peso(quote.total)}`);
        quoteBox.replaceChildren(...lines.flatMap((line, index) => (index ? [document.createElement("br"), line] : [line])));
    }
    orderForm.addEventListener("input", () => { clearTimeout(quoteTimer); quoteTimer = setTimeout(() => refreshQuote().catch(showError), 400); });
    function pendingKey() { return `fth_buyer_pending_proposal_${profile.user_id}`; }
    function pending() { const value = sessionStorage.getItem(pendingKey()); return value ? JSON.parse(value) : null; }
    function refreshPending() { pendingBox.hidden = !pending(); }
    function clearPending() { sessionStorage.removeItem(pendingKey()); refreshPending(); }
    // The idempotency key is stored before sending, so an unknown outcome can
    // be retried without placing a second Order.
    async function sendProposal(payload) {
        sessionStorage.setItem(pendingKey(), JSON.stringify(payload)); refreshPending();
        let response;
        try {
            response = await portal.api(`${V3}/orders/`, {method: "POST", body: JSON.stringify(payload)});
        } catch (error) {
            throw new Error("The proposal outcome is unknown. Use Retry pending proposal before proposing again.");
        }
        if (!response.ok) {
            if (response.status >= 500 && response.status !== 503) {
                throw new Error("The proposal outcome is unknown. Use Retry pending proposal before proposing again.");
            }
            clearPending();
            throw new Error(portal.flatten(response.data) || "The order could not be proposed.");
        }
        clearPending();
        if (orderDialog.open) orderDialog.close();
        goTo(`orders/${response.data.order_id}`);
        showInfo(`Order #${response.data.order_id} proposed. The Farmer will accept or decline it.`);
    }
    orderForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!orderForm.reportValidity() || !currentListing) return;
        const e = orderForm.elements;
        const payload = {listing_id: currentListing.listing_id, quantity_kg: e.quantity_kg.value, agreed_price_per_kg: Number(e.agreed_price_per_kg.value).toFixed(2), delivery_choice: e.delivery_choice.value, idempotency_key: orders.idempotencyKey()};
        const submit = orderForm.querySelector("button:not([type])"); submit.disabled = true;
        try { await sendProposal(payload); } catch (error) { orderForm.querySelector("[data-result]").textContent = error.message; }
        finally { submit.disabled = false; }
    });
    document.getElementById("retry-order").addEventListener("click", async (event) => {
        const payload = pending(); if (!payload) return;
        event.currentTarget.disabled = true;
        try { await sendProposal(payload); } catch (error) { showError(error); }
        finally { event.currentTarget.disabled = false; }
    });
    document.getElementById("close-order").addEventListener("click", () => orderDialog.close());

    // Orders
    // The Buyer's action map for the Orders list: label and what to do for
    // each action the Order view-model allows.
    function orderActions(order) {
        const base = `${V3}/orders/${order.order_id}`;
        const reload = () => loadOrders();
        return {
            pay: {label: order.payment && order.payment.status === "pending" ? "Continue to GCash" : `Pay ${orders.peso(order.total)} with GCash`, kind: "primary", run: async () => {
                const payment = await post(`${base}/pay/`);
                if (!payment.checkout_url) throw new Error("The payment page is not ready. Try again in a moment.");
                location.href = payment.checkout_url;
            }},
            withdraw: {label: "Withdraw", kind: "danger", run: async () => {
                const strike = orders.withdrawGivesStrike(order)
                    ? " It is less than 24 hours before the Pickup Date, so this records a Strike against you."
                    : " No Strike: it is more than 24 hours before the Pickup Date.";
                const yes = await window.fthLook.confirm({
                    title: `Withdraw Order #${order.order_id} (${order.crop_name || order.listing_title || "Crop"})?`,
                    message: `This ends the Order and the Farmer is told. It can't be undone.${strike}`,
                    confirmLabel: "Withdraw", cancelLabel: "Keep the Order", tone: "danger",
                });
                if (!yes) return;
                const result = await post(`${base}/withdraw/`); await reload();
                if (result.strike) showInfo(`Order #${order.order_id} was withdrawn and a Strike was recorded.`);
            }},
            report: {label: "Report a problem", kind: "danger", run: () => openDialog(reportDialog, reportForm, order)},
            unchosen: {label: "Cancel or collect it", kind: "primary", run: () => openDialog(unchosenDialog, unchosenForm, order)},
            photo: {label: "Arrival photo", run: async () => {
                const photo = await api(`${base}/arrival-photo/`);
                window.open(photo.url, "_blank", "noopener");
            }},
            message_farmer: {label: "Message Farmer", run: () => window.messaging.start(order.farmer_id)},
            message_mover: {label: "Message Mover", run: () => window.messaging.start(order.mover.user_id)},
        };
    }
    const orderList = window.fthOrdersList.create(orderBox, {
        role: "buyer",
        actions: orderActions,
        onError: showError,
        onSelect: (orderId) => { location.hash = orderId ? `orders/${orderId}` : "orders"; },
        empty: "No orders yet. Propose one from the Marketplace.",
    });
    function openDialog(dialog, form, order) {
        currentOrder = order; form.reset(); form.querySelector("[data-result]").textContent = ""; dialog.showModal();
    }
    reportForm.addEventListener("submit", async (event) => {
        event.preventDefault(); if (!reportForm.reportValidity() || !currentOrder) return;
        try {
            await post(`${V3}/orders/${currentOrder.order_id}/report-problem/`, {kind: reportForm.elements.kind.value, note: reportForm.elements.note.value.trim()});
            reportDialog.close(); showInfo(`Problem reported for Order #${currentOrder.order_id}. Your 24 hours to pay are paused; Staff will be in touch.`); await loadOrders();
        } catch (error) { reportForm.querySelector("[data-result]").textContent = error.message; }
    });
    unchosenForm.addEventListener("submit", async (event) => {
        event.preventDefault(); if (!unchosenForm.reportValidity() || !currentOrder) return;
        try {
            const choice = unchosenForm.elements.choice.value;
            await post(`${V3}/orders/${currentOrder.order_id}/unchosen-choice/`, {choice});
            unchosenDialog.close();
            showInfo(choice === "cancel" ? `Order #${currentOrder.order_id} is cancelled. Nothing was paid, so nothing is owed.` : `Order #${currentOrder.order_id} is now a Buyer Pickup with no Delivery Fee. Pay for the produce when you collect it.`);
            await loadOrders();
        } catch (error) { unchosenForm.querySelector("[data-result]").textContent = error.message; }
    });
    document.querySelectorAll("[data-close]").forEach((element) => element.addEventListener("click", () => element.closest("dialog").close()));
    async function loadOrders() {
        const [items, earlier] = await Promise.all([api(`${V3}/orders/`), api(`${API}/orders/`)]);
        refreshPending();
        orderList.render(items);
        renderEarlier(earlier);
    }
    function renderEarlier(items) {
        document.getElementById("earlier").hidden = !items.length;
        earlierBox.replaceChildren();
        items.forEach((order) => {
            const card = node("article", undefined, "fth-card");
            card.append(node("h3", `Reservation #${order.order_id} · ${order.crop_name || "Crop"}`), node("p", `${order.farm_name || "Farm"} · ${order.reservation_status} · quoted total ${orders.peso(order.total_payment)}`));
            const actions = node("div", undefined, "fth-actions");
            const action = (label, kind, run) => { const element = node("button", label, `fth-btn${kind}`); element.type = "button"; element.addEventListener("click", () => Promise.resolve().then(run).catch(showError)); return element; };
            if (order.reservation_status === "reserved" && !order.trip_id) actions.append(action("Cancel reservation", " is-danger", async () => {
                const yes = await window.fthLook.confirm({
                    title: `Cancel Reservation #${order.order_id} (${order.crop_name || "Crop"})?`,
                    message: "The reservation ends and the Farmer is told. It can't be undone.",
                    confirmLabel: "Cancel reservation", cancelLabel: "Keep it", tone: "danger",
                });
                if (!yes) return;
                await post(`${API}/orders/${order.order_id}/cancel/`); await loadOrders();
            }));
            if (order.farmer_id) actions.append(action("Message Farmer", "", () => window.messaging.start(order.farmer_id)));
            if (order.delivery_manager_id) actions.append(action("Message Mover", "", () => window.messaging.start(order.delivery_manager_id)));
            card.append(actions); earlierBox.append(card);
        });
    }

    // Back from GCash: ?payment=success|failed&order=<id>
    function paymentReturn() {
        const params = new URLSearchParams(location.search);
        const result = params.get("payment"); const orderId = params.get("order");
        if (!result || !orderId) return;
        history.replaceState(null, "", `${location.pathname}#orders/${orderId}`);
        if (result === "success") showInfo(`Thank you. Order #${orderId} is updated as soon as GCash confirms the payment.`);
        else showError(new Error(`The payment for Order #${orderId} did not go through. You can try again from the Order.`));
    }

    // Profile
    function renderProfile() {
        const details = document.getElementById("profile-details"); details.replaceChildren();
        [["Name", [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ")], ["Username", profile.username], ["Phone", profile.phone_number], ["Business", profile.organization?.business_name]].forEach(([label, value]) => { details.append(node("dt", label), node("dd", value || "Not set")); });
    }
    document.getElementById("edit-profile").addEventListener("click", () => {
        ["username", "first_name", "middle_name", "last_name"].forEach((name) => { profileForm.elements[name].value = profile[name] || ""; });
        profileForm.hidden = false; document.getElementById("profile-details").hidden = true;
    });
    document.getElementById("cancel-profile").addEventListener("click", () => { profileForm.hidden = true; document.getElementById("profile-details").hidden = false; });
    profileForm.addEventListener("submit", async (event) => {
        event.preventDefault(); if (!profileForm.reportValidity()) return;
        const payload = Object.fromEntries(["username", "first_name", "middle_name", "last_name"].map((name) => [name, profileForm.elements[name].value.trim()]));
        try {
            profile = await api(`${API}/me/`, {method: "PATCH", body: JSON.stringify(payload)});
            renderProfile(); profileForm.hidden = true; document.getElementById("profile-details").hidden = false;
        } catch (error) { profileForm.querySelector("[data-result]").textContent = error.message; }
    });
    ["signout", "signout-mobile"].forEach((id) => {
        document.getElementById(id).addEventListener("click", async () => {
            try { await portal.logout(); } catch (error) { showError(error); }
            location.href = "/users/frontend_access/businesses/login/";
        });
    });
    window.addEventListener("hashchange", () => {
        // The Buyer opening or leaving an Order only moves the selection; a
        // switch the page makes itself (after proposing) loads the list again.
        if (!keepBanner && shownView === "orders" && route().view === "orders") { orderList.select(route().orderId); return; }
        if (!keepBanner) banner.hidden = true;
        keepBanner = false;
        showView();
    });
    async function init() {
        if (!portal.hasSession()) { location.href = "/users/frontend_access/businesses/login/"; return; }
        profile = await api(`${API}/me/`);
        renderProfile(); paymentReturn(); showView();
    }
    init().catch(showError);
})();
