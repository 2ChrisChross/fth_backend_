// The Mover dashboard (UI refresh ticket 11), run in a fake page: Home,
// Open Deliveries and the Mover's own Deliveries ("Mine") in look D, the
// Trip dialog, and the old Deliveries tab shown only when it is used.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const SCRIPTS = ["shared/static/shared/format.js", "shared/static/shared/orders_v3.js", "shared/static/shared/orders_list.js", "movers/static/movers/dashboard.js"];
const DAY = 86400000;
// A calendar day in Manila, `days` from today, as the API sends it.
const day = (days = 0) => new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Manila"}).format(new Date(Date.now() + days * DAY));
const blank = {barangay: "", municipality_city: "", province: ""};
const ARAYAT = {barangay: "San Juan", municipality_city: "Arayat", province: "Pampanga"};
const MALOLOS = {...blank, municipality_city: "Malolos", province: "Bulacan"};
const FARM = {street_address: "Purok 3", ...ARAYAT, gps_coordinates: "15.1500,120.7700"};
const SHOP = {street_address: "12 Rizal St", ...MALOLOS, gps_coordinates: null};

const delivery = (order_id, fields) => ({
    order_id, delivery_id: order_id, status: "accepted", trip_id: null, crop_name: "Tomato", weight_kg: "20.00", pickup_date: day(0),
    delivery_fee: "180.76", distance_km: "21.96", pickup_area: ARAYAT, dropoff_area: MALOLOS,
    pickup_address: FARM, dropoff_address: SHOP, buyer_id: 7, farmer_id: 9, ...fields,
});

async function moverOn(hash, answers = {}, {confirm = async () => true} = {}) {
    const asked = [];
    const page = loadPage({
        hash,
        body: {api: "/api/movers", login: "/movers/login/"},
        scripts: SCRIPTS,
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
        "/api/movers/open-deliveries/": [delivery(30, {open: true})],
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
            {...delivery(3), pickup_area: blank, dropoff_area: null, crop_name: "Rice", weight_kg: "50"},
            {...delivery(4), crop_name: "Corn"},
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
        "/api/movers/open-deliveries/": [{...delivery(4), status: undefined}],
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
    const page = await moverOn("open/4", {"/api/movers/open-deliveries/": [delivery(4)]}, {confirm: async () => false});
    button(page, "open-list", /^Choose this delivery$/).click();
    await page.settle();
    assert.equal(sent(page, "/choose/").length, 0);
});

test("a Delivery someone else chose first says so next to the button", async () => {
    const page = await moverOn("open/4", {
        "/api/movers/open-deliveries/": [delivery(4)],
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
    assert.ok(button(page, "mine-list", /^Add to trip$/).className.includes("is-primary"));
    // On a phone the open Delivery fills the screen, with a way back.
    assert.ok(button(page, "mine-list", /^All deliveries$/));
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

test("Add to trip opens the Trip form with that Delivery ticked, and Create trip puts it on a Trip", async () => {
    const page = await moverOn("orders/12", {
        "/api/movers/v3/deliveries/": [delivery(12), delivery(13)],
        "/api/movers/drivers/": [{driver_id: 5, full_name: "Ana Cruz", phone_number: "+639171234567", licence_number: "N01"}],
        "/api/movers/vehicles/": [{vehicle_id: 2, truck_model: "Isuzu Elf", plate_number: "NBC 1234", max_weight_capacity_kg: "1000"}],
        "POST /api/movers/v3/trips/": () => ({status: 201, data: {trip_id: 9}}),
    });
    button(page, "mine-list", /^Add to trip$/).click();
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

test("Drivers' phone numbers are tap-to-call", async () => {
    const page = await moverOn("drivers", {"/api/movers/drivers/": [{driver_id: 5, full_name: "Ana Cruz", phone_number: "+639171234567", licence_number: "N01"}]});
    const call = page.find("drivers", /./).find((node) => node.tagName === "A");
    assert.equal(call.href, "tel:+639171234567");
    assert.equal(call.textContent, "0917 123 4567");
});

test("Trips name the Vehicle by plate without visiting Vehicles first", async () => {
    const page = await moverOn("trips", {
        "/api/movers/trips/": [{trip_id: 1, trip_status: 2, vehicle_id: 2, driver_name: "Ana Cruz", order_ids: [3], flow: "v3"}],
        "/api/movers/vehicles/": [{vehicle_id: 2, truck_model: "Isuzu Elf", plate_number: "NBC 1234", max_weight_capacity_kg: "1000"}],
    });
    assert.equal(page.find("trips", /^Driver: Ana Cruz · Vehicle: Isuzu Elf \(NBC 1234\) · load \?%$/).length, 1);
});
