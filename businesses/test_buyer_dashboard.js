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
