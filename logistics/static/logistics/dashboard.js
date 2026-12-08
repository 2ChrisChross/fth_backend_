(() => {
    "use strict";
    const API = portal.API;
    const LOGIN = document.body.dataset.login;
    const TRIP_STATUS = {1: "Planned", 2: "In transit", 3: "Completed"};
    const bodyTypes = JSON.parse(document.getElementById("body-types").textContent || "{}");
    const banner = document.getElementById("banner");
    const deliveryBox = document.getElementById("deliveries");
    const tripBox = document.getElementById("trips");
    const vehicleBox = document.getElementById("vehicles");
    const tripForm = document.getElementById("trip-form");
    const vehicleForm = document.getElementById("vehicle-form");
    const profileForm = document.getElementById("profile-form");
    const selected = new Set();
    let profile, vehicles = [];
    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    const button = (label, action) => { const element = node("button", label, "secondary small"); element.type = "button"; element.addEventListener("click", () => Promise.resolve().then(action).catch(showError)); return element; };
    const place = (address) => address ? [address.street_address, address.barangay, address.municipality_city, address.province].filter(Boolean).join(", ") : "Not set";
    function showError(error) { banner.textContent = error.message || "Could not reach the server."; banner.hidden = false; }
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    const views = ["deliveries", "trips", "vehicles", "messages", "notifications", "profile"];
    function showView() {
        const hash = location.hash.slice(1);
        const view = views.includes(hash) ? hash : "deliveries";
        banner.hidden = true;
        document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== view; });
        document.querySelectorAll("[data-view]").forEach((link) => link.classList.toggle("active", link.dataset.view === view));
        if (view === "deliveries") Promise.all([loadVehicles(), loadDeliveries()]).catch(showError);
        if (view === "trips") loadTrips().catch(showError);
        if (view === "vehicles") loadVehicles().catch(showError);
        if (view === "messages") window.messaging.refresh();
    }
    function updateSelection() {
        document.getElementById("trip-selection").textContent = selected.size ? `${selected.size} order(s) selected: #${[...selected].join(", #")}` : "No orders selected.";
    }
    async function loadDeliveries() {
        const deliveries = await api(`${API}/deliveries/`);
        deliveryBox.replaceChildren();
        const open = new Set(deliveries.filter((item) => item.reservation_status === "reserved" && !item.trip_id).map((item) => item.order_id));
        [...selected].forEach((id) => { if (!open.has(id)) selected.delete(id); });
        updateSelection();
        if (!deliveries.length) deliveryBox.append(node("p", "No deliveries are assigned to your company yet."));
        deliveries.forEach((item) => {
            const card = node("article", undefined, "panel");
            const title = node("h2", `Order #${item.order_id} · ${item.quantity_kg ?? "?"} kg`);
            card.append(title, node("p", `Pick up: ${place(item.pickup_address)}`), node("p", `Drop off: ${place(item.destination_address)}`), node("p", `Delivery date: ${item.delivery_date || "Not set"} · ${item.trip_id ? `Trip #${item.trip_id}` : item.reservation_status}`));
            const actions = node("div", undefined, "buyer-actions");
            if (open.has(item.order_id)) {
                const pick = node("label", undefined, "pick");
                const box = document.createElement("input"); box.type = "checkbox"; box.checked = selected.has(item.order_id);
                box.addEventListener("change", () => { box.checked ? selected.add(item.order_id) : selected.delete(item.order_id); updateSelection(); });
                pick.append(box, document.createTextNode("Add to trip"));
                actions.append(pick);
            }
            if (item.buyer_id) actions.append(button("Message buyer", () => window.messaging.start(item.buyer_id)));
            if (item.farmer_id) actions.append(button("Message farmer", () => window.messaging.start(item.farmer_id)));
            card.append(actions); deliveryBox.append(card);
        });
    }
    async function loadTrips() {
        const trips = await api(`${API}/trips/`);
        tripBox.replaceChildren();
        if (!trips.length) tripBox.append(node("p", "No trips yet. Plan one from Deliveries."));
        trips.forEach((trip) => {
            const card = node("article", undefined, "panel");
            const vehicle = vehicles.find((item) => item.vehicle_id === trip.vehicle_id);
            card.append(node("h2", `Trip #${trip.trip_id}`), node("span", TRIP_STATUS[trip.trip_status] || "Unknown", trip.trip_status === 3 ? "status-pill done" : "status-pill"));
            card.append(node("p", `Vehicle: ${vehicle ? `${vehicle.truck_model} (${vehicle.plate_number})` : `#${trip.vehicle_id}`} · load ${trip.weight_utilization_pct ?? "?"}%`));
            card.append(node("p", `Drop-off order: #${trip.order_ids.join(" → #")}${trip.eta ? ` · ETA ${new Date(trip.eta).toLocaleString()}` : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            const move = (status, label, question) => actions.append(button(label, async () => {
                if (!confirm(question)) return;
                await api(`${API}/trips/${trip.trip_id}/`, {method: "PATCH", body: JSON.stringify({trip_status: status})});
                await loadTrips();
            }));
            if (trip.trip_status === 1) move(2, "Start trip", "Mark this trip as in transit?");
            if (trip.trip_status === 2) move(3, "Complete trip", "Mark this trip completed? Its orders become delivered.");
            card.append(actions); tripBox.append(card);
        });
    }
    async function loadVehicles() {
        vehicles = await api(`${API}/vehicles/`);
        vehicleBox.replaceChildren();
        const select = tripForm.elements.vehicle_id; select.replaceChildren();
        if (!vehicles.length) vehicleBox.append(node("p", "No vehicles yet."));
        vehicles.forEach((vehicle) => {
            const option = node("option", `${vehicle.truck_model} (${vehicle.plate_number}) · ${vehicle.max_weight_capacity_kg} kg`); option.value = vehicle.vehicle_id; select.append(option);
            const card = node("article", undefined, "panel");
            card.append(node("h2", vehicle.truck_model), node("p", `Plate ${vehicle.plate_number}`), node("p", `${vehicle.max_weight_capacity_kg} kg · ${vehicle.max_volume_capacity_m3} m³ · ${bodyTypes[vehicle.body_type] || "Other"}${vehicle.is_refrigerated ? " · Refrigerated" : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Remove", async () => {
                if (!confirm(`Remove ${vehicle.plate_number}? Vehicles on an active trip cannot be removed.`)) return;
                await api(`${API}/vehicles/${vehicle.vehicle_id}/`, {method: "DELETE"});
                await loadVehicles();
            }));
            card.append(actions); vehicleBox.append(card);
        });
    }
    tripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = tripForm.querySelector("[data-result]");
        if (!tripForm.reportValidity()) return;
        if (!selected.size) { result.textContent = "Select at least one reserved order."; return; }
        const payload = {vehicle_id: Number(tripForm.elements.vehicle_id.value), order_ids: [...selected]};
        if (tripForm.elements.eta.value) payload.eta = new Date(tripForm.elements.eta.value).toISOString();
        const submit = tripForm.querySelector("button:not([type])"); submit.disabled = true;
        try {
            const trip = await api(`${API}/trips/`, {method: "POST", body: JSON.stringify(payload)});
            selected.clear(); tripForm.reset(); result.textContent = `Trip #${trip.trip_id} planned.`;
            await loadDeliveries();
        } catch (error) { result.textContent = error.message; }
        finally { submit.disabled = false; }
    });
    vehicleForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = vehicleForm.querySelector("[data-result]");
        if (!vehicleForm.reportValidity()) return;
        const payload = Object.fromEntries(["truck_model", "plate_number", "max_weight_capacity_kg", "max_volume_capacity_m3"].map((name) => [name, vehicleForm.elements[name].value.trim()]));
        payload.body_type = Number(vehicleForm.elements.body_type.value);
        payload.is_refrigerated = vehicleForm.elements.is_refrigerated.checked ? 1 : 0;
        try {
            await api(`${API}/vehicles/`, {method: "POST", body: JSON.stringify(payload)});
            vehicleForm.reset(); result.textContent = "Vehicle added.";
            await loadVehicles();
        } catch (error) { result.textContent = error.message; }
    });
    function renderProfile() {
        const details = document.getElementById("profile-details"); details.replaceChildren();
        const company = profile.organization || {};
        [["Name", [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ")], ["Username", profile.username], ["Phone", profile.phone_number], ["Company", company.business_name], ["Company phone", company.contact_phone], ["Company email", company.contact_email]].forEach(([label, value]) => { details.append(node("dt", label), node("dd", value || "Not set")); });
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
            location.href = LOGIN;
        });
    });
    window.addEventListener("hashchange", showView);
    async function init() {
        if (!portal.hasSession()) { location.href = LOGIN; return; }
        profile = await api(`${API}/me/`);
        renderProfile(); showView();
    }
    init().catch(showError);
})();
