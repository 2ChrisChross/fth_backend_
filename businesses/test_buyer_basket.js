// The Buyer's selection (capstone ticket 07): Listings from several Farms,
// each quoted, proposed together through v3/orders/batch/. Run in the fake
// page from shared/fake_page.js.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const SCRIPTS = ["shared/static/shared/format.js", "shared/static/shared/orders_v3.js", "shared/static/shared/orders_list.js", "businesses/static/businesses/dashboard.js"];
const TOMATO = {listing_id: 5, crop_name: "Tomato", farm_name: "Sunrise Farm", price_per_kg: "40.00", available_stock_kg: "100", farmer_id: 9};
const SQUASH = {listing_id: 6, crop_name: "Squash", farm_name: "Hilltop Farm", price_per_kg: "30.00", available_stock_kg: "50", farmer_id: 8};
const quoteFor = (url) => {
    const params = new URLSearchParams(url.split("?")[1]);
    const kg = Number(params.get("quantity_kg")), price = Number(params.get("agreed_price_per_kg"));
    const produce = kg * price;
    return {quantity_kg: kg.toFixed(2), agreed_price_per_kg: price.toFixed(2), fulfilment: "mover", produce_total: produce.toFixed(2), delivery_fee: "100.00", distance_km: "30.00", total: (produce + 100).toFixed(2)};
};

async function buyerWith(batchAnswer) {
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "marketplace",
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/listings/") return {data: [TOMATO, SQUASH]};
            if (url.includes("/quote/?")) return {data: quoteFor(url)};
            if (url === "/api/businesses/v3/orders/batch/") return batchAnswer(JSON.parse(options.body));
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    return page;
}
const listingButton = (page, crop) => page.find("listings", new RegExp(`^${crop}`)).filter((node) => node.tagName === "ARTICLE").flatMap((card) => page.within(card, /^Order$/)).find((node) => node.tagName === "BUTTON");
async function select(page, crop, kg) {
    listingButton(page, crop).click();
    await page.settle();
    page.byId("order-form").elements.quantity_kg.value = kg;
    page.byId("add-to-basket").click();
    await page.settle();
}
const batches = (page) => page.requests.filter((request) => request.url === "/api/businesses/v3/orders/batch/");

test("the selection quotes each item from its own Farm and the total", async () => {
    const page = await buyerWith(() => ({status: 201, data: {orders: [], total: "0.00"}}));
    assert.equal(page.byId("basket").hidden, true, "no selection, no card");
    await select(page, "Tomato", "10");
    await select(page, "Squash", "20");

    assert.equal(page.byId("basket").hidden, false);
    assert.equal(page.byId("basket-count").textContent, "2 items");
    const rows = page.byId("basket-items").children;
    assert.match(rows[0].textContent, /^Tomato from Sunrise Farm10 kg × ₱40\.00 = ₱400\.00 · Delivery Fee ₱100\.00₱500\.00Remove$/);
    assert.match(rows[1].textContent, /^Squash from Hilltop Farm20 kg × ₱30\.00 = ₱600\.00/);
    assert.equal(page.byId("basket-total").textContent, "Total ₱1,200.00, paid Order by Order once each one reaches you.");
    assert.equal(page.byId("basket-propose").disabled, false);
});

test("Propose all sends every item with its own key, then shows the Orders it made", async () => {
    const page = await buyerWith((body) => ({status: 201, data: {orders: body.items.map((item, index) => ({order_id: 40 + index})), total: "1200.00"}}));
    await select(page, "Tomato", "10");
    await select(page, "Squash", "20");
    page.byId("basket-propose").click();
    await page.settle();

    const [sent] = batches(page);
    const items = JSON.parse(sent.body).items;
    assert.deepEqual(items.map((item) => [item.listing_id, item.quantity_kg, item.agreed_price_per_kg]), [[5, "10", "40.00"], [6, "20", "30.00"]]);
    assert.equal(new Set(items.map((item) => item.idempotency_key)).size, 2, "a key per item");
    assert.equal(page.hash(), "#orders");
    assert.equal(page.find("orders", /^Orders #40, #41 proposed, ₱1,200\.00 in all\. Each Farmer will accept or decline theirs\.$/).filter((node) => node.className.split(" ").includes("fth-orders-notice")).length, 1);
    assert.equal(page.byId("basket").hidden, true, "the selection is emptied");
    assert.equal(page.storage.get("fth_buyer_pending_proposal_7"), undefined, "nothing left pending");
});

test("when one item is refused nothing is proposed, and that item says why", async () => {
    const page = await buyerWith(() => ({status: 400, data: {detail: "No Order was proposed. Fix the items marked and send them again.", items: [{}, {quantity_kg: ["The Listing does not have that much stock."]}]}}));
    await select(page, "Tomato", "10");
    await select(page, "Squash", "90");
    page.byId("basket-propose").click();
    await page.settle();

    assert.equal(page.hash(), "#marketplace", "the Buyer stays with the selection");
    assert.equal(page.byId("basket-result").textContent, "No Order was proposed. Fix the items marked and send them again.");
    const rows = page.byId("basket-items").children;
    assert.equal(rows[0].className, "buyer-basket-item");
    assert.equal(rows[1].className, "buyer-basket-item is-error");
    assert.match(rows[1].textContent, /The Listing does not have that much stock\./);
    assert.equal(page.storage.get("fth_buyer_pending_proposal_7"), undefined);
});

test("an unknown outcome keeps the selection pending, and Retry sends the same keys again", async () => {
    let calls = 0;
    const page = await buyerWith((body) => { calls += 1; return calls === 1 ? {status: 502, data: null} : {status: 200, data: {orders: body.items.map((item, index) => ({order_id: 50 + index})), total: "500.00"}}; });
    await select(page, "Tomato", "10");
    page.byId("basket-propose").click();
    await page.settle();
    assert.ok(page.storage.get("fth_buyer_pending_proposal_7"), "the selection is kept as pending");

    page.byId("retry-order").click();
    await page.settle();
    const [first, again] = batches(page);
    assert.equal(again.body, first.body, "the same items and keys");
    assert.equal(page.storage.get("fth_buyer_pending_proposal_7"), undefined);
});

test("Remove takes an item out of the selection", async () => {
    const page = await buyerWith(() => ({status: 201, data: {orders: [], total: "0.00"}}));
    await select(page, "Tomato", "10");
    await select(page, "Squash", "20");
    page.find("basket-items", /^Remove$/).find((node) => node.tagName === "BUTTON").click();
    await page.settle();
    assert.equal(page.byId("basket-items").children.length, 1);
    assert.match(page.byId("basket-items").textContent, /^Squash/);
});

test("an item's code is for the app: the item shows only the words (mobile-app-asks ticket 04)", async () => {
    const pin = "This Farm has no map pin yet, so no Delivery Fee can be worked out. Choose Buyer Pickup, or ask the Farmer to add the pin.";
    const page = await buyerWith(() => ({status: 400, data: {detail: "No Order was proposed. Fix the items marked and send them again.", items: [{}, {delivery_choice: [pin], code: "map_pin_missing"}]}}));
    await select(page, "Tomato", "10");
    await select(page, "Squash", "20");
    page.byId("basket-propose").click();
    await page.settle();

    const rows = page.byId("basket-items").children;
    assert.equal(rows[1].className, "buyer-basket-item is-error");
    assert.match(rows[1].textContent, /no map pin yet/);
    assert.doesNotMatch(page.byId("basket-items").textContent, /map_pin_missing/);
});
