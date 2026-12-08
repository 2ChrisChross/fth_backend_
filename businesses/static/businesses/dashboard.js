(() => {
    "use strict";
    const banner = document.getElementById("banner");
    const listingBox = document.getElementById("listings");
    const orderBox = document.getElementById("orders");
    const pendingBox = document.getElementById("pending");
    const orderDialog = document.getElementById("order-dialog");
    const orderForm = document.getElementById("order-form");
    const profileForm = document.getElementById("profile-form");
    let profile, listings = [], companies = [], currentListing;
    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    const button = (label, action) => { const element = node("button", label, "secondary small"); element.type = "button"; element.addEventListener("click", () => Promise.resolve().then(action).catch(showError)); return element; };
    function showError(error) { banner.textContent = error.message || "Could not reach the server."; banner.hidden = false; }
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    function showView() {
        const hash = location.hash.slice(1);
        const view = ["marketplace", "orders", "messages", "notifications", "profile"].includes(hash) ? hash : "marketplace";
        document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== view; });
        document.querySelectorAll("[data-view]").forEach((link) => link.classList.toggle("active", link.dataset.view === view));
        if (view === "orders") loadOrders().catch(showError);
        if (view === "messages") window.messaging.refresh();
    }
    function pendingKey() { return `fth_buyer_pending_order_${profile.user_id}`; }
    function pending() { const value = sessionStorage.getItem(pendingKey()); return value ? JSON.parse(value) : null; }
    function refreshPending() { pendingBox.hidden = !pending(); }
    function renderListings() {
        listingBox.replaceChildren();
        if (!listings.length) listingBox.append(node("p", "No crops are available right now."));
        listings.forEach((listing) => {
            const card = node("article", undefined, "panel");
            if (listing.image_url) { const image = document.createElement("img"); image.src = listing.image_url; image.alt = listing.crop_name || "Crop"; card.append(image); }
            card.append(node("h2", listing.title || listing.crop_name || "Crop"), node("p", `${listing.farm_name || "Farm"} · ${listing.available_stock_kg} kg available`), node("p", `₱${listing.price_per_kg} per kg`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Reserve", () => {
                if (pending()) { location.hash = "orders"; throw new Error("Resolve the pending reservation before placing another order."); }
                currentListing = listing;
                orderForm.reset();
                document.getElementById("order-description").textContent = `${listing.title || listing.crop_name || "Crop"} · ₱${listing.price_per_kg}/kg`;
                orderForm.querySelector("[data-result]").textContent = "";
                orderDialog.showModal();
            }));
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
    async function loadOrders() {
        const orders = await api("/api/businesses/orders/");
        refreshPending(); orderBox.replaceChildren();
        if (!orders.length) orderBox.append(node("p", "No reservations yet."));
        orders.forEach((order) => {
            const card = node("article", undefined, "panel");
            card.append(node("h2", `Order #${order.order_id} · ${order.crop_name || "Crop"}`), node("p", `${order.farm_name || "Farm"} · ${order.reservation_status} · quoted total ₱${order.total_payment}`));
            const actions = node("div", undefined, "buyer-actions");
            if (order.reservation_status === "reserved" && !order.trip_id) actions.append(button("Cancel reservation", async () => {
                if (!confirm("Cancel this reservation?")) return;
                await api(`/api/businesses/orders/${order.order_id}/cancel/`, {method: "POST", body: "{}"}); await loadOrders(); await loadListings();
            }));
            if (order.farmer_id) actions.append(button("Message farmer", () => window.messaging.start(order.farmer_id)));
            if (order.delivery_manager_id) actions.append(button("Message logistics", () => window.messaging.start(order.delivery_manager_id)));
            card.append(actions); orderBox.append(card);
        });
    }
    async function loadListings() { listings = await api("/api/businesses/listings/"); renderListings(); }
    async function sendOrder(payload) {
        sessionStorage.setItem(pendingKey(), JSON.stringify(payload)); refreshPending();
        let response;
        try {
            response = await portal.api("/api/businesses/v2/orders/", {method: "POST", body: JSON.stringify(payload)});
        } catch (error) {
            throw new Error("The reservation outcome is unknown. Use Retry pending reservation before ordering again.");
        }
        if (response.status === 409 && response.data?.code === "repeat_order_confirmation_required") {
            if (!confirm("You already have an active reservation for this crop type from this farm. Place another order?")) {
                sessionStorage.removeItem(pendingKey()); refreshPending(); return;
            }
            payload.confirm_repeat = true;
            return sendOrder(payload);
        }
        if (!response.ok) {
            if (response.status >= 500 || response.status === 408) {
                throw new Error("The reservation outcome is unknown. Use Retry pending reservation before ordering again.");
            }
            sessionStorage.removeItem(pendingKey()); refreshPending();
            throw new Error(portal.flatten(response.data) || "Reservation failed.");
        }
        sessionStorage.removeItem(pendingKey()); refreshPending();
        orderDialog.close(); location.hash = "orders";
        await Promise.all([loadOrders(), loadListings()]);
    }
    orderForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!orderForm.reportValidity() || !currentListing) return;
        if (pending()) return showError(new Error("Resolve the pending reservation first."));
        const payload = {listing_id: currentListing.listing_id, quantity_kg: orderForm.elements.quantity_kg.value, idempotency_key: crypto.randomUUID()};
        if (orderForm.elements.delivery_date.value) payload.delivery_date = orderForm.elements.delivery_date.value;
        if (orderForm.elements.delivery_company_id.value) payload.delivery_company_id = Number(orderForm.elements.delivery_company_id.value);
        const submit = orderForm.querySelector("[type=submit], button:not([type])"); submit.disabled = true;
        try { await sendOrder(payload); } catch (error) { showError(error); }
        finally { submit.disabled = false; }
    });
    document.getElementById("retry-order").addEventListener("click", async (event) => {
        const payload = pending(); if (!payload) return;
        event.currentTarget.disabled = true;
        try { await sendOrder(payload); } catch (error) { showError(error); }
        finally { event.currentTarget.disabled = false; }
    });
    document.getElementById("close-order").addEventListener("click", () => orderDialog.close());
    document.getElementById("contact-company").addEventListener("click", async () => {
        const selected = companies.find((company) => String(company.company_id) === orderForm.elements.delivery_company_id.value);
        if (!selected || !selected.manager_id) {
            orderForm.querySelector("[data-result]").textContent = "Select a delivery company first.";
            return;
        }
        try { orderDialog.close(); await window.messaging.start(selected.manager_id); }
        catch (error) { showError(error); }
    });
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
            profile = await api("/api/businesses/me/", {method: "PATCH", body: JSON.stringify(payload)});
            renderProfile(); profileForm.hidden = true; document.getElementById("profile-details").hidden = false;
        } catch (error) { profileForm.querySelector("[data-result]").textContent = error.message; }
    });
    ["signout", "signout-mobile"].forEach((id) => {
        document.getElementById(id).addEventListener("click", async () => {
            try { await portal.logout(); } catch (error) { showError(error); }
            location.href = "/users/frontend_access/businesses/login/";
        });
    });
    window.addEventListener("hashchange", showView);
    async function init() {
        if (!portal.hasSession()) { location.href = "/users/frontend_access/businesses/login/"; return; }
        [profile, companies] = await Promise.all([api("/api/businesses/me/"), api("/api/businesses/delivery-companies/")]);
        const select = orderForm.elements.delivery_company_id;
        companies.forEach((company) => { const option = node("option", company.business_name); option.value = company.company_id; select.append(option); });
        renderProfile(); await loadListings(); showView();
    }
    init().catch(showError);
})();
