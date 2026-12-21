// The Mover dashboard (UI refresh ticket 11), run in a fake page: Home,
// Open Deliveries and the Mover's own Deliveries ("Mine") in look D, the
// Trip dialog, and the old Deliveries tab shown only when it is used.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const SCRIPTS = ["shared/static/shared/format.js", "shared/static/shared/orders_v3.js", "shared/static/shared/orders_list.js", "movers/static/movers/fleet.js", "movers/static/movers/dashboard.js"];
const DAY = 86400000;
// A calendar day in Manila, `days` from today, as the API sends it.
const day = (days = 0) => new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Manila"}).format(new Date(Date.now() + days * DAY));
const blank = {barangay: "", municipality_city: "", province: ""};
const ARAYAT = {barangay: "San Juan", municipality_city: "Arayat", province: "Pampanga"};
const MALOLOS = {...blank, municipality_city: "Malolos", province: "Bulacan"};
const FARM = {street_address: "Purok 3", ...ARAYAT, gps_coordinates: "15.1500,120.7700"};
const SHOP = {street_address: "12 Rizal St", ...MALOLOS, gps_coordinates: null};

// What the Mover may do with a Delivery is what the server sends
// (architecture ticket 01): each Delivery below carries the Available Actions
// the server gave the Mover for the same state (shared/test_data, written by
// businesses/test_order_fixtures.py): chosen, on a Trip, picked up, arrived.
const {actions: serverActions} = require("../shared/test_data/fixtures.js");
const serverCase = ({status, trip_id}) => (status === "accepted" ? (trip_id ? "on_trip" : "chosen") : status);
const delivery = (order_id, fields) => {
    const shown = {
        order_id, delivery_id: order_id, status: "accepted", trip_id: null, crop_name: "Tomato", weight_kg: "20.00", pickup_date: day(0),
        delivery_fee: "180.76", distance_km: "21.96", pickup_area: ARAYAT, dropoff_area: MALOLOS,
        pickup_address: FARM, dropoff_address: SHOP, buyer_id: 7, farmer_id: 9, ...fields,
    };
    return {actions: serverActions(serverCase(shown), "mover"), ...shown};
};
// An Open Delivery, as open-deliveries/ sends it: the Mover may choose it.
const openDelivery = (order_id, fields) => ({...delivery(order_id, fields), actions: serverActions("accepted", "mover")});

async function moverOn(hash, answers = {}, {confirm = async () => true, now} = {}) {
    const asked = [];
    const page = loadPage({
        hash,
        body: {api: "/api/movers", login: "/movers/login/"},
        scripts: SCRIPTS,
        now,
        look: {confirm: async (options) => { asked.push(options); return confirm(options); }},
        api: async (url, options) => {
            // An answer is the data, or a function giving {status, data}.
            const answer = answers[`${options.method || "GET"} ${url}`] ?? answers[url];
            if (answer !== undefined) return typeof answer === "function" ? answer(options) : {data: answer};
            if (url === "/api/movers/me/") return {data: {user_id: 3}};
            return {data: []};
        },
    });
    await page.settle();
    return Object.assign(page, {asked});
}
const button = (page, id, label) => page.find(id, label).find((node) => node.tagName === "BUTTON");
// Paragraphs (a notice's words) under the element with this id.
const said = (page, id, pattern) => page.find(id, pattern).filter((node) => node.tagName === "P").map((node) => node.textContent);
const sent = (page, ending) => page.requests.filter((request) => request.method === "POST" && request.url.endsWith(ending));

test("Home lists today's pickups and deliveries, each linking to its Delivery", async () => {
    const page = await moverOn("", {
        "/api/movers/v3/deliveries/": [
            delivery(12),
            delivery(13, {trip_id: 4, crop_name: "Rice"}),
            delivery(14, {status: "picked_up", trip_id: 4, crop_name: "Corn"}),
            delivery(15, {pickup_date: day(3), crop_name: "Squash"}),
            delivery(16, {status: "arrived", trip_id: 4, crop_name: "Okra"}),
        ],
        "/api/movers/open-deliveries/": [openDelivery(30, {open: true})],
    });
    const links = (id) => page.find(id, /./).filter((node) => node.tagName === "A").map((node) => `${node.href} ${node.textContent}`);
    assert.deepEqual(links("home-pickups").map((line) => line.split(" ")[0]), ["#orders/12", "#orders/13"]);
    assert.equal(page.find("home-pickups", /^Put it on a Trip first$/).length, 1);
    assert.equal(page.find("home-pickups", /^On Trip #4$/).length, 1);
    assert.deepEqual(links("home-deliveries").map((line) => line.split(" ")[0]), ["#orders/14"]);
    assert.equal(page.find("home-pickups", /Squash|Okra/).length, 0);
    assert.ok(page.find("home-open", /^1 Open Delivery to choose from$/).length);
});

test("the old Deliveries tab is hidden for a Mover with no old deliveries and shown for one with", async () => {
    const none = await moverOn("");
    assert.notEqual(none.body.dataset.legacy, "shown");
    const some = await moverOn("", {"/api/movers/deliveries/": [{order_id: 2, reservation_status: "reserved", quantity_kg: "10"}]});
    assert.equal(some.body.dataset.legacy, "shown");
});

test("Open Deliveries show where they go, the Pickup Date and the Delivery Fee", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/": [
            {...openDelivery(3), pickup_area: blank, dropoff_area: null, crop_name: "Rice", weight_kg: "50"},
            {...openDelivery(4), crop_name: "Corn"},
        ],
    });
    assert.equal(page.find("open-list", /^#4 · Arayat, Pampanga → Malolos, Bulacan$/).length, 1);
    assert.equal(page.find("open-list", /^#3 · Not set → Not set$/).length, 1);
    assert.equal(page.find("open-list", /^₱180\.76$/).length, 2);
    assert.equal(page.find("open-list", /^Pickup today$/).length, 2);
});

test("Choose this delivery asks first, then opens it under Mine with the next step beside it", async () => {
    const chosen = delivery(4);
    const page = await moverOn("open/4", {
        "/api/movers/open-deliveries/": [{...openDelivery(4), status: undefined}],
        "POST /api/movers/open-deliveries/4/choose/": () => ({status: 201, data: chosen}),
        "/api/movers/v3/deliveries/": [chosen],
    });
    button(page, "open-list", /^Choose this delivery$/).click();
    await page.settle();
    assert.equal(page.asked.length, 1);
    assert.match(page.asked[0].title, /Order #4 \(Tomato\)/);
    assert.match(page.asked[0].message, /Pickup Date/);
    assert.equal(page.asked[0].tone, "primary");
    assert.equal(sent(page, "/open-deliveries/4/choose/").length, 1);
    assert.equal(page.hash(), "#orders/4");
    assert.deepEqual(said(page, "mine-list", /^You chose/), ["You chose Order #4. Put it on a Trip before you collect it."]);
});

test("nothing is chosen when the Mover says no", async () => {
    const page = await moverOn("open/4", {"/api/movers/open-deliveries/": [openDelivery(4)]}, {confirm: async () => false});
    button(page, "open-list", /^Choose this delivery$/).click();
    await page.settle();
    assert.equal(sent(page, "/choose/").length, 0);
});

test("a Delivery someone else chose first says so next to the button", async () => {
    const page = await moverOn("open/4", {
        "/api/movers/open-deliveries/": [openDelivery(4)],
        "POST /api/movers/open-deliveries/4/choose/": () => ({status: 409, data: {detail: "Another Mover has already chosen this Delivery."}}),
    });
    button(page, "open-list", /^Choose this delivery$/).click();
    await page.settle();
    assert.deepEqual(said(page, "open-list", /^Another Mover/), ["Another Mover has already chosen this Delivery."]);
    assert.equal(page.byId("banner").hidden, true);
});

test("Mine groups Deliveries into To do, On the road and Done, each saying its next step", async () => {
    const page = await moverOn("orders/12", {
        "/api/movers/v3/deliveries/": [delivery(12), delivery(13, {status: "picked_up", trip_id: 4}), delivery(14, {status: "arrived", trip_id: 4})],
    });
    const headings = page.find("mine-list", /^(To do|On the road|Done)$/).filter((node) => node.className === "fth-orders-group").map((node) => node.textContent);
    assert.deepEqual(headings, ["To do", "On the road", "Done"]);
    assert.equal(page.find("mine-list", /^Put it on a Trip before you collect it today\.$/).length, 1);
    assert.ok(button(page, "mine-list", /^Add to a Trip$/).className.includes("is-primary"));
    // On a phone the open Delivery fills the screen, with a way back.
    assert.ok(button(page, "mine-list", /^All deliveries$/));
});

test("a notification about a completed Order opens it under Mine, which says where its Delivery Fee shows (code review P12)", async () => {
    const page = await moverOn("orders/21", {"/api/movers/v3/deliveries/": [delivery(12)]});
    assert.deepEqual(said(page, "mine-list", /Order #21/), ["Order #21 is no longer among your deliveries: it was completed or ended. A completed Order's Delivery Fee shows among your Payouts on Profile."]);
});

test("the old #chosen link opens Mine", async () => {
    const page = await moverOn("chosen", {"/api/movers/v3/deliveries/": [delivery(12)]});
    assert.equal(page.find("mine-list", /^#12 · /).length, 1);
});

test("addresses open in Maps, by the pin where there is one", async () => {
    const page = await moverOn("orders/12", {"/api/movers/v3/deliveries/": [delivery(12)]});
    const maps = page.find("mine-list", /./).filter((node) => node.tagName === "A" && /maps/.test(node.href || ""));
    assert.deepEqual(maps.map((link) => link.href), [
        "https://www.google.com/maps/search/?api=1&query=15.1500%2C120.7700",
        "https://www.google.com/maps/search/?api=1&query=12%20Rizal%20St%2C%20Malolos%2C%20Bulacan",
    ]);
    assert.deepEqual(maps.map((link) => link.textContent), ["Purok 3, San Juan, Arayat, Pampanga", "12 Rizal St, Malolos, Bulacan"]);
});

test("Add to a Trip opens the Trip form with that Delivery ticked, and Create trip puts it on a Trip", async () => {
    const page = await moverOn("orders/12", {
        "/api/movers/v3/deliveries/": [delivery(12), delivery(13)],
        "/api/movers/drivers/": [{driver_id: 5, full_name: "Ana Cruz", phone_number: "+639171234567", licence_number: "N01"}],
        "/api/movers/vehicles/": [{vehicle_id: 2, truck_model: "Isuzu Elf", plate_number: "NBC 1234", max_weight_capacity_kg: "1000"}],
        "POST /api/movers/v3/trips/": () => ({status: 201, data: {trip_id: 9}}),
    });
    button(page, "mine-list", /^Add to a Trip$/).click();
    await page.settle();
    assert.equal(page.byId("v3-trip-dialog").open, true);
    const boxes = page.find("v3-trip-choices", /(?:)/).filter((node) => node.tagName === "INPUT");
    assert.deepEqual(boxes.map((box) => [box.value, box.checked]), [["12", true], ["13", false]]);
    const form = page.byId("v3-trip-form");
    form.elements.driver_id.value = "5";
    form.elements.vehicle_id.value = "2";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    const [trip] = sent(page, "/v3/trips/");
    assert.deepEqual(JSON.parse(trip.body), {driver_id: 5, vehicle_id: 2, order_ids: [12]});
    assert.equal(page.byId("v3-trip-dialog").open, false);
    assert.deepEqual(said(page, "mine-list", /^Trip #9/), ["Trip #9 planned. Mark each Delivery picked up when you collect it."]);
});

test("planning a trip with nothing ticked asks for a delivery, in the Trip form", async () => {
    const page = await moverOn("orders", {"/api/movers/v3/deliveries/": [delivery(12)]});
    const form = page.byId("v3-trip-form");
    await form.listeners.submit[0]({preventDefault() {}});
    assert.equal(form.querySelector("[data-result]").textContent, "Tick at least one Delivery to put on the Trip.");
});

test("Give back asks in a red dialog that names the Order and the Strike, and says what happened next to the list", async () => {
    let list = [delivery(12)];
    const page = await moverOn("orders/12", {
        "/api/movers/v3/deliveries/": () => ({data: list}),
        "POST /api/movers/v3/deliveries/12/release/": () => { list = []; return {data: {strike: true}}; },
    });
    button(page, "mine-list", /^Give back$/).click();
    await page.settle();
    assert.match(page.asked[0].title, /Give back Order #12 \(Tomato\)\?/);
    assert.match(page.asked[0].message, /records a Strike against you/);
    assert.equal(page.asked[0].tone, "danger");
    assert.equal(sent(page, "/release/").length, 1);
    assert.deepEqual(said(page, "mine-list", /given back/), ["Order #12 was given back. A Strike was recorded."]);
});

test("Giving back warns of a Strike from when the server says: Manila midnight, 24 hours before the Pickup Date", async () => {
    // The server's give_back action says from when giving it back brings a
    // Strike; the page keeps no rule of its own.
    const strikeFrom = Date.parse(serverActions("chosen", "mover").find((item) => item.action === "give_back").deadline.at);
    assert.equal(strikeFrom, Date.parse("2026-12-16T00:00:00+08:00"));
    const warned = async (now) => {
        const page = await moverOn("orders/12", {"/api/movers/v3/deliveries/": [delivery(12, {pickup_date: "2026-12-17"})]}, {now});
        button(page, "mine-list", /^Give back$/).click();
        await page.settle();
        return /records a Strike against you/.test(page.asked[0].message);
    };
    assert.equal(await warned(strikeFrom + 4 * 3600 * 1000), true);
    assert.equal(await warned(strikeFrom - 60 * 1000), false);
});

test("Drivers' phone numbers are tap-to-call", async () => {
    const page = await moverOn("drivers", {"/api/movers/drivers/": [{driver_id: 5, full_name: "Ana Cruz", phone_number: "+639171234567", licence_number: "N01"}]});
    const call = page.find("drivers", /./).find((node) => node.tagName === "A");
    assert.equal(call.href, "tel:+639171234567");
    assert.equal(call.textContent, "0917 123 4567");
});

// ---- Trips, Vehicles, Drivers and Profile (ticket 12) ----
const ANA = {driver_id: 5, full_name: "Ana Cruz", phone_number: "+639171234567", licence_number: "N01"};
const RICO = {driver_id: 6, full_name: "Rico Mendoza", phone_number: "+639170000000", licence_number: "N02"};
const ELF = {vehicle_id: 2, truck_model: "Isuzu Elf", plate_number: "NBC 1234", max_weight_capacity_kg: "1000.00", max_volume_capacity_m3: "12.00", body_type: 1, is_refrigerated: 0};
const VAN = {vehicle_id: 3, truck_model: "", plate_number: "NBC 5678", max_weight_capacity_kg: "500.00", max_volume_capacity_m3: "6.00", body_type: 1, is_refrigerated: 1};
const trip = (trip_id, fields) => ({trip_id, trip_status: 2, vehicle_id: 2, driver_id: 5, driver_name: "Ana Cruz", flow: "v3", eta: null, weight_utilization_pct: "2.00", order_ids: [], route_attribution: "© OpenStreetMap contributors", ...fields});
const texts = (page, id, pattern) => page.find(id, pattern).map((node) => node.textContent);

test("Trips read as run sheets, on the road first, without visiting Vehicles first", async () => {
    const page = await moverOn("trips", {
        "/api/movers/trips/": [trip(3, {trip_status: 3, order_ids: [11]}), trip(4, {order_ids: [12, 13]})],
        "/api/movers/v3/deliveries/": [delivery(12, {status: "picked_up", trip_id: 4}), delivery(13, {status: "picked_up", trip_id: 4, crop_name: "Rice"})],
        "/api/movers/vehicles/": [ELF],
        "/api/movers/drivers/": [ANA],
    });
    const headings = page.find("trips", /^(On the road|Planned|Completed)$/).filter((node) => node.tagName === "H2").map((node) => node.textContent);
    assert.deepEqual(headings, ["On the road", "Completed"]);
    const titles = page.find("trips", /^Trip #\d+$/).filter((node) => node.tagName === "H3").map((node) => node.textContent);
    assert.deepEqual(titles, ["Trip #4", "Trip #3"]);
    assert.ok(texts(page, "trips", /^NBC 1234 · Isuzu Elf$/).length);
    assert.ok(texts(page, "trips", /^40 kg of 1,000 kg$/).length);
    assert.ok(texts(page, "trips", /^Today$/).length);
    const stops = page.find("trips", /^Tomato · 20 kg|^Rice · 20 kg/).filter((node) => node.tagName === "A").map((node) => node.href);
    assert.deepEqual(stops, ["#orders/12", "#orders/13"]);
    // The Driver is a phone call away.
    assert.ok(page.find("trips", /./).some((node) => node.tagName === "A" && node.href === "tel:+639171234567"));
    assert.equal(page.find("trips", /load|%/).length, 0);
});

test("Suggest stop order asks the server and shows the suggestion, or why the order was kept (capstone ticket 13)", async () => {
    const planned = trip(4, {trip_status: 1, order_ids: [12, 13]});
    const route = {suggestion: true, estimate: true, total_km: "70.00", total_minutes: 70, stops: []};
    let trips = [planned];
    const page = await moverOn("trips", {
        "/api/movers/trips/": () => ({data: trips}),
        "/api/movers/v3/deliveries/": [delivery(12, {trip_id: 4}), delivery(13, {trip_id: 4, crop_name: "Rice"})],
        "/api/movers/vehicles/": [ELF],
        "/api/movers/drivers/": [ANA],
        "POST /api/movers/v3/trips/4/optimize/": () => {
            trips = [{...planned, order_ids: [13, 12], pickup_order_ids: [12, 13], route}];
            return {data: {...trips[0], optimized: true, optimize_detail: null}};
        },
    });
    button(page, "trips", /^Suggest stop order$/).click();
    await page.settle();
    assert.equal(sent(page, "/v3/trips/4/optimize/").length, 1);
    assert.equal(texts(page, "trips", /^Suggested stop order: 70 km, about 1 h 10 min of driving \(a suggestion, not counting stops\)$/).length, 1);
    assert.equal(texts(page, "trips", /^Pick up in this order$/).length, 1);

    trips = [planned];
    const kept = await moverOn("trips", {
        "/api/movers/trips/": () => ({data: trips}),
        "/api/movers/v3/deliveries/": [delivery(12, {trip_id: 4})],
        "POST /api/movers/v3/trips/4/optimize/": () => ({data: {...planned, optimized: false, optimize_detail: "Road travel times are unavailable right now, so your stop order was kept."}}),
    });
    button(kept, "trips", /^Suggest stop order$/).click();
    await kept.settle();
    assert.deepEqual(said(kept, "trips", /stop order was kept/), ["Road travel times are unavailable right now, so your stop order was kept."]);
});

test("the Trip form marks the Driver and Vehicle already on an active Trip, and picks a free pair", async () => {
    const page = await moverOn("orders/12", {
        "/api/movers/v3/deliveries/": [delivery(12)],
        "/api/movers/drivers/": [ANA, RICO],
        "/api/movers/vehicles/": [ELF, VAN],
        "/api/movers/trips/": [trip(4, {driver_id: 5, vehicle_id: 2})],
    });
    button(page, "mine-list", /^Add to a Trip$/).click();
    await page.settle();
    const form = page.byId("v3-trip-form");
    const options = (name) => form.elements[name].children.map((option) => [option.textContent, option.disabled]);
    assert.deepEqual(options("driver_id"), [["Ana Cruz · on Trip #4", true], ["Rico Mendoza", false]]);
    assert.deepEqual(options("vehicle_id"), [["NBC 1234 · Isuzu Elf · up to 1,000 kg · on Trip #4", true], ["NBC 5678 · up to 500 kg", false]]);
    assert.equal(form.elements.driver_id.value, "6");
    assert.equal(form.elements.vehicle_id.value, "3");
});

test("when every Driver is on an active Trip, the Trip form says so", async () => {
    const page = await moverOn("orders/12", {
        "/api/movers/v3/deliveries/": [delivery(12)],
        "/api/movers/drivers/": [ANA],
        "/api/movers/vehicles/": [ELF, VAN],
        "/api/movers/trips/": [trip(4, {driver_id: 5, vehicle_id: 2})],
    });
    button(page, "mine-list", /^Add to a Trip$/).click();
    await page.settle();
    assert.match(page.byId("v3-trip-form").querySelector("[data-result]").textContent, /^Every Driver is on an active Trip/);
});

test("Arrived (take photo) shows its progress and the Delivery's buttons wait, so a double tap sends once", async () => {
    let list = [delivery(14, {status: "picked_up", trip_id: 4})];
    const page = await moverOn("orders/14", {
        "/api/movers/v3/deliveries/": () => ({data: list}),
        "POST /api/movers/v3/deliveries/14/arrived/": () => { list = [{...list[0], status: "arrived"}]; return {data: {}}; },
    });
    let picked = 0, upload;
    page.window.ordersV3.pickImage = async () => { picked += 1; return {type: "image/jpeg", size: 10}; };
    page.window.ordersV3.uploadArrivalPhoto = () => new Promise((resolve) => { upload = resolve; });
    const arrived = button(page, "mine-list", /^Arrived \(take photo\)$/);
    arrived.click();
    await page.settle();
    assert.equal(arrived.disabled, true);
    assert.equal(arrived.textContent, "Sending the photo…");
    assert.equal(button(page, "mine-list", /^Message Buyer$/).disabled, true);
    arrived.click();
    await page.settle();
    assert.equal(picked, 1);
    upload("token-1");
    await page.settle();
    assert.deepEqual(sent(page, "/arrived/").map((request) => JSON.parse(request.body)), [{photo: "token-1"}]);
    assert.deepEqual(said(page, "mine-list", /arrived\./), ["Order #14 arrived. Your Delivery Fee is paid out once the Buyer pays."]);
});

test("Remove Vehicle is red and asks in a red dialog first; a Vehicle on an active Trip can't be removed", async () => {
    let list = [ELF, VAN];
    const page = await moverOn("vehicles", {
        "/api/movers/vehicles/": () => ({data: list}),
        "/api/movers/trips/": [trip(4, {vehicle_id: 2})],
        "DELETE /api/movers/vehicles/3/": () => { list = [ELF]; return {status: 204, data: null}; },
    });
    const removes = page.find("vehicles", /^Remove$/).filter((node) => node.tagName === "BUTTON");
    assert.equal(removes.length, 1, "only the free Vehicle has Remove");
    assert.match(removes[0].className, /is-danger/);
    assert.equal(page.find("vehicles", /^On Trip #4$/).length, 1);
    assert.ok(texts(page, "vehicles", /^Up to 500 kg · 6 m³/).length);
    removes[0].click();
    await page.settle();
    assert.equal(page.asked[0].title, "Remove Vehicle NBC 5678?");
    assert.equal(page.asked[0].tone, "danger");
    assert.equal(page.requests.filter((request) => request.method === "DELETE").length, 1);
    assert.equal(page.find("vehicles", /^NBC 5678$/).length, 0);
});

test("nothing is removed when the Mover keeps the Driver, and a Driver's licence is flagged when it has expired", async () => {
    const page = await moverOn("drivers", {
        "/api/movers/drivers/": [{...ANA, licence_expiry: "2020-01-31"}],
    }, {confirm: async () => false});
    assert.equal(page.find("drivers", /^Licence expired$/).length, 1);
    const remove = button(page, "drivers", /^Remove$/);
    assert.match(remove.className, /is-danger/);
    remove.click();
    await page.settle();
    assert.equal(page.asked[0].title, "Remove Driver Ana Cruz?");
    assert.equal(page.requests.filter((request) => request.method === "DELETE").length, 0);
});

test("adding a Driver sends once however often the button is tapped, and says so next to the form", async () => {
    let answer;
    const page = await moverOn("drivers", {"POST /api/movers/drivers/": () => new Promise((resolve) => { answer = resolve; })});
    const form = page.byId("driver-form");
    Object.assign(form.elements.full_name, {value: "Ana Cruz"});
    Object.assign(form.elements.phone_number, {value: "09171234567"});
    Object.assign(form.elements.licence_number, {value: "N01"});
    form.listeners.submit[0]({preventDefault() {}});
    form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.equal(sent(page, "/drivers/").length, 1);
    answer({status: 201, data: ANA});
    await page.settle();
    assert.equal(form.querySelector("[data-result]").textContent, "Driver added.");
});

test("a failed Payout on the Profile says what happened and what happens next", async () => {
    const page = await moverOn("profile", {
        "/api/movers/payouts/": {paid_out_total: 180.76, upcoming_total: 554.2, payouts: [
            {payout_id: 2, order_id: 2, amount: 554.2, status: "failed", status_label: "Failed", created_at: "2026-12-17T09:00:00Z", completed_at: null},
            {payout_id: 1, order_id: 1, amount: 180.76, status: "succeeded", status_label: "Paid out", created_at: "2026-12-16T09:00:00Z", completed_at: "2026-12-16T10:00:00Z"},
        ]},
        "/api/movers/strikes/": {count: 0, strikes: []},
    });
    assert.deepEqual(said(page, "mover-payout-alerts", /^GCash could not send/), ["GCash could not send ₱554.20 for Order #2. Farm to Home Staff check failed Payouts and send them again. If your Payout number below is wrong, change it now."]);
    assert.ok(texts(page, "mover-payout-totals", /^₱554\.20$/).length);
    assert.equal(page.find("mover-payout-list", /^Failed$/).length, 1);
    assert.equal(page.find("mover-payout-list", /^Paid out$/).length, 1);
});

test("Older Deliveries show the Trip form only while one still needs a Trip", async () => {
    const none = await moverOn("deliveries");
    assert.equal(none.byId("trip-plan").hidden, true);
    const some = await moverOn("deliveries", {"/api/movers/deliveries/": [{order_id: 2, reservation_status: "reserved", trip_id: null, quantity_kg: "10"}]});
    assert.equal(some.byId("trip-plan").hidden, false);
    assert.equal(some.find("deliveries", /^Needs a Trip$/).length, 1);
});

// The same Strikes card as the Buyer's Profile (ticket 18): a count badge,
// always shown, then each Strike with what happened, the day and its Order.
test("Profile Strikes read like the Buyer's: a badge, and each Strike with its reason, day, Order and Staff note", async () => {
    const payouts = {paid_out_total: 0, upcoming_total: 0, payouts: []};
    const none = await moverOn("profile", {"/api/movers/payouts/": payouts, "/api/movers/strikes/": {count: 0, strikes: []}});
    assert.equal(none.byId("strike-count").textContent, "No Strikes");
    assert.equal(none.byId("strike-count").hidden, false);
    assert.match(none.byId("strike-count").className, /tone-done/);
    assert.equal(none.find("strike-list", /Keep it up/).length, 0);
    const one = await moverOn("profile", {"/api/movers/payouts/": payouts, "/api/movers/strikes/": {count: 1, strikes: [
        {strike_id: 4, order_id: 12, reason: "late_release", reason_label: "Gave back late", note: "Called the Farm at 6 AM", created_at: "2026-12-16T02:00:00Z"},
    ]}});
    assert.equal(one.byId("strike-count").textContent, "1 Strike");
    assert.match(one.byId("strike-count").className, /tone-danger/);
    assert.equal(one.find("strike-list", /^Gave back late$/).filter((node) => node.tagName === "STRONG").length, 1);
    assert.deepEqual(one.find("strike-list", /^Order #12$/).filter((node) => node.tagName === "A").map((node) => node.href), ["#orders/12"]);
    assert.equal(one.find("strike-list", /^Staff note: Called the Farm at 6 AM$/).length, 1);
});

// Architecture ticket 07: each Strike says what to do now and offers a
// Strike Review once, within 30 days, as the Buyer's Profile does.
const NO_SHOW = {strike_id: 4, order_id: 12, reason: "no_show", reason_label: "Did not show up at the Farm", note: "Never came", next_step: "Collect each Delivery you choose at the Farm on its Pickup Date.", created_at: "2026-11-02T03:00:00Z", removed: false, review: null, can_ask_review: true, review_until: "2026-12-02T03:00:00Z"};
const NO_PAYOUTS = {paid_out_total: 0, upcoming_total: 0, payouts: []};

test("each Mover Strike shows what to do now and offers a review", async () => {
    const page = await moverOn("profile", {"/api/movers/payouts/": NO_PAYOUTS, "/api/movers/strikes/": {count: 1, strikes: [NO_SHOW]}});
    const [item] = page.byId("strike-list").children;
    assert.match(item.textContent, /What to do now: Collect each Delivery you choose at the Farm on its Pickup Date\./);
    assert.equal(page.within(item, /^This was a mistake\? Ask for a review$/).filter((node) => node.tagName === "BUTTON").length, 1);
});

test("the Mover asks for a review with a reason, then sees it was asked", async () => {
    let strikes = {count: 1, strikes: [NO_SHOW]};
    const page = await moverOn("profile", {
        "/api/movers/payouts/": NO_PAYOUTS,
        "/api/movers/strikes/": () => ({data: strikes}),
        "POST /api/movers/strikes/4/review/": (options) => {
            strikes = {...strikes, strikes: [{...NO_SHOW, can_ask_review: false, review: {state: "asked", reason: JSON.parse(options.body).reason, asked_at: "2026-11-03T03:00:00Z", reply: "", decided_at: null}}]};
            return {status: 201, data: strikes.strikes[0]};
        },
    });
    const [item] = page.byId("strike-list").children;
    const form = page.within(item, /./).find((node) => node.tagName === "FORM");
    assert.equal(form.hidden, true);
    page.within(item, /^This was a mistake\? Ask for a review$/).find((node) => node.tagName === "BUTTON").click();
    await page.settle();
    assert.equal(form.hidden, false);
    page.within(form, /^/).find((node) => node.tagName === "TEXTAREA").value = "  The Farm was closed.  ";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();

    assert.deepEqual(JSON.parse(sent(page, "/strikes/4/review/")[0].body), {reason: "The Farm was closed."});
    const [after] = page.byId("strike-list").children;
    assert.match(after.textContent, /Review asked on Nov 3, 2026/);
    assert.equal(page.within(after, /Ask for a review/).length, 0);
});

test("a Mover review with no reason is not sent, and a refusal shows by the form", async () => {
    const page = await moverOn("profile", {
        "/api/movers/payouts/": NO_PAYOUTS,
        "/api/movers/strikes/": {count: 1, strikes: [NO_SHOW]},
        "POST /api/movers/strikes/4/review/": () => ({status: 409, data: {detail: "You already asked for a review of this Strike."}}),
    });
    const [item] = page.byId("strike-list").children;
    const form = page.within(item, /./).find((node) => node.tagName === "FORM");
    const reason = page.within(form, /^/).find((node) => node.tagName === "TEXTAREA");
    await form.listeners.submit[0]({preventDefault() {}});
    assert.equal(sent(page, "/review/").length, 0);
    assert.match(form.textContent, /Tell Staff why you think this Strike was a mistake\./);
    reason.value = "Closed";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.match(form.textContent, /You already asked for a review of this Strike\./);
});

test("a removed Mover Strike no longer counts, and a kept one shows Staff's reply", async () => {
    const removed = {...NO_SHOW, strike_id: 5, removed: true, can_ask_review: false, review: {state: "removed", reason: "x", asked_at: "2026-11-03T03:00:00Z", reply: "", decided_at: "2026-11-04T03:00:00Z"}};
    const kept = {...NO_SHOW, can_ask_review: false, review: {state: "kept", reason: "x", asked_at: "2026-11-03T03:00:00Z", reply: "The Farmer waited all morning.", decided_at: "2026-11-04T03:00:00Z"}};
    const page = await moverOn("profile", {"/api/movers/payouts/": NO_PAYOUTS, "/api/movers/strikes/": {count: 1, strikes: [removed, kept]}});
    assert.equal(page.byId("strike-count").textContent, "1 Strike");
    const [first, second] = page.byId("strike-list").children;
    assert.match(first.textContent, /Removed after review/);
    assert.doesNotMatch(first.textContent, /What to do now/);
    assert.match(second.textContent, /Kept: The Farmer waited all morning\./);
});

// Ticket 18: the Mover's questions and notes name the Buyer and the Farmer.
test("Picked up and Arrived name the Buyer and the Farmer instead of their roles", async () => {
    const named = delivery(14, {status: "picked_up", trip_id: 4, buyer_name: "Reyes Grocery", farmer_name: "Ana Dela Cruz"});
    const ready = delivery(13, {trip_id: 4, buyer_name: "Reyes Grocery", farmer_name: "Ana Dela Cruz"});
    const page = await moverOn("orders/13", {
        "/api/movers/v3/deliveries/": [ready, named],
        "POST /api/movers/v3/deliveries/13/picked-up/": () => ({data: {}}),
    });
    button(page, "mine-list", /^Picked up$/).click();
    await page.settle();
    assert.equal(page.asked[0].message, "Do this once the produce is on your Vehicle at the Farm. Reyes Grocery and Ana Dela Cruz are told.");
    assert.deepEqual(said(page, "mine-list", /on the road/), ["Order #13 is on the road. Mark it arrived with a photo at Reyes Grocery."]);
});

// Capstone ticket 09: Open Delivery filters, started from the Mover's saved defaults.
const NO_FILTERS = {max_km: null, max_km_to_pickup: null, max_km_from_dropoff: null, pickup_from: null, pickup_to: null, min_kg: null, max_kg: null, min_lead_days: null, max_lead_days: null, fits_my_vehicles: null, sort: null};
const openAsked = (page) => page.requests.filter((request) => request.method === "GET" && request.url.startsWith("/api/movers/open-deliveries/") && !request.url.includes("/filters/") && !request.url.includes("/groups/"))
    .map((request) => Object.fromEntries(new URLSearchParams(request.url.split("?")[1] || "")));
const submit = async (page) => { page.byId("open-filters").listeners.submit[0]({preventDefault() {}}); await page.settle(); };

test("Open Deliveries start from the Mover's saved filters and ask for them", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/filters/": {...NO_FILTERS, max_km_to_pickup: 25, min_kg: 100, sort: "-fee"},
    });
    const form = page.byId("open-filters");
    assert.equal(form.elements.sort.value, "-fee");
    assert.equal(form.elements.max_km_to_pickup.value, "25");
    assert.equal(form.elements.min_kg.value, "100");
    assert.equal(form.elements.max_km.value, "");
    assert.deepEqual(openAsked(page).at(-1), {sort: "-fee", max_km_to_pickup: "25", min_kg: "100"});
    // One filter is behind "Filters", and its count says so.
    assert.equal(page.byId("open-filters-count").textContent, "1");
    assert.equal(page.byId("open-filters-count").hidden, false);
});

test("a changed filter asks again, and Save as my defaults saves what is shown", async () => {
    const page = await moverOn("open", {
        "PUT /api/movers/open-deliveries/filters/": (options) => ({data: {...NO_FILTERS, ...JSON.parse(options.body)}}),
    });
    assert.deepEqual(openAsked(page).at(-1), {});
    const form = page.byId("open-filters");
    form.elements.max_kg.value = "300";
    form.elements.min_lead_days.value = " 2 ";
    await submit(page);
    assert.deepEqual(openAsked(page).at(-1), {max_kg: "300", min_lead_days: "2"});
    page.byId("open-filters-save").click();
    await page.settle();
    const saved = page.requests.filter((request) => request.method === "PUT");
    assert.equal(saved.length, 1);
    assert.deepEqual(JSON.parse(saved[0].body), {max_kg: "300", min_lead_days: "2"});
    assert.match(page.byId("open-filters-result").textContent, /^Saved/);
});

test("a refused filter says which one and why, next to the filters", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/filters/": NO_FILTERS,
        "/api/movers/open-deliveries/?max_km_to_pickup=20": () => ({status: 400, data: {max_km_to_pickup: ["Your company address has no map pin."]}}),
    });
    page.byId("open-filters").elements.max_km_to_pickup.value = "20";
    await submit(page);
    assert.equal(page.byId("open-filters-result").textContent, "Pickup within (km): Your company address has no map pin.");
    assert.equal(page.byId("banner").hidden, true);
});

test("Clear all empties the filters and shows every Open Delivery, and an empty filtered list says so", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/filters/": {...NO_FILTERS, max_km: 10},
        "/api/movers/open-deliveries/?max_km=10": [],
        "/api/movers/open-deliveries/": [openDelivery(4)],
    });
    assert.match(page.byId("open-filters-result").textContent, /^No Open Deliveries match these filters/);
    page.byId("open-filters-clear").click();
    await page.settle();
    assert.equal(page.byId("open-filters").elements.max_km.value, "");
    assert.deepEqual(openAsked(page).at(-1), {});
    assert.equal(page.byId("open-filters-result").textContent, "");
    assert.equal(page.byId("open-filters-count").hidden, true);
});

// Consolidation Groups (capstone ticket 10): suggested groups above the
// single Open Deliveries, each chosen whole.
const GROUP = {
    order_ids: [4, 5], deliveries: [openDelivery(4), openDelivery(5, {crop_name: "Rice", weight_kg: "30.00"})],
    total_kg: "50.00", total_delivery_fee: "361.52", pickup_from: day(0), pickup_to: day(2), window_days: 3,
    pickup_areas: [{municipality_city: "Arayat", province: "Pampanga"}], dropoff_area: {municipality_city: "Malolos", province: "Bulacan"},
};

test("Consolidation Groups show above the single Open Deliveries, labelled as suggestions", async () => {
    const page = await moverOn("open", {"/api/movers/open-deliveries/groups/": [GROUP]});
    assert.equal(page.byId("open-groups").hidden, false);
    assert.equal(page.find("open-groups", /^Suggested group: 2 Deliveries · 50 kg$/).length, 1);
    assert.equal(page.find("open-groups", /^Arayat, Pampanga → Malolos, Bulacan$/).length, 1);
    assert.equal(page.find("open-groups", /^₱361\.52 in Delivery Fees$/).length, 1);
    assert.equal(page.find("open-groups", /^#5 Rice · 30 kg/).length, 1);
    assert.ok(page.find("open-groups", /suggestion/).length);
    const none = await moverOn("open");
    assert.equal(none.byId("open-groups").hidden, true);
});

test("Choose all asks first, sends the group's Orders and opens Mine", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/groups/": [GROUP],
        "POST /api/movers/open-deliveries/groups/choose/": () => ({status: 201, data: {deliveries: GROUP.deliveries}}),
        "/api/movers/v3/deliveries/": GROUP.deliveries,
    });
    button(page, "open-groups", /^Choose all 2$/).click();
    await page.settle();
    assert.equal(page.asked.length, 1);
    assert.match(page.asked[0].title, /Choose all 2 Deliveries/);
    assert.match(page.asked[0].message, /Strike/);
    const posts = sent(page, "/open-deliveries/groups/choose/");
    assert.equal(posts.length, 1);
    assert.deepEqual(JSON.parse(posts[0].body), {order_ids: [4, 5]});
    assert.equal(page.hash(), "#orders/4");
    assert.deepEqual(said(page, "mine-list", /^You chose/), ["You chose Orders #4 and #5 as one group. Put them on a Trip before you collect them."]);
});

test("a group another Mover took part of says so beside the group, and nothing is chosen", async () => {
    const detail = "Order #5 is no longer open: another Mover may have chosen it first. Nothing was chosen; choose the rest again as a group or one by one.";
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/groups/": [GROUP],
        "POST /api/movers/open-deliveries/groups/choose/": () => ({status: 409, data: {detail, unavailable_order_ids: [5]}}),
    });
    button(page, "open-groups", /^Choose all 2$/).click();
    await page.settle();
    assert.deepEqual(said(page, "open-groups", /^Order #5 is no longer open/), [detail]);
    assert.equal(page.byId("banner").hidden, true);
    assert.equal(page.hash(), "#open");
});

test("a Ready Load is marked, and a lighter group says how many kg it still needs (capstone ticket 11)", async () => {
    const ready = {...GROUP, ready: true, threshold_kg: "50.00", kg_to_threshold: "0"};
    const light = {...GROUP, order_ids: [6, 7], ready: false, threshold_kg: "1000.00", kg_to_threshold: "950.00"};
    const page = await moverOn("open", {"/api/movers/open-deliveries/groups/": [ready, light]});
    assert.equal(page.find("open-groups", /^Ready Load$/).length, 1);
    assert.equal(page.find("open-groups", /^Needs 950 kg more to be a Ready Load \(1,000 kg\)$/).length, 1);
    assert.ok(button(page, "open-groups", /^Choose all 2$/), "a lighter group can still be chosen");
});

// Capstone ticket 34: which of the Mover's Vehicles an Open Delivery or a
// group fits, and the "fits one of my vehicles" filter.
const fit = (vehicle_id, name, cap, load) => ({vehicle_id, name, plate_number: "NBC 1234", max_weight_capacity_kg: cap, load_kg: load});

test("an open Open Delivery says which of the Mover's Vehicles it fits", async () => {
    const open = [
        openDelivery(4, {weight_kg: "820.00", fits_vehicles: [fit(2, "Elf truck", "1000.00", "820.00")]}),
        openDelivery(5, {weight_kg: "20.00", fits_vehicles: [fit(3, "L300", "500.00", "20.00"), fit(2, "Elf truck", "1000.00", "20.00")]}),
        openDelivery(6, {weight_kg: "1200.00", fits_vehicles: []}),
        openDelivery(7),
    ];
    const said = async (orderId) => {
        const page = await moverOn(`open/${orderId}`, {"/api/movers/open-deliveries/": open});
        return page.find("open-list", /^Fits/).map((node) => node.textContent);
    };
    assert.deepEqual(await said(4), ["Fits your Elf truck: 820 kg of 1,000 kg"]);
    assert.deepEqual(await said(5), ["Fits your L300: 20 kg of 500 kg, and 1 more of your Vehicles"]);
    assert.deepEqual(await said(6), ["Fits none of your Vehicles"]);
    // An older server sends no fits_vehicles: nothing is said.
    assert.deepEqual(await said(7), []);
});

test("a group says which of the Mover's Vehicles it fits as one load", async () => {
    const fits = {...GROUP, fits_vehicles: [fit(2, "Elf truck", "1000.00", "50.00")]};
    const none = {...GROUP, order_ids: [6, 7], fits_vehicles: []};
    const page = await moverOn("open", {"/api/movers/open-deliveries/groups/": [fits, none]});
    assert.equal(page.find("open-groups", /^Fits your Elf truck: 50 kg of 1,000 kg$/).length, 1);
    assert.equal(page.find("open-groups", /^Fits none of your Vehicles$/).length, 1);
});

test("Fits one of my Vehicles starts from the saved filters, asks the API and is saved", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/filters/": {...NO_FILTERS, fits_my_vehicles: true},
        "PUT /api/movers/open-deliveries/filters/": (options) => ({data: {...NO_FILTERS, ...JSON.parse(options.body)}}),
    });
    assert.equal(page.byId("open-filters").elements.fits_my_vehicles.value, "true");
    assert.deepEqual(openAsked(page).at(-1), {fits_my_vehicles: "true"});
    assert.equal(page.byId("open-filters-count").textContent, "1");
    page.byId("open-filters-save").click();
    await page.settle();
    const saved = page.requests.filter((request) => request.method === "PUT");
    assert.deepEqual(JSON.parse(saved[0].body), {fits_my_vehicles: "true"});
});
