(() => {
    "use strict";
    // A Vehicle's model is optional (mobile registration may leave it out).
    const vehicleName = (vehicle) => (vehicle.truck_model ? `${vehicle.truck_model} (${vehicle.plate_number})` : vehicle.plate_number);
    const API = portal.API;
    const LOGIN = document.body.dataset.login;
    const TRIP_STATUS = {1: "Planned", 2: "In transit", 3: "Completed"};
    const bodyTypes = JSON.parse(document.getElementById("body-types").textContent || "{}");
    const banner = document.getElementById("banner");
    const deliveryBox = document.getElementById("deliveries");
    const tripBox = document.getElementById("trips");
    const vehicleBox = document.getElementById("vehicles");
    const driverBox = document.getElementById("drivers");
    const driverForm = document.getElementById("driver-form");
    const tripForm = document.getElementById("trip-form");
    const vehicleForm = document.getElementById("vehicle-form");
    const profileForm = document.getElementById("profile-form");
    const selected = new Set();
    const openBox = document.getElementById("open-deliveries");
    const chosenBox = document.getElementById("chosen-deliveries");
    const v3TripForm = document.getElementById("v3-trip-form");
    const v3Selected = new Set();
    const ORDER_STATUS = {accepted: "Accepted · waiting for pickup", picked_up: "Picked up", arrived: "Arrived", completed: "Completed"};
    const roadDistance = (item) => window.ordersV3.roadDistance(item) || "Road distance unknown";
    const area = (item) => (item && [item.barangay, item.municipality_city, item.province].filter(Boolean).join(", ")) || "Not set";
    let profile, vehicles = [], drivers = [];
    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    const button = (label, action) => { const element = node("button", label, "secondary small"); element.type = "button"; element.addEventListener("click", () => Promise.resolve().then(action).catch(showError)); return element; };
    const place = (address) => address ? [address.street_address, address.barangay, address.municipality_city, address.province].filter(Boolean).join(", ") : "Not set";
    function showError(error) { banner.textContent = error.message || "Could not reach the server."; banner.hidden = false; }
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    const views = ["open", "chosen", "deliveries", "trips", "vehicles", "drivers", "messages", "notifications", "profile"];
    function showView() {
        const hash = location.hash.slice(1);
        const view = views.includes(hash) ? hash : "open";
        banner.hidden = true;
        document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== view; });
        document.querySelectorAll("[data-view]").forEach((link) => link.classList.toggle("active", link.dataset.view === view));
        if (view === "deliveries") Promise.all([loadVehicles(), loadDrivers(), loadDeliveries()]).catch(showError);
        if (view === "open") loadOpen().catch(showError);
        if (view === "chosen") Promise.all([loadVehicles(), loadDrivers(), loadChosen()]).catch(showError);
        if (view === "trips") loadTrips().catch(showError);
        if (view === "drivers") loadDrivers().catch(showError);
        if (view === "vehicles") loadVehicles().catch(showError);
        if (view === "messages") window.messaging.refresh();
        if (view === "profile") loadMoney().catch(showError);
    }
    const peso = (value) => `₱${Number(value || 0).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
    // Delivery Fee Payouts and Strikes, shown on the profile.
    async function loadMoney() {
        const [money, strikes] = await Promise.all([api(`${API}/payouts/`), api(`${API}/strikes/`)]);
        const totals = document.getElementById("mover-payout-totals"); totals.replaceChildren();
        [[money.paid_out_total, "Paid out"], [money.upcoming_total, "On the way"]].forEach(([value, label]) => {
            const box = node("div"); box.append(node("strong", peso(value)), node("span", label)); totals.append(box);
        });
        const payoutBox = document.getElementById("mover-payout-list"); payoutBox.replaceChildren();
        if (!money.payouts.length) payoutBox.append(node("p", "No Payouts yet.", "muted"));
        else {
            const table = node("table", undefined, "money-table");
            const head = node("tr"); ["Order", "Amount", "Status", "Date"].forEach((label) => head.append(node("th", label))); table.append(head);
            money.payouts.slice(0, 20).forEach((payout) => {
                const row = node("tr");
                [`#${payout.order_id}`, peso(payout.amount), payout.status_label, new Date(payout.completed_at || payout.created_at).toLocaleDateString()].forEach((value) => row.append(node("td", value)));
                table.append(row);
            });
            payoutBox.append(table);
        }
        const strikeBox = document.getElementById("strike-list"); strikeBox.replaceChildren();
        strikeBox.append(node("p", strikes.count ? `${strikes.count} Strike${strikes.count === 1 ? "" : "s"}.` : "No Strikes. Keep it up.", strikes.count ? "order-problem" : "muted"));
        if (strikes.count) {
            const items = node("ul");
            strikes.strikes.forEach((strike) => items.append(node("li", `${new Date(strike.created_at).toLocaleDateString()} · ${strike.order_id ? `Order #${strike.order_id} · ` : ""}${strike.reason_label}${strike.note ? ` · ${strike.note}` : ""}`)));
            strikeBox.append(items);
        }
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
    async function loadOpen() {
        const items = await api(`${API}/open-deliveries/`);
        openBox.replaceChildren();
        if (!items.length) openBox.append(node("p", "No open deliveries right now."));
        items.forEach((item) => {
            const card = node("article", undefined, "panel");
            card.append(node("h2", `Order #${item.order_id} · ${item.crop_name} · ${item.weight_kg} kg`));
            card.append(node("p", `From: ${area(item.pickup_area)}`), node("p", `To: ${area(item.dropoff_area)}`));
            card.append(node("p", `Pickup date: ${item.pickup_date || "Not set"} · ${roadDistance(item)} · Delivery Fee ₱${item.delivery_fee ?? "?"}`));
            // The Buyer pays on arrival, so the Mover sees their record first (ticket 48).
            if (item.buyer_record) card.append(node("p", `Buyer's record: ${window.ordersV3.buyerRecord(item.buyer_record)}`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Choose this delivery", async () => {
                if (!confirm(`Choose Order #${item.order_id}? You commit to delivering it on its pickup date.`)) return;
                try {
                    await api(`${API}/open-deliveries/${item.order_id}/choose/`, {method: "POST"});
                    location.hash = "#chosen";
                } catch (error) { showError(error); await loadOpen(); }
            }));
            card.append(actions); openBox.append(card);
        });
    }
    function updateV3Selection() {
        document.getElementById("v3-trip-selection").textContent = v3Selected.size ? `${v3Selected.size} deliver${v3Selected.size === 1 ? "y" : "ies"} selected: #${[...v3Selected].join(", #")}` : "No deliveries selected.";
    }
    async function arrived(item) {
        const input = document.createElement("input");
        input.type = "file"; input.accept = "image/jpeg,image/png,image/webp"; input.capture = "environment";
        const file = await new Promise((resolve) => { input.addEventListener("change", () => resolve(input.files[0])); input.click(); });
        if (!file) return;
        if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw new Error("Choose a JPG, PNG or WebP photo.");
        const slot = await api(`${API}/v3/deliveries/${item.order_id}/photo-slot/`, {method: "POST", body: JSON.stringify({content_type: file.type, size: file.size})});
        const sent = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: file});
        if (!sent.ok) throw new Error("The photo could not be uploaded. Try again.");
        await api(`${API}/v3/deliveries/${item.order_id}/arrived/`, {method: "POST", body: JSON.stringify({photo: slot.upload_token})});
        await loadChosen();
    }
    async function loadChosen() {
        const items = await api(`${API}/v3/deliveries/`);
        chosenBox.replaceChildren();
        const ready = new Set(items.filter((item) => item.status === "accepted" && !item.trip_id).map((item) => item.order_id));
        [...v3Selected].forEach((id) => { if (!ready.has(id)) v3Selected.delete(id); });
        updateV3Selection();
        if (!items.length) chosenBox.append(node("p", "You haven't chosen any deliveries yet. See Open deliveries."));
        items.forEach((item) => {
            const card = node("article", undefined, "panel");
            card.append(node("h2", `Order #${item.order_id} · ${item.crop_name} · ${item.weight_kg} kg`), node("span", ORDER_STATUS[item.status] || item.status, item.status === "arrived" || item.status === "completed" ? "status-pill done" : "status-pill"));
            card.append(node("p", `Pick up: ${place(item.pickup_address)}`), node("p", `Drop off: ${place(item.dropoff_address)}`));
            card.append(node("p", `Pickup date: ${item.pickup_date || "Not set"} · ${roadDistance(item)} · Delivery Fee ₱${item.delivery_fee ?? "?"}${item.trip_id ? ` · Trip #${item.trip_id}` : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            if (ready.has(item.order_id)) {
                const pick = node("label", undefined, "pick");
                const box = document.createElement("input"); box.type = "checkbox"; box.checked = v3Selected.has(item.order_id);
                box.addEventListener("change", () => { box.checked ? v3Selected.add(item.order_id) : v3Selected.delete(item.order_id); updateV3Selection(); });
                pick.append(box, document.createTextNode("Add to trip"));
                actions.append(pick);
            }
            if (item.status === "accepted" && item.trip_id) actions.append(button("Picked up", async () => {
                if (!confirm(`Mark Order #${item.order_id} picked up at the farm?`)) return;
                await api(`${API}/v3/deliveries/${item.order_id}/picked-up/`, {method: "POST"});
                await loadChosen();
            }));
            if (item.status === "picked_up") actions.append(button("Arrived (take photo)", () => arrived(item)));
            if (item.status === "accepted") actions.append(button("Give back", async () => {
                const late = item.pickup_date && Date.now() >= new Date(`${item.pickup_date}T00:00:00`).getTime() - 24 * 3600 * 1000;
                if (!confirm(`Give Order #${item.order_id} back so another Mover can choose it?${late ? " It is less than 24 hours before the Pickup Date, so this records a Strike against you." : ""}`)) return;
                const result = await api(`${API}/v3/deliveries/${item.order_id}/release/`, {method: "POST"});
                if (result.strike) showError(new Error(`Order #${item.order_id} was given back and a Strike was recorded.`));
                await loadChosen();
            }));
            if (item.status === "arrived" || item.status === "completed") actions.append(button("View photo", async () => {
                const photo = await api(`${API}/v3/deliveries/${item.order_id}/photo/`);
                window.open(photo.url, "_blank", "noopener");
            }));
            const about = {order_id: item.order_id, crop_name: item.crop_name};
            actions.append(button("Message buyer", () => window.messaging.start(item.buyer_id, about)));
            actions.append(button("Message farmer", () => window.messaging.start(item.farmer_id, about)));
            card.append(actions); chosenBox.append(card);
        });
    }
    async function loadTrips() {
        // Vehicles too, so each Trip names its Vehicle by plate.
        const [trips] = await Promise.all([api(`${API}/trips/`), loadVehicles()]);
        tripBox.replaceChildren();
        if (!trips.length) tripBox.append(node("p", "No trips yet. Plan one from Deliveries."));
        trips.forEach((trip) => {
            const card = node("article", undefined, "panel");
            const vehicle = vehicles.find((item) => item.vehicle_id === trip.vehicle_id);
            card.append(node("h2", `Trip #${trip.trip_id}`), node("span", TRIP_STATUS[trip.trip_status] || "Unknown", trip.trip_status === 3 ? "status-pill done" : "status-pill"));
            card.append(node("p", `Driver: ${trip.driver_name || "Not recorded"} · Vehicle: ${vehicle ? vehicleName(vehicle) : `#${trip.vehicle_id}`} · load ${trip.weight_utilization_pct ?? "?"}%`));
            card.append(node("p", `Drop-off order: #${trip.order_ids.join(" → #")}${trip.eta ? ` · ETA ${new Date(trip.eta).toLocaleString()}` : ""}`));
            if (trip.route_attribution) card.append(node("p", `Road distances ${trip.route_attribution}`, "muted order-attribution"));
            const actions = node("div", undefined, "buyer-actions");
            const move = (status, label, question) => actions.append(button(label, async () => {
                if (!confirm(question)) return;
                await api(`${API}/trips/${trip.trip_id}/`, {method: "PATCH", body: JSON.stringify({trip_status: status})});
                await loadTrips();
            }));
            if (trip.flow === "v3") card.append(node("p", "This trip moves on its own as each delivery is picked up and arrives.", "muted"));
            else if (trip.trip_status === 1) move(2, "Start trip", "Mark this trip as in transit?");
            else if (trip.trip_status === 2) move(3, "Complete trip", "Mark this trip completed? Its orders become delivered.");
            card.append(actions); tripBox.append(card);
        });
    }
    async function loadVehicles() {
        vehicles = await api(`${API}/vehicles/`);
        vehicleBox.replaceChildren();
        const select = tripForm.elements.vehicle_id; select.replaceChildren();
        const v3Select = v3TripForm.elements.vehicle_id; v3Select.replaceChildren();
        if (!vehicles.length) vehicleBox.append(node("p", "No vehicles yet."));
        vehicles.forEach((vehicle) => {
            const option = node("option", `${vehicleName(vehicle)} · ${vehicle.max_weight_capacity_kg} kg`); option.value = vehicle.vehicle_id; select.append(option); v3Select.append(option.cloneNode(true));
            const card = node("article", undefined, "panel");
            card.append(node("h2", vehicle.truck_model || vehicle.plate_number), node("p", `Plate ${vehicle.plate_number}`), node("p", `${vehicle.max_weight_capacity_kg} kg · ${vehicle.max_volume_capacity_m3} m³ · ${bodyTypes[vehicle.body_type] || "Other"}${vehicle.is_refrigerated ? " · Refrigerated" : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Remove", async () => {
                if (!confirm(`Remove ${vehicle.plate_number}? Vehicles on an active trip cannot be removed.`)) return;
                await api(`${API}/vehicles/${vehicle.vehicle_id}/`, {method: "DELETE"});
                await loadVehicles();
            }));
            card.append(actions); vehicleBox.append(card);
        });
    }
    async function loadDrivers() {
        drivers = await api(`${API}/drivers/`);
        driverBox.replaceChildren();
        const select = tripForm.elements.driver_id; select.replaceChildren();
        const v3Select = v3TripForm.elements.driver_id; v3Select.replaceChildren();
        if (!drivers.length) driverBox.append(node("p", "No Drivers yet. Add one to plan trips."));
        drivers.forEach((driver) => {
            const option = node("option", `${driver.full_name} · ${driver.licence_number}`); option.value = driver.driver_id; select.append(option); v3Select.append(option.cloneNode(true));
            const card = node("article", undefined, "panel");
            card.append(node("h2", driver.full_name), node("p", driver.phone_number), node("p", `Licence ${driver.licence_number}${driver.licence_expiry ? ` · expires ${driver.licence_expiry}` : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Remove", async () => {
                if (!confirm(`Remove ${driver.full_name}? Drivers on an active trip cannot be removed.`)) return;
                await api(`${API}/drivers/${driver.driver_id}/`, {method: "DELETE"});
                await loadDrivers();
            }));
            card.append(actions); driverBox.append(card);
        });
    }
    driverForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = driverForm.querySelector("[data-result]");
        if (!driverForm.reportValidity()) return;
        const payload = Object.fromEntries(["full_name", "phone_number", "licence_number"].map((name) => [name, driverForm.elements[name].value.trim()]));
        if (driverForm.elements.licence_expiry.value) payload.licence_expiry = driverForm.elements.licence_expiry.value;
        try {
            await api(`${API}/drivers/`, {method: "POST", body: JSON.stringify(payload)});
            driverForm.reset(); result.textContent = "Driver added.";
            await loadDrivers();
        } catch (error) { result.textContent = error.message; }
    });
    tripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = tripForm.querySelector("[data-result]");
        if (!tripForm.reportValidity()) return;
        if (!selected.size) { result.textContent = "Select at least one reserved order."; return; }
        const payload = {driver_id: Number(tripForm.elements.driver_id.value), vehicle_id: Number(tripForm.elements.vehicle_id.value), order_ids: [...selected]};
        if (tripForm.elements.eta.value) payload.eta = new Date(tripForm.elements.eta.value).toISOString();
        const submit = tripForm.querySelector("button:not([type])"); submit.disabled = true;
        try {
            const trip = await api(`${API}/trips/`, {method: "POST", body: JSON.stringify(payload)});
            selected.clear(); tripForm.reset(); result.textContent = `Trip #${trip.trip_id} planned.`;
            await loadDeliveries();
        } catch (error) { result.textContent = error.message; }
        finally { submit.disabled = false; }
    });
    v3TripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = v3TripForm.querySelector("[data-result]");
        if (!v3TripForm.reportValidity()) return;
        if (!v3Selected.size) { result.textContent = "Select at least one delivery to put on the trip."; return; }
        const payload = {driver_id: Number(v3TripForm.elements.driver_id.value), vehicle_id: Number(v3TripForm.elements.vehicle_id.value), order_ids: [...v3Selected]};
        if (v3TripForm.elements.eta.value) payload.eta = new Date(v3TripForm.elements.eta.value).toISOString();
        const submit = v3TripForm.querySelector("button:not([type])"); submit.disabled = true;
        try {
            const trip = await api(`${API}/v3/trips/`, {method: "POST", body: JSON.stringify(payload)});
            v3Selected.clear(); v3TripForm.reset(); result.textContent = `Trip #${trip.trip_id} planned.`;
            await loadChosen();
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
        [["Name", [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ")], ["Username", profile.username], ["Phone", profile.phone_number], ["Company", company.mover_name], ["Company phone", company.contact_phone], ["Company email", company.contact_email]].forEach(([label, value]) => { details.append(node("dt", label), node("dd", value || "Not set")); });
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
