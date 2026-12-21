// The Mover dashboard (UI refresh ticket 11). Home lists today's pickups and
// deliveries; Open Deliveries and the Mover's own Deliveries ("Mine") use the
// shared Orders list (look D), with #open/<order_id> and #orders/<order_id>
// opening one. Trips read as run sheets; Vehicles and Drivers are lists with
// add forms (ticket 12; their words come from fleet.js). See
// docs/ARCHITECTURE.md §14.
(() => {
    "use strict";
    const API = portal.API;
    const LOGIN = document.body.dataset.login;
    const DAY = 86400000;
    const orders = window.ordersV3;
    const format = window.fthFormat;
    const look = window.fthLook;
    const fleet = window.moverFleet;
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
    let profile, vehicles = [], drivers = [], trips = [], mine = [], tripBoxes = [], shownView = null, pendingNotice = null;

    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    // A button that is disabled while its action works, so a double tap
    // sends once.
    function button(label, action, {kind = "", icon = "", onError = showError} = {}) {
        const element = node("button", undefined, `fth-btn${kind ? ` is-${kind}` : ""}`);
        element.type = "button";
        if (icon) element.append(look.icon(icon));
        element.append(node("span", label));
        element.addEventListener("click", async () => {
            if (element.disabled) return;
            element.disabled = true;
            try { await action(); } catch (error) { onError(error); } finally { element.disabled = false; }
        });
        return element;
    }
    // A closable result or error, next to what was done.
    function notice(text, tone, title = "") {
        const box = node("div", undefined, `mover-notice tone-${tone}`);
        box.setAttribute("role", tone === "danger" ? "alert" : "status");
        const close = node("button", undefined, "fth-close mover-notice-close");
        close.type = "button"; close.setAttribute("aria-label", "Close");
        close.append(look.icon("x"));
        close.addEventListener("click", () => box.remove());
        const words = node("div", undefined, "mover-notice-words");
        if (title) words.append(node("strong", title));
        words.append(node("p", text));
        box.append(look.icon(tone === "danger" ? "circle-alert" : tone === "wait" ? "clock" : "circle-check"), words, close);
        return box;
    }
    function say(result, text, ok = false) { result.textContent = text; result.classList.toggle("is-done", ok); }
    // An empty list: what to do next.
    function empty(iconName, title, text) {
        const box = node("li", undefined, "fth-empty");
        box.append(look.icon(iconName), node("h2", title), node("p", text));
        return box;
    }
    const place = (address) => format.place(address) || "Not set";
    const crop = (item) => item.crop_name || "Crop";
    const peso = (value) => format.money(Number(value || 0));
    const bannerText = document.getElementById("banner-text");
    function showError(error) { bannerText.textContent = error.message || "Could not reach the server."; banner.hidden = false; }
    document.getElementById("banner-close").addEventListener("click", () => { banner.hidden = true; });
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    const post = (url, body) => api(url, {method: "POST", ...(body ? {body: JSON.stringify(body)} : {})});

    // Today's calendar day in Manila, as the API writes Pickup Dates.
    const today = () => format.today();
    // Giving a Delivery back from 24 hours before its Pickup Date brings a
    // Strike. The server's days start at midnight in Manila.
    const lateToGiveBack = (item) => Boolean(item.pickup_date) && Date.now() >= Date.parse(`${item.pickup_date}T00:00:00+08:00`) - DAY;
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
        if (view === "orders") loadMine().then(() => { mineList.select(orderId); sayGone(orderId); sayPending(); }).catch(showError);
        if (view === "deliveries") Promise.all([loadVehicles(), loadDrivers(), loadTripList(), loadDeliveries()]).then(() => { fillPickers(); say(tripForm.querySelector("[data-result]"), cannotPlan()); }).catch(showError);
        if (view === "trips") loadTrips().catch(showError);
        if (view === "drivers") showDrivers().catch(showError);
        if (view === "vehicles") showVehicles().catch(showError);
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
    // A link (a notification) to an Order no longer among the Mover's
    // deliveries: Mine lists only those still to carry (code review P12).
    function sayGone(orderId) {
        if (orderId === null || mine.some((item) => item.order_id === orderId)) return;
        mineList.notice(null, `Order #${orderId} is no longer among your deliveries: it was completed or ended. A completed Order's Delivery Fee shows among your Payouts on Profile.`, "done");
    }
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
        document.getElementById("home-date").textContent = format.longDate();
        // Where each Delivery stands comes from the Order view-model (code review S6).
        const stage = (item) => orders.view(item, "mover").stage;
        const accepted = items.filter((item) => stage(item) === "accepted");
        const tripLine = (item) => (item.trip_id ? [`On Trip #${item.trip_id}`, "you"] : ["Put it on a Trip first", "wait"]);
        const pickups = accepted.filter((item) => item.pickup_date && item.pickup_date <= now).map((item) => todayItem(item, [
            ...(item.pickup_date < now ? [[`Late: Pickup Date was ${format.date(item.pickup_date)}`, "danger"]] : []),
            tripLine(item),
        ]));
        fill(document.getElementById("home-pickups"), pickups, "Nothing to pick up today.");
        const onRoad = items.filter((item) => stage(item) === "picked_up").map((item) => todayItem(item, [["Mark it arrived with a photo", "you"]]));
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
    // Filters (capstone ticket 09): Sort and Pickup within are always shown,
    // the rest behind "Filters". The first visit starts from the Mover's
    // saved defaults. The names are the API's query parameters.
    const FILTER_LABELS = {
        sort: "Sort", max_km_to_pickup: "Pickup within (km)", max_km: "Road distance up to (km)",
        max_km_from_dropoff: "Drop-off within (km)", pickup_from: "Pickup Date from", pickup_to: "Pickup Date to",
        min_kg: "At least (kg)", max_kg: "At most (kg)", min_lead_days: "At least (days ahead)", max_lead_days: "At most (days ahead)",
        fits_my_vehicles: "Vehicle fit",
    };
    const HIDDEN_FILTERS = Object.keys(FILTER_LABELS).slice(2);
    const filterForm = document.getElementById("open-filters");
    const filterResult = document.getElementById("open-filters-result");
    const filterCount = document.getElementById("open-filters-count");
    let filtersReady = false;
    // The filters that are set, trimmed, in the order of FILTER_LABELS.
    const filterValues = () => Object.fromEntries(Object.keys(FILTER_LABELS)
        .map((name) => [name, String(filterForm.elements[name].value || "").trim()]).filter(([, value]) => value));
    function fillFilters(saved) {
        const known = saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
        Object.keys(FILTER_LABELS).forEach((name) => { const value = Object.hasOwn(known, name) ? known[name] : null; filterForm.elements[name].value = value === null || value === undefined ? "" : String(value); });
    }
    // Each refused filter by its label, as the API names them.
    const refusal = (data) => (data && typeof data === "object" && !data.detail
        ? Object.entries(data).map(([name, words]) => `${FILTER_LABELS[name] || name}: ${[].concat(words).join(" ")}`).join(" ")
        : portal.flatten(data));
    async function loadOpen() {
        if (!filtersReady) {
            fillFilters(await api(`${API}/open-deliveries/filters/`).catch(() => null));
            filtersReady = true;
        }
        const values = filterValues();
        const hidden = HIDDEN_FILTERS.filter((name) => name in values).length;
        filterCount.textContent = String(hidden); filterCount.hidden = !hidden;
        const query = new URLSearchParams(values).toString();
        const response = await portal.api(`${API}/open-deliveries/${query ? `?${query}` : ""}`);
        if (!response.ok) { say(filterResult, refusal(response.data) || `Request failed (${response.status}).`); return; }
        const items = response.data;
        const narrowed = Object.keys(values).some((name) => name !== "sort");
        say(filterResult, narrowed && !items.length ? "No Open Deliveries match these filters. Clear all to see every one." : "", true);
        openList.render(items.map((item) => ({...item, open: true})));
        renderGroups(await api(`${API}/open-deliveries/groups/`));
    }
    filterForm.addEventListener("submit", (event) => { event.preventDefault(); loadOpen().catch(showError); });
    // A changed choice (a list or a date) applies at once; typed numbers on Apply.
    filterForm.addEventListener("change", (event) => { const field = event && event.target; if (field && (field.tagName === "SELECT" || field.type === "date")) loadOpen().catch(showError); });
    document.getElementById("open-filters-clear").addEventListener("click", () => { fillFilters(null); loadOpen().catch(showError); });
    async function saveFilters() {
        const response = await portal.api(`${API}/open-deliveries/filters/`, {method: "PUT", body: JSON.stringify(filterValues())});
        if (!response.ok) { say(filterResult, refusal(response.data) || `Request failed (${response.status}).`); return; }
        say(filterResult, "Saved. Open Deliveries start from these filters from now on.", true);
    }
    document.getElementById("open-filters-save").addEventListener("click", () => { saveFilters().catch(showError); });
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
    // ---- Consolidation Groups (capstone ticket 10) ----
    // Suggested by Farm to Home, chosen whole by the Mover: shown above the
    // single Open Deliveries, which still list every Delivery. Filters apply
    // to the single list only.
    const groupBox = document.getElementById("open-groups");
    const orderList = (ids) => (ids.length === 1 ? `#${ids[0]}` : `${ids.slice(0, -1).map((id) => `#${id}`).join(", ")} and #${ids.at(-1)}`);
    function groupCard(group) {
        const count = group.order_ids.length;
        const card = node("article", undefined, `fth-card mover-group${group.ready ? " is-ready" : ""}`);
        const from = group.pickup_areas.map((value) => format.place(value) || "Not set").join(" + ");
        // Ready Loads (capstone ticket 11): at or over the weight threshold
        // Staff set for where it goes. A signal, not a lock.
        const load = group.ready
            ? node("span", "Ready Load", "fth-badge tone-done")
            : (group.kg_to_threshold !== undefined && group.kg_to_threshold !== null
                ? node("p", `Needs ${format.weight(group.kg_to_threshold)} more to be a Ready Load (${format.weight(group.threshold_kg)})`, "fth-hint")
                : null);
        card.append(
            node("h3", `Suggested group: ${count} Deliveries · ${format.weight(group.total_kg)}`),
            ...(load ? [load] : []),
            node("p", `${from} → ${format.place(group.dropoff_area) || "Not set"}`, "mover-group-route"),
            node("p", group.pickup_from === group.pickup_to ? `Pickup ${format.date(group.pickup_from)}` : `Pickups ${format.date(group.pickup_from)} to ${format.date(group.pickup_to)}`),
            node("p", `${peso(group.total_delivery_fee)} in Delivery Fees`, "mover-group-fees"),
            ...vehicleFit(group),
        );
        const list = node("ul", undefined, "mover-group-items");
        group.deliveries.forEach((item) => list.append(node("li", `#${item.order_id} ${crop(item)} · ${format.weight(item.weight_kg)} · Pickup ${format.date(item.pickup_date)}`)));
        card.append(list,
            node("p", `A suggestion: these go to one town, with pickups in one province within ${group.window_days} day${group.window_days === 1 ? "" : "s"} (an estimate from the crops' shelf life). You can still choose them one by one below.`, "fth-hint"),
            button(`Choose all ${count}`, () => chooseGroup(group), {kind: "primary", icon: "truck", onError: sayGroupError}));
        return card;
    }
    function renderGroups(groups) {
        const list = Array.isArray(groups) ? groups : [];
        groupBox.hidden = !list.length;
        groupBox.replaceChildren(...(list.length ? [node("h2", "Suggested groups"), ...list.map(groupCard)] : []));
    }
    // Said above the groups, which are shown again as they now stand.
    function sayGroupError(error) {
        groupBox.hidden = false;
        groupBox.replaceChildren(notice(error.message, "danger"), ...groupBox.children);
    }
    async function chooseGroup(group) {
        const ids = group.order_ids;
        const yes = await look.confirm({
            title: `Choose all ${ids.length} Deliveries (${format.weight(group.total_kg)})?`,
            message: `You commit to collecting each at its Farm on its Pickup Date and delivering it. Either you get them all or none. Giving one back less than 24 hours before its Pickup Date records a Strike against you.`,
            confirmLabel: "Choose all", cancelLabel: "Not now", tone: "primary",
        });
        if (!yes) return;
        const response = await portal.api(`${API}/open-deliveries/groups/choose/`, {method: "POST", body: JSON.stringify({order_ids: ids})});
        if (!response.ok) {
            const message = portal.flatten(response.data) || `Request failed (${response.status}).`;
            await loadOpen().catch(() => {});
            throw new Error(response.data && response.data.detail ? response.data.detail : message);
        }
        pendingNotice = {orderId: ids[0], text: `You chose Orders ${orderList(ids)} as one group. Put them on a Trip before you collect them.`, tone: "done"};
        location.hash = `orders/${ids[0]}`;
    }

    // Which of the Mover's Vehicles a load fits, from the weight caps the
    // Mover Manager set (capstone ticket 34), the snuggest first: "Fits your
    // Elf truck: 820 kg of 1,000 kg". Nothing when the server sends none.
    function vehicleFit(item) {
        const fits = item.fits_vehicles;
        if (!Array.isArray(fits)) return [];
        if (!fits.length) return [node("p", "Fits none of your Vehicles", "fth-hint mover-fit")];
        const [first] = fits;
        const more = fits.length - 1;
        return [node("p", `Fits your ${first.name}: ${format.weight(first.load_kg)} of ${format.weight(first.max_weight_capacity_kg)}${more ? `, and ${more} more of your Vehicles` : ""}`, "mover-fit")];
    }

    // From and To for an Open Delivery (areas only until it is chosen).
    function areas(item) {
        const box = node("section", undefined, "mover-where");
        const list = node("dl", undefined, "fth-orders-facts");
        const area = (value) => format.place(value) || "Not set";
        list.append(node("dt", "From"), node("dd", area(item.pickup_area)), node("dt", "To"), node("dd", area(item.dropoff_area)));
        box.append(node("h3", "Where"), list, node("p", "The full addresses show once you choose it.", "fth-orders-sub"), ...vehicleFit(item));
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
        // The Buyer and the Farmer by name, as on the Order (ticket 18).
        const buyer = orders.party(item, "buyer"), farmer = orders.party(item, "farmer");
        return {
            add_to_trip: {label: "Add to a Trip", run: () => openTripDialog(id)},
            picked_up: {label: "Picked up", run: async () => {
                const yes = await look.confirm({
                    title: `Mark Order #${id} (${crop(item)}) picked up?`,
                    message: `Do this once the produce is on your Vehicle at the Farm. ${orders.party(item, "buyer", {start: true})} and ${farmer} are told.`,
                    confirmLabel: "Picked up", cancelLabel: "Not yet", tone: "primary",
                });
                if (!yes) return;
                await post(`${base}/picked-up/`);
                await loadMine();
                mineList.notice(id, `Order #${id} is on the road. Mark it arrived with a photo at ${item.buyer_name || "the Buyer's business"}.`, "done");
            }},
            arrived: {label: "Arrived (take photo)", run: async (progress) => {
                const file = await orders.pickImage();
                if (!file) return;
                // The buttons wait until it is done, so a double tap sends once.
                progress("Sending the photo…");
                mineList.notice(id, "Sending the photo. Keep this page open until it is done.", "wait");
                const token = await orders.uploadArrivalPhoto(api, `${base}/photo-slot/`, file);
                progress("Marking it arrived…");
                await post(`${base}/arrived/`, {photo: token});
                await loadMine();
                mineList.notice(id, `Order #${id} arrived. Your Delivery Fee is paid out once ${buyer} pays.`, "done");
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
            message_buyer: {label: orders.messageLabel(item, "message_buyer"), run: () => window.messaging.start(item.buyer_id, about)},
            message_farmer: {label: orders.messageLabel(item, "message_farmer"), run: () => window.messaging.start(item.farmer_id, about)},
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
    // Drivers, Vehicles and Trips are loaded afresh, so the busy ones are marked.
    async function openTripDialog(orderId) {
        await Promise.all([loadDrivers(), loadVehicles(), loadTripList()]);
        fillPickers();
        // The Deliveries the view-model offers "Add to a Trip" for.
        const ready = mine.filter((item) => orders.view(item, "mover").actions.some((action) => action.key === "add_to_trip"));
        const result = v3TripForm.querySelector("[data-result]");
        result.textContent = cannotPlan();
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
        const submit = v3TripForm.querySelector("button:not([type])");
        if (submit.disabled) return;
        const ids = tripBoxes.filter((choice) => choice.box.checked).map((choice) => Number(choice.box.value));
        if (!ids.length) { result.textContent = "Tick at least one Delivery to put on the Trip."; return; }
        if (!v3TripForm.reportValidity()) return;
        const payload = {driver_id: Number(v3TripForm.elements.driver_id.value), vehicle_id: Number(v3TripForm.elements.vehicle_id.value), order_ids: ids};
        if (v3TripForm.elements.eta.value) payload.eta = new Date(v3TripForm.elements.eta.value).toISOString();
        submit.disabled = true;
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
        document.getElementById("trip-selection").textContent = selected.size ? `Ticked: Order #${[...selected].join(", #")}` : "Tick the deliveries the Trip carries.";
    }
    async function loadDeliveries() {
        const deliveries = await api(`${API}/deliveries/`);
        const open = new Set(deliveries.filter((item) => item.reservation_status === "reserved" && !item.trip_id).map((item) => item.order_id));
        [...selected].forEach((id) => { if (!open.has(id)) selected.delete(id); });
        updateSelection();
        // The Trip form shows only while a delivery still needs a Trip.
        document.getElementById("trip-plan").hidden = !open.size;
        if (!deliveries.length) { deliveryBox.replaceChildren(empty("archive", "No older Deliveries", "Deliveries Buyers gave you before Open Deliveries show here.")); return; }
        deliveryBox.replaceChildren(...deliveries.map((item) => {
            const card = node("li", undefined, "mover-item");
            const head = node("div", undefined, "mover-item-head");
            const title = node("h2"); title.append(look.icon("package"), node("span", `Order #${item.order_id} · ${format.weight(item.quantity_kg) || "?"}`));
            const state = item.trip_id ? [`On Trip #${item.trip_id}`, "you"] : item.reservation_status === "reserved" ? ["Needs a Trip", "wait"] : [item.reservation_status, "ended"];
            head.append(title, node("span", state[0], `fth-badge tone-${state[1]}`));
            card.append(head, node("p", `Pick up: ${place(item.pickup_address)}`), node("p", `Drop off: ${place(item.destination_address)}`), node("p", `Pickup Date: ${format.date(item.delivery_date) || "Not set"}`, "mover-sub"));
            if (open.has(item.order_id)) {
                const pick = node("label", undefined, "mover-check");
                const box = document.createElement("input"); box.type = "checkbox"; box.checked = selected.has(item.order_id);
                box.addEventListener("change", () => { if (box.checked) selected.add(item.order_id); else selected.delete(item.order_id); updateSelection(); });
                pick.append(box, node("span", "Put it on the Trip below"));
                card.append(pick);
            }
            const actions = node("div", undefined, "fth-actions");
            if (item.buyer_id) actions.append(button("Message Buyer", () => window.messaging.start(item.buyer_id), {icon: "message-circle"}));
            if (item.farmer_id) actions.append(button("Message Farmer", () => window.messaging.start(item.farmer_id), {icon: "message-circle"}));
            card.append(actions);
            return card;
        }));
    }
    tripForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const result = tripForm.querySelector("[data-result]");
        const submit = tripForm.querySelector("button:not([type])");
        if (submit.disabled) return;
        if (!selected.size) { say(result, "Tick at least one delivery to put on the Trip."); return; }
        if (!tripForm.reportValidity()) return;
        const payload = {driver_id: Number(tripForm.elements.driver_id.value), vehicle_id: Number(tripForm.elements.vehicle_id.value), order_ids: [...selected]};
        if (tripForm.elements.eta.value) payload.eta = new Date(tripForm.elements.eta.value).toISOString();
        submit.disabled = true; say(result, "Planning the Trip…", true);
        try {
            const trip = await post(`${API}/trips/`, payload);
            selected.clear(); tripForm.reset(); say(result, `Trip #${trip.trip_id} planned. Start it under Trips when it leaves.`, true);
            await Promise.all([loadDeliveries(), loadTripList()]);
            fillPickers();
        } catch (error) { say(result, error.message); }
        finally { submit.disabled = false; }
    });

    // ---- Trips: run sheets, those on the road first ----
    const TRIP_GROUPS = {road: "On the road", planned: "Planned", done: "Completed"};
    const loadTripList = async () => { trips = await api(`${API}/trips/`); return trips; };
    async function loadTrips() {
        // Vehicles and Drivers too, so each Trip names its Vehicle by plate
        // and its Driver with a number to call; Deliveries for the stops.
        const [list, , , deliveries] = await Promise.all([loadTripList(), loadVehicles(), loadDrivers(), api(`${API}/v3/deliveries/`)]);
        const older = list.some((trip) => trip.flow !== "v3") ? await api(`${API}/deliveries/`) : [];
        const sheets = fleet.sheets(list, {deliveries, older, vehicles, drivers});
        tripBox.replaceChildren();
        if (!sheets.length) {
            const none = node("div", undefined, "fth-empty");
            none.append(look.icon("route"), node("h2", "No Trips yet"), node("p", "Put your Deliveries on a Trip from Mine, with one Driver and one Vehicle."));
            tripBox.append(none);
        }
        let group = null;
        sheets.forEach((sheet) => {
            if (sheet.group !== group) { group = sheet.group; tripBox.append(node("h2", TRIP_GROUPS[group])); }
            tripBox.append(tripCard(sheet, list.find((trip) => trip.trip_id === sheet.id)));
        });
        const credit = document.getElementById("trips-credit");
        const source = list.find((trip) => trip.route_attribution);
        credit.textContent = source ? `Road distances ${source.route_attribution}` : "";
        credit.hidden = !source;
    }
    function tripCard(sheet, trip) {
        const card = node("article", undefined, `fth-card mover-trip tone-${sheet.tone}`);
        card.dataset.tripId = String(sheet.id);
        const head = node("div", undefined, "mover-item-head");
        const title = node("h3", sheet.title);
        head.append(title, node("span", sheet.status, `fth-badge tone-${sheet.tone}`));
        const facts = node("dl", undefined, "mover-trip-facts");
        const fact = (label, value) => { if (!value) return; const dd = node("dd"); dd.append(value); facts.append(node("dt", label), dd); };
        fact("Vehicle", node("span", sheet.vehicle || `Vehicle #${trip.vehicle_id} (removed)`));
        const driver = node("span", undefined);
        driver.append(node("span", sheet.driver || "Not recorded"));
        if (sheet.phone) driver.append(" · ", telLink(sheet.phone));
        fact("Driver", driver);
        if (sheet.pickup) fact("Pickup Date", node("span", sheet.pickup));
        if (sheet.load) fact("Carries", node("span", sheet.load));
        if (sheet.eta) fact("ETA", node("span", sheet.eta));
        card.append(head, facts);
        const count = sheet.stops.length;
        card.append(node("h4", `${count} stop${count === 1 ? "" : "s"}, in drop-off order`, "mover-stops-head"));
        const stops = node("ol", undefined, "mover-stops");
        sheet.stops.forEach((item) => {
            const li = node("li", undefined, "mover-stop");
            const inner = item.href ? node("a") : node("span");
            if (item.href) inner.href = item.href;
            const words = node("span", undefined, "mover-stop-words");
            words.append(node("strong", item.title));
            if (item.route) words.append(node("span", item.route));
            if (item.eta) words.append(node("span", `ETA ${item.eta}`, "mover-stop-eta"));
            inner.append(words);
            if (item.state) inner.append(node("span", item.state, `fth-badge tone-${item.tone}`));
            li.append(inner); stops.append(li);
        });
        card.append(stops);
        // The Suggested Stop Order (capstone ticket 13): the pickups in
        // their order, the route's length and time, labelled a suggestion.
        if (sheet.pickupOrder.length) {
            card.append(node("h4", "Pick up in this order", "mover-stops-head"));
            const pickups = node("ol", undefined, "mover-stops");
            sheet.pickupOrder.forEach((title) => { const li = node("li", undefined, "mover-stop"); li.append(node("span", title)); pickups.append(li); });
            card.append(pickups);
        }
        if (sheet.suggestion) card.append(node("p", sheet.suggestion, "mover-credit"));
        if (sheet.canSuggest) {
            const slot = node("div");
            const suggest = button("Suggest stop order", async () => {
                const answer = await api(`${API}/v3/trips/${trip.trip_id}/optimize/`, {method: "POST"});
                await loadTrips();
                if (!answer.optimized && answer.optimize_detail) {
                    const card = [...tripBox.querySelectorAll("article")].find((item) => item.dataset.tripId === String(trip.trip_id));
                    (card || tripBox).append(notice(answer.optimize_detail, "wait"));
                }
            }, {icon: "route", onError: (error) => slot.replaceChildren(notice(error.message, "danger"))});
            const actions = node("div", undefined, "fth-actions");
            actions.append(suggest);
            card.append(actions, slot);
        }
        // Older (v1) Trips are started and completed by hand; v3 Trips move on their own.
        if (sheet.older && trip.trip_status !== 3) {
            const slot = node("div");
            const move = (status, label, heading, message) => button(label, async () => {
                if (!await look.confirm({title: heading, message, confirmLabel: label, cancelLabel: "Not yet", tone: "primary"})) return;
                await api(`${API}/trips/${trip.trip_id}/`, {method: "PATCH", body: JSON.stringify({trip_status: status})});
                await loadTrips();
            }, {kind: "primary", onError: (error) => slot.replaceChildren(notice(error.message, "danger"))});
            const actions = node("div", undefined, "fth-actions");
            if (trip.trip_status === 1) actions.append(move(2, "Start Trip", `Start ${sheet.title}?`, "It is marked in transit."));
            else actions.append(move(3, "Complete Trip", `Complete ${sheet.title}?`, "Its Orders are marked delivered."));
            card.append(actions, slot);
        }
        return card;
    }

    // ---- The Driver and Vehicle pickers: a busy one is marked and can't be picked ----
    const tripSelects = (name) => [tripForm.elements[name], v3TripForm.elements[name]];
    function fillPickers() {
        [["driver_id", fleet.driverChoices(drivers, trips)], ["vehicle_id", fleet.vehicleChoices(vehicles, trips)]].forEach(([name, choices]) => {
            const free = choices.filter((item) => !item.busy).map((item) => String(item.value));
            tripSelects(name).forEach((select) => {
                const keep = select.value;
                select.replaceChildren(...choices.map((item) => {
                    const option = node("option", item.label);
                    option.value = String(item.value);
                    option.disabled = item.busy;
                    return option;
                }));
                select.value = free.includes(keep) ? keep : (free[0] || "");
            });
        });
    }
    // Why a Trip can't be planned now, or "".
    function cannotPlan() {
        const held = fleet.busy(trips);
        if (!drivers.length) return "Add a Driver under Drivers first.";
        if (!vehicles.length) return "Add a Vehicle under Vehicles first.";
        if (drivers.every((driver) => held.drivers[driver.driver_id])) return "Every Driver is on an active Trip. A Trip frees its Driver once everything on it has arrived.";
        if (vehicles.every((vehicle) => held.vehicles[vehicle.vehicle_id])) return "Every Vehicle is on an active Trip. A Trip frees its Vehicle once everything on it has arrived.";
        return "";
    }

    // ---- Vehicles and Drivers: lists with Remove (red, asked first) ----
    async function loadVehicles() {
        vehicles = await api(`${API}/vehicles/`);
        fillPickers();
        return vehicles;
    }
    async function loadDrivers() {
        drivers = await api(`${API}/drivers/`);
        fillPickers();
        return drivers;
    }
    // One row: a heading with badges, lines, and Remove unless it is on an
    // active Trip (the server refuses that).
    function fleetItem({icon, name, badges, lines, tripId, waitText, remove}) {
        const item = node("li", undefined, "mover-item");
        const head = node("div", undefined, "mover-item-head");
        const title = node("h2"); title.append(look.icon(icon), node("span", name));
        head.append(title);
        if (tripId) head.append(node("span", `On Trip #${tripId}`, "fth-badge tone-you"));
        badges.forEach(([text, tone]) => head.append(node("span", text, `fth-badge tone-${tone}`)));
        item.append(head, ...lines);
        const slot = node("div");
        if (tripId) item.append(node("p", waitText, "mover-sub"));
        else {
            const actions = node("div", undefined, "fth-actions");
            actions.append(button("Remove", remove, {kind: "danger", icon: "trash-2", onError: (error) => slot.replaceChildren(notice(error.message, "danger"))}));
            item.append(actions);
        }
        item.append(slot);
        return item;
    }
    async function showVehicles() {
        await Promise.all([loadVehicles(), loadTripList()]);
        fillPickers();
        const held = fleet.busy(trips).vehicles;
        if (!vehicles.length) { vehicleBox.replaceChildren(empty("car", "No Vehicles yet", "Add the Vehicles your Drivers use, below.")); return; }
        vehicleBox.replaceChildren(...vehicles.map((vehicle) => fleetItem({
            icon: "car",
            name: vehicle.plate_number,
            badges: [],
            lines: [...(vehicle.truck_model ? [node("p", vehicle.truck_model)] : []), node("p", fleet.vehicleFacts(vehicle, bodyTypes), "mover-sub")],
            tripId: held[vehicle.vehicle_id],
            waitText: "It can be removed once its Trip completes.",
            remove: async () => {
                const yes = await look.confirm({title: `Remove Vehicle ${vehicle.plate_number}?`, message: "It is taken off your list and can't go on a Trip any more. Trips it already made still show it.", confirmLabel: "Remove Vehicle", cancelLabel: "Keep it", tone: "danger"});
                if (!yes) return;
                await api(`${API}/vehicles/${vehicle.vehicle_id}/`, {method: "DELETE"});
                await showVehicles();
            },
        })));
    }
    async function showDrivers() {
        await Promise.all([loadDrivers(), loadTripList()]);
        fillPickers();
        const held = fleet.busy(trips).drivers;
        if (!drivers.length) { driverBox.replaceChildren(empty("users", "No Drivers yet", "Add the people who drive for you, below. Each Trip needs one.")); return; }
        driverBox.replaceChildren(...drivers.map((driver) => {
            const licence = fleet.licence(driver);
            const phone = node("p"); phone.append(telLink(driver.phone_number));
            return fleetItem({
                icon: "user",
                name: driver.full_name,
                badges: licence.flag ? [[licence.flag, licence.tone]] : [],
                lines: [phone, node("p", licence.text, "mover-sub")],
                tripId: held[driver.driver_id],
                waitText: "They can be removed once their Trip completes.",
                remove: async () => {
                    const yes = await look.confirm({title: `Remove Driver ${driver.full_name}?`, message: "They are taken off your list and can't go on a Trip any more. Trips they already drove keep their name.", confirmLabel: "Remove Driver", cancelLabel: "Keep them", tone: "danger"});
                    if (!yes) return;
                    await api(`${API}/drivers/${driver.driver_id}/`, {method: "DELETE"});
                    await showDrivers();
                },
            });
        }));
    }

    // The add forms: the button is disabled while sending, so it sends once.
    function addForm(form, url, payloadOf, done, refresh) {
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const result = form.querySelector("[data-result]");
            const submit = form.querySelector("button:not([type])");
            if (submit.disabled || !form.reportValidity()) return;
            submit.disabled = true; say(result, "Saving…", true);
            try {
                await post(url, payloadOf());
                form.reset(); say(result, done, true);
                await refresh();
            } catch (error) { say(result, error.message); }
            finally { submit.disabled = false; }
        });
    }
    addForm(driverForm, `${API}/drivers/`, () => {
        const payload = Object.fromEntries(["full_name", "phone_number", "licence_number"].map((name) => [name, driverForm.elements[name].value.trim()]));
        if (driverForm.elements.licence_expiry.value) payload.licence_expiry = driverForm.elements.licence_expiry.value;
        return payload;
    }, "Driver added.", showDrivers);
    addForm(vehicleForm, `${API}/vehicles/`, () => {
        const payload = Object.fromEntries(["truck_model", "plate_number", "max_weight_capacity_kg", "max_volume_capacity_m3"].map((name) => [name, vehicleForm.elements[name].value.trim()]));
        payload.body_type = Number(vehicleForm.elements.body_type.value);
        payload.is_refrigerated = vehicleForm.elements.is_refrigerated.checked ? 1 : 0;
        return payload;
    }, "Vehicle added.", showVehicles);

    // ---- Profile: details, Delivery Fee Payouts and Strikes ----
    async function loadMoney() {
        const [money, strikes] = await Promise.all([api(`${API}/payouts/`), api(`${API}/strikes/`)]);
        const totals = document.getElementById("mover-payout-totals");
        totals.replaceChildren(...[[money.paid_out_total, "Paid out"], [money.upcoming_total, "On the way"]].map(([value, label]) => {
            const box = node("div"); box.append(node("strong", peso(value)), node("span", label)); return box;
        }));
        // A Payout that needs the Mover to know (Failed, no Payout number) is
        // explained above the list, with what happens next.
        const states = money.payouts.map((payout) => [payout, fleet.payoutState(payout)]);
        document.getElementById("mover-payout-alerts").replaceChildren(...states.filter(([, state]) => state.note).map(([payout, state]) => {
            const box = notice(state.note, state.tone, `Payout for Order #${payout.order_id}: ${state.label}`);
            box.classList.add("mover-payout-alert");
            return box;
        }));
        const list = document.getElementById("mover-payout-list");
        if (!money.payouts.length) list.replaceChildren(node("li", "No Payouts yet. Each Delivery Fee shows here once the Buyer pays.", "mover-sub"));
        else list.replaceChildren(...states.slice(0, 20).map(([payout, state]) => {
            const row = node("li");
            row.append(node("strong", `Order #${payout.order_id} · ${peso(payout.amount)}`), node("span", state.label, `fth-badge tone-${state.tone}`), node("span", format.date(payout.completed_at || payout.created_at), "mover-sub"));
            return row;
        }));
        renderStrikes(strikes);
    }
    async function loadStrikes() { renderStrikes(await api(`${API}/strikes/`)); }
    function renderStrikes(strikes) {
        const count = document.getElementById("strike-count");
        // The same card as the Buyer's Strikes (ticket 18): a badge, always
        // shown, counting only the Strikes that count, then each Strike.
        count.textContent = strikes.count ? `${strikes.count} Strike${strikes.count === 1 ? "" : "s"}` : "No Strikes";
        count.className = `fth-badge tone-${strikes.count ? "danger" : "done"}`;
        count.hidden = false;
        const strikeBox = document.getElementById("strike-list");
        strikeBox.replaceChildren(...strikes.strikes.map(strikeItem));
        strikeBox.hidden = !strikes.strikes.length;
    }
    // One Strike, as on the Buyer's Profile (architecture ticket 07): what
    // happened, the day, its Order, Staff's note, what to do now, and its
    // Strike Review: asked, decided, or the offer to ask.
    function strikeItem(strike) {
        const item = node("li", undefined, strike.removed ? "is-removed" : "");
        const head = node("span", undefined, "mover-strike-head");
        head.append(node("strong", strike.reason_label));
        if (strike.removed) head.append(node("span", "Removed after review", "fth-badge tone-done"));
        item.append(head);
        const meta = node("span", undefined, "mover-strike-meta");
        meta.append(format.date(strike.created_at));
        if (strike.order_id) {
            const link = node("a", `Order #${strike.order_id}`); link.href = `#orders/${strike.order_id}`;
            meta.append(" · ", link);
        }
        item.append(meta);
        if (strike.note) item.append(node("span", `Staff note: ${strike.note}`, "mover-strike-meta"));
        if (!strike.removed && strike.next_step) {
            const step = node("p", undefined, "mover-strike-step");
            step.append(node("strong", "What to do now: "), strike.next_step);
            item.append(step);
        }
        if (strike.review) item.append(reviewState(strike.review));
        else if (strike.can_ask_review) item.append(reviewAsk(strike));
        return item;
    }
    // "on Nov 3, 2026", or "today" / "yesterday" as the date helper says it.
    function onDay(value) {
        const shown = format.date(value);
        return ["Today", "Tomorrow", "Yesterday"].includes(shown) ? shown.toLowerCase() : `on ${shown}`;
    }
    function reviewState(review) {
        const box = node("p", undefined, `mover-strike-review is-${review.state}`);
        if (review.state === "asked") box.append(`Review asked ${onDay(review.asked_at)}. Farm to Home will reply here.`);
        else if (review.state === "removed") box.append(node("strong", "Removed after review."), " It no longer counts against you.", review.reply ? ` Staff wrote: ${review.reply}` : "");
        else box.append(node("strong", "Kept: "), review.reply);
        return box;
    }
    function reviewAsk(strike) {
        const wrap = node("div", undefined, "mover-strike-ask");
        const form = node("form", undefined, "mover-form mover-review-form"); form.hidden = true;
        const reason = node("textarea"); reason.name = "reason"; reason.required = true; reason.maxLength = 500; reason.rows = 3;
        const label = node("label", undefined, "fth-field");
        label.append("Why was this Strike a mistake?", reason, node("span", `Ask once, until ${format.date(strike.review_until)}. Staff reply here and tell you.`, "fth-hint"));
        const open = button("This was a mistake? Ask for a review", () => { form.hidden = false; open.hidden = true; reason.focus(); }, {kind: "quiet", icon: "flag"});
        const send = node("button", undefined, "fth-btn is-primary"); send.type = "submit"; send.append(node("span", "Ask for a review"));
        const actions = node("div", undefined, "fth-actions");
        actions.append(send, button("Cancel", () => { form.hidden = true; open.hidden = false; }));
        form.append(label, actions);
        const sayIn = (text) => {
            form.querySelectorAll(":scope > .mover-notice").forEach((old) => old.remove());
            form.append(notice(text, "danger"));
        };
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const text = reason.value.trim();
            if (!text) { sayIn("Tell Staff why you think this Strike was a mistake."); return; }
            send.disabled = true;
            try {
                await post(`${API}/strikes/${strike.strike_id}/review/`, {reason: text});
                await loadStrikes();
            } catch (error) { sayIn(error.message); } finally { send.disabled = false; }
        });
        wrap.append(open, form);
        return wrap;
    }
    function renderProfile() {
        const details = document.getElementById("profile-details"); details.replaceChildren();
        const company = profile.organization || {};
        [["Name", [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ")], ["Username", profile.username], ["Phone", format.phone(profile.phone_number)], ["Company", company.mover_name], ["Company phone", format.phone(company.contact_phone)], ["Company email", company.contact_email]].forEach(([label, value]) => { details.append(node("dt", label), node("dd", value || "Not set", value ? "" : "is-empty")); });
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
        } catch (error) { say(profileForm.querySelector("[data-result]"), error.message); }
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
