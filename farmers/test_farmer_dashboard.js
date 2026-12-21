// The Farmer's Home and Orders pages (UI refresh ticket 09), run in the fake
// page from shared/fake_page.js.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");
// What the Farmer may do with each Order is what the server sends
// (architecture ticket 01): the Available Actions the server gave the Farmer
// for a case (shared/test_data, written by businesses/test_order_fixtures.py).
const {actions: serverActions} = require("../shared/test_data/fixtures.js");
const serverSent = (name) => serverActions(name, "farmer");

const SCRIPTS = [
    "shared/static/shared/format.js", "shared/static/shared/orders_v3.js", "shared/static/shared/orders_list.js",
    "farmers/static/farmers/farmer_page.js", "farmers/static/farmers/order_wording.js", "farmers/static/farmers/orders_web.js",
];
const ORDER = {fulfilment: "mover", farm_name: "Dela Cruz Farm", buyer_id: 7, history: [], is_preorder: false, listing_id: 3};
const PROPOSED = {...ORDER, order_id: 15, status: "proposed", actions: serverSent("proposed"), crop_name: "Cabbage", quantity_kg: "5.00", agreed_price_per_kg: "50.00", produce_total: "250.00", delivery_fee: "120.00", total: "370.00", buyer_record: {completed_orders: 2, strikes: 0}};
const PICKUP = {...ORDER, order_id: 12, status: "accepted", actions: serverSent("pickup"), fulfilment: "buyer_pickup", crop_name: "Tomato", quantity_kg: "20.00", agreed_price_per_kg: "40.00", produce_total: "800.00", delivery_fee: "0.00", total: "800.00", pickup_date: "2026-12-19"};
const DELIVERS = {...ORDER, order_id: 14, status: "accepted", actions: serverSent("farmer_delivers"), fulfilment: "farmer_delivers", crop_name: "Eggplant", quantity_kg: "10.00", agreed_price_per_kg: "60.00", produce_total: "600.00", delivery_fee: "150.00", total: "750.00", pickup_date: "2026-12-20"};
const ON_THE_ROAD = {...DELIVERS, order_id: 16, status: "picked_up", actions: serverSent("farmer_delivers_picked_up")};
const DONE = {...ORDER, order_id: 9, status: "completed", actions: serverSent("completed"), crop_name: "Okra", quantity_kg: "25.00", agreed_price_per_kg: "40.00", produce_total: "1000.00", delivery_fee: "180.00", total: "1180.00", pickup_date: "2026-12-10"};
const MONEY = {
    paid_out_total: "20000.00", upcoming_total: "800.00",
    payouts: [{payout_id: 1, order_id: 9, kind: "farmer", kind_label: "Farmer", amount: "1000.00", status: "succeeded", status_label: "Paid out", created_at: "2026-12-10T03:00:00Z", completed_at: "2026-12-10T04:00:00Z"}],
};

async function farmerAt(hash, {items = [PROPOSED, PICKUP, DELIVERS, ON_THE_ROAD, DONE], answer = true} = {}) {
    const asked = [];
    const page = loadPage({
        scripts: SCRIPTS,
        hash,
        body: {api: "/api/farmers"},
        look: {confirm: async (options) => { asked.push(options); return answer; }},
        api: async (url, options) => {
            if (url === "/api/farmers/v3/orders/") return {data: items};
            if (url === "/api/farmers/payouts/") return {data: MONEY};
            if (options.method === "POST") return {data: {}};
            return {data: {}};
        },
    });
    await page.settle();
    return {page, asked, posts: (path) => page.requests.filter((request) => request.method === "POST" && request.url.endsWith(path))};
}
const button = (page, id, label) => page.find(id, label).find((node) => node.tagName === "BUTTON");

test("a link to orders/<order_id> opens the Orders page with that Order open", async () => {
    const {page} = await farmerAt("orders/12");
    assert.equal(page.find("farmer-orders", /^Order #12 from Dela Cruz Farm$/).length, 1);
    assert.equal(page.find("farmer-orders", /^Order #15 from/).length, 0);
    assert.ok(button(page, "farmer-orders", /^All orders$/), "a phone has a way back to the list");
});

test("each Order row shows what the Farmer gets, and the open Order the Buyer's record", async () => {
    const {page} = await farmerAt("orders/15");
    const row = page.find("farmer-orders", /^Cabbage · 5 kg/).find((node) => node.tagName === "BUTTON");
    assert.match(row.textContent, /₱250\.00/, "the row shows the produce");
    assert.doesNotMatch(row.textContent, /₱370\.00/, "not the Buyer's total with the Delivery Fee");
    assert.equal(page.find("farmer-orders", /^2 Completed Orders · No Strikes$/).length, 1);
    assert.equal(page.find("farmer-orders", /^₱250\.00 when the Buyer pays$/).length, 1);
});

test("Home lists proposals to accept and Orders to hand over, each linking to the Order", async () => {
    const {page} = await farmerAt("home");
    const links = (id) => page.find(id, /./).filter((node) => node.tagName === "A").map((node) => node.href);
    assert.deepEqual(links("home-proposals"), ["#orders/15"]);
    assert.deepEqual(links("home-handover"), ["#orders/12", "#orders/14", "#orders/16"]);
    assert.equal(page.find("home-proposals", /^Accept or decline$/).length, 1);
    assert.equal(page.find("home-handover", /^Buyer collects [^₱]+$/).length, 1);
    assert.equal(page.find("home-handover", /^#12 · Pickup (today|tomorrow|yesterday|[A-Z][a-z]{2}, [A-Z][a-z]{2} \d+(, \d{4})?)$/).length, 1, "a relative day is lower case mid-line");
});

test("Home says so when nothing needs the Farmer", async () => {
    const {page} = await farmerAt("home", {items: [DONE]});
    const items = (id, pattern) => page.find(id, pattern).filter((node) => node.tagName === "LI");
    assert.equal(items("home-proposals", /^No proposals waiting\.$/).length, 1);
    assert.equal(items("home-handover", /^Nothing to hand over\.$/).length, 1);
});

test("Home shows the money once: Paid out and On the way", async () => {
    const {page} = await farmerAt("home");
    assert.equal(page.find("home-money", /^₱20,000\.00$/).length, 1);
    assert.equal(page.find("home-money", /^₱800\.00$/).length, 1);
    assert.equal(page.find("home-money", /^Paid out$/).length, 1);
    assert.equal(page.find("home-money", /^On the way$/).length, 1);
});

test("Accept opens the Pickup Date dialog and tells the Farmer the Buyer pays on receipt", async () => {
    const {page, posts} = await farmerAt("orders/15");
    button(page, "farmer-orders", /^Accept$/).click();
    await page.settle();
    assert.equal(page.byId("accept-dialog").open, true);
    assert.equal(page.byId("accept-summary").textContent, "Order #15 (Cabbage): 5 kg at ₱50.00 per kg (₱250.00). A Mover delivers.");
    page.byId("accept-form").elements.pickup_date.value = "2026-12-20";
    await page.byId("accept-form").listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.equal(posts("/accept/").length, 1);
    assert.equal(page.find("banner", /^Order #15 accepted\. The Buyer pays once they have the produce\.$/).length, 1);
    assert.ok(button(page, "banner", /^×$/), "the message can be closed");
});

test("Decline opens its own dialog and declines only when sent", async () => {
    const {page, posts} = await farmerAt("orders/15");
    button(page, "farmer-orders", /^Decline$/).click();
    await page.settle();
    assert.equal(page.byId("decline-dialog").open, true);
    assert.equal(posts("/decline/").length, 0);
    await page.byId("decline-form").listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.equal(posts("/decline/").length, 1);
});

for (const [name, hash, label, pattern] of [
    ["Picked up", "orders/14", /^Picked up: I'm setting off$/, /Order #14/],
    ["Buyer collected", "orders/12", /^Buyer collected it$/, /Order #12/],
]) {
    test(`${name} asks in a proper dialog that names the Order, and acts only when confirmed`, async () => {
        const no = await farmerAt(hash, {answer: false});
        button(no.page, "farmer-orders", label).click();
        await no.page.settle();
        assert.equal(no.asked.length, 1);
        assert.match(no.asked[0].title, pattern);
        assert.equal(no.asked[0].tone, "primary");
        assert.equal(no.posts("/picked-up/").length, 0);

        const yes = await farmerAt(hash, {answer: true});
        button(yes.page, "farmer-orders", label).click();
        await yes.page.settle();
        assert.equal(yes.posts("/picked-up/").length, 1);
    });
}

test("while the arrival photo uploads, Arrived says so and the Order's other buttons wait (code review P5)", async () => {
    const {page} = await farmerAt("orders/16", {answer: true});
    let finish;
    page.window.ordersV3.pickImage = async () => ({type: "image/jpeg", size: 10});
    page.window.ordersV3.uploadArrivalPhoto = () => new Promise((resolve) => { finish = resolve; });
    const arrived = button(page, "farmer-orders", /^Arrived \(take photo\)$/);
    const other = button(page, "farmer-orders", /^Message Buyer$/);
    arrived.click();
    await page.settle();
    assert.equal(arrived.textContent, "Sending the photo…");
    assert.equal(arrived.disabled, true);
    assert.equal(other.disabled, true, "a double tap can't send twice");
    finish("token");
    await page.settle();
    assert.equal(other.disabled, false);
});

test("Arrived asks first, naming the Order and the photo it needs", async () => {
    const {page, asked, posts} = await farmerAt("orders/16", {answer: false});
    button(page, "farmer-orders", /^Arrived \(take photo\)$/).click();
    await page.settle();
    assert.equal(asked.length, 1);
    assert.match(asked[0].title, /Order #16/);
    assert.match(asked[0].message, /photo/);
    assert.equal(posts("/arrived/").length, 0);
});

// Ticket 18: the Farmer's questions name the Buyer, as the Orders page does.
test("Collected asks about the Buyer by name and says who is asked to pay", async () => {
    const named = {...PICKUP, buyer_name: "Reyes Grocery"};
    const {page, asked} = await farmerAt("orders/12", {items: [named], answer: false});
    button(page, "farmer-orders", /^Reyes Grocery collected it$/).click();
    await page.settle();
    assert.match(asked[0].title, /^Did Reyes Grocery collect Order #12/);
    assert.match(asked[0].message, /^Reyes Grocery is then asked to pay/);
});

// Group pooling (capstone ticket 12): counts only, and the shared-pickup choice.
// The pooling window is drawn relative to today (Manila days), so the dates
// are too: a fixed date turns into "yesterday" once the calendar passes it.
const manilaDay = (offset) => new Date(Date.now() + offset * 86400000).toLocaleDateString("en-CA", {timeZone: "Asia/Manila"});
const POOLED = {...ORDER, order_id: 18, status: "accepted", actions: serverSent("accepted"), crop_name: "Squash", quantity_kg: "20.00", agreed_price_per_kg: "30.00", produce_total: "600.00", delivery_fee: "150.00", total: "750.00", pickup_date: manilaDay(0),
    open_to_shared_pickup: false,
    pooling: {nearby_farms: 3, total_kg: "120.00", window_start: manilaDay(0), window_end: manilaDay(2), dropoff_area: {municipality_city: "San Fernando", province: "Pampanga"}}};

test("an Order a Mover carries says how many nearby Farms ship to the same town, and the Farmer can offer a shared pickup", async () => {
    const {page} = await farmerAt("orders/18", {items: [POOLED]});
    const [line] = page.find("farmer-orders", /^3 nearby Farms are shipping 120 kg to San Fernando, Pampanga/).filter((node) => node.tagName === "P");
    assert.ok(line, "the pooling line is shown");
    assert.match(line.textContent, /between today and \S.*\.$/);
    assert.ok(page.find("farmer-orders", /never shows which Farms/).length);
    // Capstone ticket 28: the owner's words, never a promise.
    assert.ok(page.find("farmer-orders", /^Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner\.$/).length);
    assert.equal(page.find("farmer-orders", /will be picked up|faster/).length, 0);
    button(page, "farmer-orders", /^I'm open to a shared pickup$/).click();
    await page.settle();
    const put = page.requests.filter((request) => request.method === "PUT" && request.url.endsWith("/v3/orders/18/shared-pickup/"));
    assert.equal(put.length, 1);
    assert.deepEqual(JSON.parse(put[0].body), {open_to_shared_pickup: true});
});

test("no pooling, no panel line; Orders the Farmer or Buyer carries have no shared-pickup choice", async () => {
    const {page} = await farmerAt("orders/18", {items: [{...POOLED, pooling: null, open_to_shared_pickup: true}]});
    assert.equal(page.find("farmer-orders", /nearby Farms? (is|are) shipping/).length, 0);
    assert.ok(button(page, "farmer-orders", /^Not open to a shared pickup$/));
    const other = await farmerAt("orders/14");
    assert.equal(other.page.find("farmer-orders", /shared pickup/).length, 0);
});
