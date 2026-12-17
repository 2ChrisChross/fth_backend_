// The Mover dashboard (UI refresh ticket 11). Home lists today's pickups and
// deliveries; Open Deliveries and the Mover's own Deliveries ("Mine") use the
// shared Orders list (look D), with #open/<order_id> and #orders/<order_id>
// opening one. Trips, Vehicles and Drivers keep their older look until
// ticket 12. See docs/ARCHITECTURE.md §14.
(() => {
    "use strict";
    // A Vehicle's model is optional (mobile registration may leave it out).
    const vehicleName = (vehicle) => (vehicle.truck_model ? `${vehicle.truck_model} (${vehicle.plate_number})` : vehicle.plate_number);
    const API = portal.API;
    const LOGIN = document.body.dataset.login;
    const TRIP_STATUS = {1: "Planned", 2: "In transit", 3: "Completed"};
    const DAY = 86400000;
    const orders = window.ordersV3;
    const format = window.fthFormat;
    const look = window.fthLook;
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
    const tripDialog = document.getElementById("v3-trip-dialog");
    const v3TripForm = document.getElementById("v3-trip-form");
    const tripChoices = document.getElementById("v3-trip-choices");
    const selected = new Set();
    const VIEWS = ["home", "open", "orders", "deliveries", "trips", "vehicles", "drivers", "messages", "notifications", "profile"];
    // Older links: My deliveries was #chosen before ticket 11.
    const ALIASES = {chosen: "orders"};
    let profile, vehicles = [], drivers = [], mine = [], tripBoxes = [], shownView = null, pendingNotice = null;

    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    const button = (label, action) => { const element = node("button", label, "secondary small"); element.type = "button"; element.addEventListener("click", () => Promise.resolve().then(action).catch(showError)); return element; };
    const place = (address) => address ? [address.street_address, address.barangay, address.municipality_city, address.province].filter(Boolean).join(", ") : "Not set";
    const crop = (item) => item.crop_name || "Crop";
    const peso = (value) => format.money(Number(value || 0));
    function showError(error) { banner.textContent = error.message || "Could not reach the server."; banner.hidden = false; }
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    const post = (url, body) => api(url, {method: "POST", ...(body ? {body: JSON.stringify(body)} : {})});

    // Today's calendar day in Manila, as the API writes Pickup Dates.
    const today = () => new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Manila"}).format(new Date());
    // Giving a Delivery back from 24 hours before its Pickup Date brings a
    // Strike. The server's days start at midnight UTC (ARCHITECTURE §20).
    const lateToGiveBack = (item) => Boolean(item.pickup_date) && Date.now() >= Date.parse(`${item.pickup_date}T00:00:00Z`) - DAY;
    // A link that opens an address in Maps: by its pin where it has one.
    function mapsLink(address) {
        const query = (address && address.gps_coordinates) || place(address);
        const link = node("a", place(address));
        link.href = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
        link.target = "_blank"; link.rel = "noopener";
        return link;
    }
    function telLink(number) {
        const link = node("a", format.phone(number));
        link.href = `tel:${String(number).replace(/[^\d+]/g, "")}`;
        return link;
    }

    // ---- Views: the hash names one; #orders/<id> and #open/<id> open a Delivery ----
    function route() {
        const [raw, id] = location.hash.slice(1).split("/");
        const name = ALIASES[raw] || raw;
        const view = VIEWS.includes(name) ? name : "home";
        return {view, orderId: ["orders", "open"].includes(view) && /^\d+$/.test(id || "") ? Number(id) : null};
    }
    function showView() {
        const {view, orderId} = route();
        shownView = view;
        banner.hidden = true;
        document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== view; });
        look.select(view);
        if (view === "home") loadHome().catch(showError);
        if (view === "open") loadOpen().then(() => openList.select(orderId)).catch(showError);
        if (view === "orders") Promise.all([loadVehicles(), loadDrivers(), loadMine()]).then(() => { mineList.select(orderId); sayPending(); }).catch(showError);
        if (view === "deliveries") Promise.all([loadVehicles(), loadDrivers(), loadDeliveries()]).catch(showError);
        if (view === "trips") loadTrips().catch(showError);
        if (view === "drivers") loadDrivers().catch(showError);
        if (view === "vehicles") loadVehicles().catch(showError);
        if (view === "messages") window.messaging.refresh();
        if (view === "profile") loadMoney().catch(showError);
    }
    window.addEventListener("hashchange", () => {
        // Opening or leaving a Delivery only moves the selection.
        const {view, orderId} = route();
        if (view === shownView && view === "orders") { mineList.select(orderId); return; }
        if (view === shownView && view === "open") { openList.select(orderId); return; }
        showView();
    });
    function sayPending() {
        if (!pendingNotice) return;
        mineList.notice(pendingNotice.orderId, pendingNotice.text, pendingNotice.tone);
        pendingNotice = null;
    }

    // ---- Home: today's pickups and deliveries ----
    function todayItem(item, lines) {
        const li = node("li");
        const link = node("a", undefined, "mover-today-item");
        link.href = `#orders/${item.order_id}`;
        const words = node("span", undefined, "mover-today-words");
        words.append(node("strong", `${crop(item)} · ${format.weight(item.weight_kg)}`), node("span", `#${item.order_id} · ${orders.view(item, "mover").route}`, "mover-today-sub"));
        lines.forEach(([text, tone]) => words.append(node("span", text, `fth-badge tone-${tone}`)));
        link.append(words, look.icon("chevron-right"));
        li.append(link);
        return li;
    }
    function fill(list, items, empty) {
        list.replaceChildren(...(items.length ? items : [node("li", empty, "mover-today-none")]));
    }
    async function loadHome() {
        const [items, open] = await Promise.all([api(`${API}/v3/deliveries/`), api(`${API}/open-deliveries/`)]);
        mine = items;
        const now = today();
        document.getElementById("home-date").textContent = new Intl.DateTimeFormat("en-US", {timeZone: "Asia/Manila", weekday: "long", month: "long", day: "numeric"}).format(new Date());
        const accepted = items.filter((item) => item.status === "accepted");
        const tripLine = (item) => (item.trip_id ? [`On Trip #${item.trip_id}`, "you"] : ["Put it on a Trip first", "wait"]);
        const pickups = accepted.filter((item) => item.pickup_date && item.pickup_date <= now).map((item) => todayItem(item, [
            ...(item.pickup_date < now ? [[`Late: Pickup Date was ${format.date(item.pickup_date)}`, "danger"]] : []),
            tripLine(item),
        ]));
        fill(document.getElementById("home-pickups"), pickups, "Nothing to pick up today.");
        const onRoad = items.filter((item) => item.status === "picked_up").map((item) => todayItem(item, [["Mark it arrived with a photo", "you"]]));
        fill(document.getElementById("home-deliveries"), onRoad, "Nothing on the road.");
        const coming = accepted.filter((item) => item.pickup_date > now).slice(0, 5).map((item) => todayItem(item, [[`Pickup ${format.date(item.pickup_date)}`, "ended"], tripLine(item)]));
        document.getElementById("home-coming-card").hidden = !coming.length;
        fill(document.getElementById("home-coming"), coming, "");
        const openBox = document.getElementById("home-open");
        const link = node("a", undefined, "fth-card mover-today-open");
        link.href = "#open";
        link.append(look.icon("inbox"), node("span", open.length ? `${open.length} Open Deliver${open.length === 1 ? "y" : "ies"} to choose from` : "No Open Deliveries right now"), look.icon("chevron-right"));
        openBox.replaceChildren(link);
    }

    // ---- Open Deliveries ----
    const openList = window.fthOrdersList.create(document.getElementById("open-list"), {
        role: "mover",
        noun: "deliveries",
        actions: (item) => ({choose: {label: "Choose this delivery", run: () => choose(item)}}),
        onError: (error) => openList.notice(openList.selected, error.message, "danger"),
        onSelect: (orderId) => { location.hash = orderId ? `open/${orderId}` : "open"; },
        extra: (item) => areas(item),
        empty: "No Open Deliveries right now. New ones appear when a Farmer accepts an Order.",
    });
    async function loadOpen() {
        const items = await api(`${API}/open-deliveries/`);
        openList.render(items.map((item) => ({...item, open: true})));
    }
    async function choose(item) {
        const yes = await look.confirm({
            title: `Choose Order #${item.order_id} (${crop(item)})?`,
            message: `You commit to collecting it at the Farm on its Pickup Date (${format.date(item.pickup_date) || "not set"}) and delivering it. Giving it back less than 24 hours before the Pickup Date records a Strike against you.`,
            confirmLabel: "Choose it", cancelLabel: "Not now", tone: "primary",
        });
        if (!yes) return;
        try {
            await post(`${API}/open-deliveries/${item.order_id}/choose/`);
        } catch (error) {
            await loadOpen().catch(() => {});
            throw error;
        }
        pendingNotice = {orderId: item.order_id, text: `You chose Order #${item.order_id}. Put it on a Trip before you collect it.`, tone: "done"};
        location.hash = `orders/${item.order_id}`;
    }
    // From and To for an Open Delivery (areas only until it is chosen).
    function areas(item) {
        const box = node("section", undefined, "mover-where");
        const list = node("dl", undefined, "fth-orders-facts");
        const area = (value) => (value && [value.barangay, value.municipality_city, value.province].filter(Boolean).join(", ")) || "Not set";
        list.append(node("dt", "From"), node("dd", area(item.pickup_area)), node("dt", "To"), node("dd", area(item.dropoff_area)));
        box.append(node("h3", "Where"), list, node("p", "The full addresses show once you choose it.", "fth-orders-sub"));
        return box;
    }

    // ---- Mine: the Mover's own Deliveries ----
    const GROUPS = [{key: "todo", label: "To do"}, {key: "road", label: "On the road"}, {key: "done", label: "Done"}];
    const groupOf = (view) => ({accepted: "todo", picked_up: "road"}[view.stage] || "done");
    const mineList = window.fthOrdersList.create(document.getElementById("mine-list"), {
        role: "mover",
        noun: "deliveries",
        groups: GROUPS,
        groupOf,
        actions: mineActions,
        onError: (error) => mineList.notice(mineList.selected, error.message, "danger"),
        onSelect: (orderId) => { location.hash = orderId ? `orders/${orderId}` : "orders"; },
        extra: (item) => where(item),
        empty: "You haven't chosen any Deliveries yet. Choose one under Open.",
    });
    async function loadMine() {
        mine = await api(`${API}/v3/deliveries/`);
        mineList.render(mine);
    }
    function mineActions(item) {
        const id = item.order_id;
        const base = `${API}/v3/deliveries/${id}`;
        const about = {order_id: id, crop_name: item.crop_name};
        return {
            add_to_trip: {label: "Add to trip", run: () => openTripDialog(id)},
            picked_up: {label: "Picked up", run: async () => {
                const yes = await look.confirm({
                    title: `Mark Order #${id} (${crop(item)}) picked up?`,
                    message: "Do this once the produce is on your Vehicle at the Farm. The Buyer and the Farmer are told.",
                    confirmLabel: "Picked up", cancelLabel: "Not yet", tone: "primary",
                });
                if (!yes) return;
                await post(`${base}/picked-up/`);
                await loadMine();
                mineList.notice(id, `Order #${id} is on the road. Mark it arrived with a photo at the Buyer's business.`, "done");
            }},
            arrived: {label: "Arrived (take photo)", run: async () => {
                const file = await orders.pickImage();
                if (!file) return;
                mineList.notice(id, "Sending the photo…", "wait");
                const token = await orders.uploadArrivalPhoto(api, `${base}/photo-slot/`, file);
                await post(`${base}/arrived/`, {photo: token});
                await loadMine();
                mineList.notice(id, `Order #${id} arrived. Your Delivery Fee is paid out once the Buyer pays.`, "done");
            }},
            give_back: {label: "Give back", run: async () => {
                const strike = lateToGiveBack(item)
                    ? " It is less than 24 hours before the Pickup Date, so this records a Strike against you."
                    : " No Strike: it is more than 24 hours before the Pickup Date.";
                const yes = await look.confirm({
                    title: `Give back Order #${id} (${crop(item)})?`,
                    message: `Another Mover can then choose it. It can't be undone.${strike}`,
                    confirmLabel: "Give back", cancelLabel: "Keep it", tone: "danger",
                });
                if (!yes) return;
                const result = await post(`${base}/release/`);
                await loadMine();
                mineList.notice(id, `Order #${id} was given back.${result && result.strike ? " A Strike was recorded." : ""}`, result && result.strike ? "danger" : "done");
            }},
            photo: {label: "View photo", run: async () => {
                const photo = await api(`${base}/photo/`);
                window.open(photo.url, "_blank", "noopener");
            }},
            message_buyer: {label: "Message Buyer", run: () => window.messaging.start(item.buyer_id, about)},
            message_farmer: {label: "Message Farmer", run: () => window.messaging.start(item.farmer_id, about)},
        };
    }
    // Where to collect and deliver, each opening in Maps, and the Trip.
    function where(item) {
        const box = node("section", undefined, "mover-where");
        const list = node("dl", undefined, "fth-orders-facts");
        const pickup = node("dd"); pickup.append(mapsLink(item.pickup_address));
        const dropoff = node("dd"); dropoff.append(mapsLink(item.dropoff_address));
        list.append(node("dt", "Pick up at"), pickup, node("dt", "Drop off at"), dropoff, node("dt", "Trip"),
            node("dd", item.trip_id ? `On Trip #${item.trip_id}` : "Not on a Trip yet"));
        box.append(node("h3", "Where"), list);
        return box;
    }

    // ---- The Trip dialog: only Deliveries that can go on a Trip ----
    function openTripDialog(orderId) {
        const ready = mine.filter((item) => item.status === "accepted" && !item.trip_id);
        const result = v3TripForm.querySelector("[data-result]");
        result.textContent = !drivers.length ? "Add a Driver under Drivers first." : !vehicles.length ? "Add a Vehicle under Vehicles first." : "";
        tripBoxes = ready.map((item) => {
            const label = node("label", undefined, "mover-trip-choice");
            const box = document.createElement("input");
            box.type = "checkbox"; box.name = "order_ids"; box.value = String(item.order_id);
            box.checked = item.order_id === orderId;
            label.append(box, node("span", `Order #${item.order_id} · ${crop(item)} · ${format.weight(item.weight_kg)} · Pickup ${format.date(item.pickup_date)}`));
            return {box, label};
        });
        tripChoices.replaceChildren(...tripBoxes.map((choice) => choice.label));
        tripDialog.showModal();
    }
    document.querySelectorAll("[data-close]").forEach((element) => element.addEventListener("click", () => element.closest("dialog").close()));
    v3TripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = v3TripForm.querySelector("[data-result]");
        const ids = tripBoxes.filter((choice) => choice.box.checked).map((choice) => Number(choice.box.value));
        if (!ids.length) { result.textContent = "Tick at least one Delivery to put on the Trip."; return; }
        if (!v3TripForm.reportValidity()) return;
        const payload = {driver_id: Number(v3TripForm.elements.driver_id.value), vehicle_id: Number(v3TripForm.elements.vehicle_id.value), order_ids: ids};
        if (v3TripForm.elements.eta.value) payload.eta = new Date(v3TripForm.elements.eta.value).toISOString();
        const submit = v3TripForm.querySelector("button:not([type])"); submit.disabled = true;
        try {
            const trip = await post(`${API}/v3/trips/`, payload);
            tripDialog.close(); v3TripForm.reset(); result.textContent = "";
            await loadMine();
            mineList.notice(mineList.selected, `Trip #${trip.trip_id} planned. Mark each Delivery picked up when you collect it.`, "done");
        } catch (error) { result.textContent = error.message; }
        finally { submit.disabled = false; }
    });

    // ---- Older (v1/v2) deliveries: the tab shows only when there are some ----
    async function findOldDeliveries() {
        const items = await api(`${API}/deliveries/`);
        if (items.length) document.body.dataset.legacy = "shown";
    }
    function updateSelection() {
        document.getElementById("trip-selection").textContent = selected.size ? `${selected.size} selected: #${[...selected].join(", #")}` : "No deliveries selected.";
    }
    async function loadDeliveries() {
        const deliveries = await api(`${API}/deliveries/`);
        deliveryBox.replaceChildren();
        const open = new Set(deliveries.filter((item) => item.reservation_status === "reserved" && !item.trip_id).map((item) => item.order_id));
        [...selected].forEach((id) => { if (!open.has(id)) selected.delete(id); });
        updateSelection();
        if (!deliveries.length) deliveryBox.append(node("p", "No older deliveries."));
        deliveries.forEach((item) => {
            const card = node("article", undefined, "panel");
            card.append(node("h2", `Order #${item.order_id} · ${format.weight(item.quantity_kg) || "?"}`));
            card.append(node("p", `Pick up: ${place(item.pickup_address)}`), node("p", `Drop off: ${place(item.destination_address)}`), node("p", `Date: ${format.date(item.delivery_date) || "Not set"} · ${item.trip_id ? `Trip #${item.trip_id}` : item.reservation_status === "reserved" ? "Reserved" : item.reservation_status}`));
            const actions = node("div", undefined, "buyer-actions");
            if (open.has(item.order_id)) {
                const pick = node("label", undefined, "pick");
                const box = document.createElement("input"); box.type = "checkbox"; box.checked = selected.has(item.order_id);
                box.addEventListener("change", () => { box.checked ? selected.add(item.order_id) : selected.delete(item.order_id); updateSelection(); });
                pick.append(box, document.createTextNode("Add to trip"));
                actions.append(pick);
            }
            if (item.buyer_id) actions.append(button("Message Buyer", () => window.messaging.start(item.buyer_id)));
            if (item.farmer_id) actions.append(button("Message Farmer", () => window.messaging.start(item.farmer_id)));
            card.append(actions); deliveryBox.append(card);
        });
    }
    tripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = tripForm.querySelector("[data-result]");
        if (!tripForm.reportValidity()) return;
        if (!selected.size) { result.textContent = "Select at least one reserved delivery."; return; }
        const payload = {driver_id: Number(tripForm.elements.driver_id.value), vehicle_id: Number(tripForm.elements.vehicle_id.value), order_ids: [...selected]};
        if (tripForm.elements.eta.value) payload.eta = new Date(tripForm.elements.eta.value).toISOString();
        const submit = tripForm.querySelector("button:not([type])"); submit.disabled = true;
        try {
            const trip = await post(`${API}/trips/`, payload);
            selected.clear(); tripForm.reset(); result.textContent = `Trip #${trip.trip_id} planned.`;
            await loadDeliveries();
        } catch (error) { result.textContent = error.message; }
        finally { submit.disabled = false; }
    });

    // ---- Trips, Vehicles and Drivers (restyled in ticket 12) ----
    async function loadTrips() {
        // Vehicles too, so each Trip names its Vehicle by plate.
        const [trips] = await Promise.all([api(`${API}/trips/`), loadVehicles()]);
        tripBox.replaceChildren();
        if (!trips.length) tripBox.append(node("p", "No trips yet. Put Deliveries on a Trip from Mine."));
        trips.forEach((trip) => {
            const card = node("article", undefined, "panel");
            const vehicle = vehicles.find((item) => item.vehicle_id === trip.vehicle_id);
            card.append(node("h2", `Trip #${trip.trip_id}`), node("span", TRIP_STATUS[trip.trip_status] || "Unknown", trip.trip_status === 3 ? "status-pill done" : "status-pill"));
            card.append(node("p", `Driver: ${trip.driver_name || "Not recorded"} · Vehicle: ${vehicle ? vehicleName(vehicle) : `#${trip.vehicle_id}`} · load ${trip.weight_utilization_pct ?? "?"}%`));
            card.append(node("p", `Drop-off order: #${trip.order_ids.join(" → #")}${trip.eta ? ` · ETA ${format.dateTime(trip.eta)}` : ""}`));
            if (trip.route_attribution) card.append(node("p", `Road distances ${trip.route_attribution}`, "muted order-attribution"));
            const actions = node("div", undefined, "buyer-actions");
            const move = (status, label, title, message) => actions.append(button(label, async () => {
                if (!await look.confirm({title, message, confirmLabel: label, cancelLabel: "Not yet", tone: "primary"})) return;
                await api(`${API}/trips/${trip.trip_id}/`, {method: "PATCH", body: JSON.stringify({trip_status: status})});
                await loadTrips();
            }));
            if (trip.flow === "v3") card.append(node("p", "This trip moves on its own as each delivery is picked up and arrives.", "muted"));
            else if (trip.trip_status === 1) move(2, "Start trip", `Start Trip #${trip.trip_id}?`, "It is marked in transit.");
            else if (trip.trip_status === 2) move(3, "Complete trip", `Complete Trip #${trip.trip_id}?`, "Its orders are marked delivered.");
            card.append(actions); tripBox.append(card);
        });
    }
    // Both trip forms pick from the same Drivers and Vehicles.
    const tripSelects = (name) => [tripForm.elements[name], v3TripForm.elements[name]];
    async function loadVehicles() {
        vehicles = await api(`${API}/vehicles/`);
        vehicleBox.replaceChildren();
        tripSelects("vehicle_id").forEach((select) => select.replaceChildren());
        if (!vehicles.length) vehicleBox.append(node("p", "No vehicles yet."));
        vehicles.forEach((vehicle) => {
            tripSelects("vehicle_id").forEach((select) => { const option = node("option", `${vehicleName(vehicle)} · ${format.weight(vehicle.max_weight_capacity_kg)}`); option.value = vehicle.vehicle_id; select.append(option); });
            const card = node("article", undefined, "panel");
            card.append(node("h2", vehicle.truck_model || vehicle.plate_number), node("p", `Plate ${vehicle.plate_number}`), node("p", `${vehicle.max_weight_capacity_kg} kg · ${vehicle.max_volume_capacity_m3} m³ · ${bodyTypes[vehicle.body_type] || "Other"}${vehicle.is_refrigerated ? " · Refrigerated" : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Remove", async () => {
                if (!await look.confirm({title: `Remove Vehicle ${vehicle.plate_number}?`, message: "It is taken off your list. A Vehicle on an active Trip can't be removed.", confirmLabel: "Remove", cancelLabel: "Keep it", tone: "danger"})) return;
                await api(`${API}/vehicles/${vehicle.vehicle_id}/`, {method: "DELETE"});
                await loadVehicles();
            }));
            card.append(actions); vehicleBox.append(card);
        });
    }
    async function loadDrivers() {
        drivers = await api(`${API}/drivers/`);
        driverBox.replaceChildren();
        tripSelects("driver_id").forEach((select) => select.replaceChildren());
        if (!drivers.length) driverBox.append(node("p", "No Drivers yet. Add one to plan trips."));
        drivers.forEach((driver) => {
            tripSelects("driver_id").forEach((select) => { const option = node("option", driver.full_name); option.value = driver.driver_id; select.append(option); });
            const card = node("article", undefined, "panel");
            const phone = node("p"); phone.append(telLink(driver.phone_number));
            card.append(node("h2", driver.full_name), phone, node("p", `Licence ${driver.licence_number}${driver.licence_expiry ? ` · expires ${format.date(driver.licence_expiry)}` : ""}`));
            const actions = node("div", undefined, "buyer-actions");
            actions.append(button("Remove", async () => {
                if (!await look.confirm({title: `Remove Driver ${driver.full_name}?`, message: "They are taken off your list. A Driver on an active Trip can't be removed.", confirmLabel: "Remove", cancelLabel: "Keep them", tone: "danger"})) return;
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
            await post(`${API}/drivers/`, payload);
            driverForm.reset(); result.textContent = "Driver added.";
            await loadDrivers();
        } catch (error) { result.textContent = error.message; }
    });
    vehicleForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = vehicleForm.querySelector("[data-result]");
        if (!vehicleForm.reportValidity()) return;
        const payload = Object.fromEntries(["truck_model", "plate_number", "max_weight_capacity_kg", "max_volume_capacity_m3"].map((name) => [name, vehicleForm.elements[name].value.trim()]));
        payload.body_type = Number(vehicleForm.elements.body_type.value);
        payload.is_refrigerated = vehicleForm.elements.is_refrigerated.checked ? 1 : 0;
        try {
            await post(`${API}/vehicles/`, payload);
            vehicleForm.reset(); result.textContent = "Vehicle added.";
            await loadVehicles();
        } catch (error) { result.textContent = error.message; }
    });

    // ---- Profile: details, Delivery Fee Payouts and Strikes ----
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
                [`#${payout.order_id}`, peso(payout.amount), payout.status_label, format.date(payout.completed_at || payout.created_at)].forEach((value) => row.append(node("td", value)));
                table.append(row);
            });
            payoutBox.append(table);
        }
        const strikeBox = document.getElementById("strike-list"); strikeBox.replaceChildren();
        strikeBox.append(node("p", strikes.count ? `${strikes.count} Strike${strikes.count === 1 ? "" : "s"}.` : "No Strikes. Keep it up.", strikes.count ? "order-problem" : "muted"));
        if (strikes.count) {
            const items = node("ul");
            strikes.strikes.forEach((strike) => items.append(node("li", `${format.date(strike.created_at)} · ${strike.order_id ? `Order #${strike.order_id} · ` : ""}${strike.reason_label}${strike.note ? ` · ${strike.note}` : ""}`)));
            strikeBox.append(items);
        }
    }
    function renderProfile() {
        const details = document.getElementById("profile-details"); details.replaceChildren();
        const company = profile.organization || {};
        [["Name", [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ")], ["Username", profile.username], ["Phone", format.phone(profile.phone_number)], ["Company", company.mover_name], ["Company phone", format.phone(company.contact_phone)], ["Company email", company.contact_email]].forEach(([label, value]) => { details.append(node("dt", label), node("dd", value || "Not set")); });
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

    async function init() {
        if (!portal.hasSession()) { location.href = LOGIN; return; }
        profile = await api(`${API}/me/`);
        renderProfile(); showView();
        findOldDeliveries().catch(() => { /* the tab stays hidden */ });
    }
    init().catch(showError);
})();
