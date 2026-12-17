const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const LISTING = {listing_id: 5, crop_name: "Tomato", farm_name: "Sunrise Farm", price_per_kg: "40.00", available_stock_kg: "100", farmer_id: 9};

async function buyerOnMarketplace({pendingProposal = false} = {}) {
    const page = loadPage({
        scripts: ["shared/static/shared/orders_v3.js", "businesses/static/businesses/dashboard.js"],
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/listings/") return {data: [LISTING]};
            if (url === "/api/businesses/v3/orders/" && options.method === "POST") return {status: 201, data: {order_id: 42}};
            return {data: []};
        },
    });
    if (pendingProposal) page.storage.set("fth_buyer_pending_proposal_7", JSON.stringify({listing_id: 5}));
    await page.settle();
    return page;
}

const orderButton = (page) => page.find("listings", /^Order$/).find((node) => node.tagName === "BUTTON");
const ordersLoads = (page) => page.requests.filter((request) => request.url === "/api/businesses/v3/orders/" && request.method === "GET").length;

test("after proposing an Order the Buyer sees it was proposed, on the Orders page", async () => {
    const page = await buyerOnMarketplace();
    orderButton(page).click();
    await page.settle();
    const form = page.byId("order-form");
    form.elements.quantity_kg.value = "10";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();

    const banner = page.byId("banner");
    assert.equal(banner.hidden, false);
    assert.match(banner.textContent, /^Order #42 proposed\. The Farmer will accept or decline it\.$/);
    assert.equal(ordersLoads(page), 1, "the Orders list is fetched once");
});

test("a pending proposal's warning is not wiped by the switch to Orders", async () => {
    const page = await buyerOnMarketplace({pendingProposal: true});
    orderButton(page).click();
    await page.settle();

    const banner = page.byId("banner");
    assert.equal(banner.hidden, false);
    assert.match(banner.textContent, /Retry the pending proposal/);
});

// Accepted, with the Pickup Date less than 24 hours away: withdrawing now brings a Strike.
const LATE_ORDER = {order_id: 12, status: "accepted", fulfilment: "mover", crop_name: "Tomato", quantity_kg: "20.00", total: "980.76", pickup_date: "2026-12-18", withdraw_free_until: "2026-01-01T00:00:00Z", history: [], farmer_id: 9};

async function buyerOnOrders(answer) {
    const asked = [];
    const page = loadPage({
        scripts: ["shared/static/shared/orders_v3.js", "businesses/static/businesses/dashboard.js"],
        hash: "orders",
        look: {confirm: async (options) => { asked.push(options); return answer; }},
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/orders/" && options.method !== "POST") return {data: [LATE_ORDER]};
            if (url.endsWith("/withdraw/")) return {data: {strike: true}};
            return {data: []};
        },
    });
    await page.settle();
    page.find("orders", /^Withdraw$/).find((node) => node.tagName === "BUTTON").click();
    await page.settle();
    return {page, asked, withdrawals: page.requests.filter((request) => request.url.endsWith("/withdraw/")).length};
}

test("Withdraw asks in a red dialog that names the Order and the Strike it brings", async () => {
    const {asked} = await buyerOnOrders(false);
    assert.equal(asked.length, 1);
    assert.match(asked[0].title, /Order #12/);
    assert.match(asked[0].message, /records a Strike against you/);
    assert.equal(asked[0].tone, "danger");
    assert.equal(asked[0].confirmLabel, "Withdraw");
});

test("the Order is withdrawn only when the Buyer confirms", async () => {
    assert.equal((await buyerOnOrders(false)).withdrawals, 0);
    assert.equal((await buyerOnOrders(true)).withdrawals, 1);
});
