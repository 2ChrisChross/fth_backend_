const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const blank = {barangay: "", municipality_city: "", province: ""};

async function moverOn(hash, answers) {
    const page = loadPage({
        hash,
        body: {api: "/api/movers", login: "/movers/login/"},
        scripts: ["shared/static/shared/orders_v3.js", "movers/static/movers/dashboard.js"],
        api: async (url) => ({data: url in answers ? answers[url] : url === "/api/movers/me/" ? {user_id: 3} : []}),
    });
    await page.settle();
    return page;
}

const lines = (page, id, pattern) => page.find(id, pattern).filter((node) => node.tagName === "P").map((node) => node.textContent);

test("Open deliveries show From and To areas, or Not set when blank", async () => {
    const page = await moverOn("open", {
        "/api/movers/open-deliveries/": [
            {order_id: 3, crop_name: "Rice", weight_kg: "50", pickup_area: blank, dropoff_area: null},
            {order_id: 4, crop_name: "Corn", weight_kg: "20", pickup_area: {barangay: "San Juan", municipality_city: "Arayat", province: "Pampanga"}, dropoff_area: {...blank, municipality_city: "Malolos", province: "Bulacan"}},
        ],
    });
    assert.deepEqual(lines(page, "open-deliveries", /^(From|To):/), [
        "From: Not set", "To: Not set",
        "From: San Juan, Arayat, Pampanga", "To: Malolos, Bulacan",
    ]);
});

test("Trips name the Vehicle by plate without visiting Vehicles first", async () => {
    const page = await moverOn("trips", {
        "/api/movers/trips/": [{trip_id: 1, trip_status: 2, vehicle_id: 2, driver_name: "Ana Cruz", order_ids: [3], flow: "v3"}],
        "/api/movers/vehicles/": [{vehicle_id: 2, truck_model: "Isuzu Elf", plate_number: "NBC 1234", max_weight_capacity_kg: "1000"}],
    });
    assert.deepEqual(lines(page, "trips", /Vehicle:/), ["Driver: Ana Cruz · Vehicle: Isuzu Elf (NBC 1234) · load ?%"]);
});

test("planning a trip with nothing selected asks for a delivery, not a paid one", async () => {
    const page = await moverOn("chosen", {});
    const form = page.byId("v3-trip-form");
    await form.listeners.submit[0]({preventDefault() {}});
    assert.equal(form.querySelector("[data-result]").textContent, "Select at least one delivery to put on the trip.");
});
