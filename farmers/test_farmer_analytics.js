// The Farmer's Analytics on Home (capstone ticket 04), run in the fake page
// from shared/fake_page.js against a fixed analytics answer.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const SCRIPTS = ["shared/static/shared/format.js", "farmers/static/farmers/analytics_web.js"];
const STATUSES = {proposed: 0, accepted: 0, picked_up: 0, arrived: 0, completed: 0, declined: 0, withdrawn: 0, lapsed: 0, cancelled: 0, unpaid: 0};
const NONE = {orders: 0, kg_sold: "0.00", revenue: "0.00", estimated_revenue: "0.00"};
const figures = (values, byStatus = {}, preorders = NONE) => ({...NONE, ...values, orders_by_status: {...STATUSES, ...byStatus}, preorders});
const ANSWER = {
    from: "2026-10-01",
    to: "2026-11-30",
    active_listings: 2,
    totals: figures({orders: 7, kg_sold: "11.50", revenue: "315.05", estimated_revenue: "860.00"}, {proposed: 1, accepted: 1, picked_up: 1, arrived: 1, completed: 2, cancelled: 1}, {...NONE, orders: 1, estimated_revenue: "600.00"}),
    by_month: [
        {month: "2026-10", ...figures({orders: 2, kg_sold: "1.50", revenue: "15.05"}, {completed: 1, cancelled: 1})},
        {month: "2026-11", ...figures({orders: 5, kg_sold: "10.00", revenue: "300.00", estimated_revenue: "860.00"})},
    ],
    by_crop: [
        {crop_id: 4, crop_name: "Squash", farm_name: "Dela Cruz Farm", active_listings: 1, ...figures({orders: 2, estimated_revenue: "660.00"}, {}, {...NONE, orders: 1, estimated_revenue: "600.00"})},
        {crop_id: 3, crop_name: "Tomato", farm_name: null, active_listings: 1, ...figures({orders: 5, kg_sold: "11.50", revenue: "315.05", estimated_revenue: "200.00"})},
    ],
};

async function homeWith(answer = ANSWER) {
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "home",
        body: {api: "/api/farmers"},
        api: async () => ({data: answer}),
    });
    await page.settle();
    return page;
}

test("Home asks for the last 90 days unless the Farmer picks a range", async () => {
    const page = await homeWith();
    assert.deepEqual(page.requests.map((request) => request.url), ["/api/farmers/analytics/"]);
    const form = page.byId("analytics-form");
    form.elements.from.value = "2026-10-01";
    form.elements.to.value = "2026-11-30";
    form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.equal(page.requests.at(-1).url, "/api/farmers/analytics/?from=2026-10-01&to=2026-11-30");
});

test("the totals say what was sold, earned and is still expected, and count Preorders", async () => {
    const page = await homeWith();
    assert.equal(page.find("analytics-totals", /^₱315\.05$/).length, 1);
    assert.equal(page.find("analytics-totals", /^11\.5 kg$/).length, 1);
    assert.equal(page.find("analytics-totals", /^Estimated, from Orders under way$/).length, 1);
    assert.equal(page.find("analytics-totals", /^Active Listings$/).length, 1);
    assert.match(page.byId("analytics-summary").textContent, /7 Orders \(1 Proposed, 1 Accepted, 1 Picked Up, 1 Arrived, 2 Completed, 1 Cancelled\)\./);
    assert.match(page.byId("analytics-summary").textContent, /Includes 1 Preorder: ₱0\.00 revenue, ₱600\.00 estimated\./);
});

test("each month is a column named by its month and amount, the tallest labelled", async () => {
    const page = await homeWith();
    const columns = page.byId("analytics-months").children;
    assert.deepEqual(columns.map((column) => column.getAttribute("aria-label")), ["Oct 2026: ₱15.05 revenue", "Nov 2026: ₱300.00 revenue"]);
    const bars = columns.map((column) => page.within(column, /^$/).find((node) => node.className === "farmer-analytics-bar").style.height);
    assert.deepEqual(bars, ["5%", "100%"]);
    const labelled = page.find("analytics-months", /^/).filter((node) => node.className === "farmer-analytics-value");
    assert.deepEqual(labelled.map((node) => node.textContent), ["", "₱300.00"], "only the tallest column carries its number");
    assert.equal(page.find("analytics-months-table", /^Oct 2026$/).length, 1, "the months are a table too");
    assert.equal(page.byId("analytics-months-none").hidden, true);
    assert.equal(page.byId("analytics-months").hidden, false);
});

test("each Crop is a row, with its Farm and its Preorders", async () => {
    const page = await homeWith();
    const rows = page.byId("analytics-crops").children;
    assert.equal(rows.length, 2);
    assert.match(rows[0].textContent, /^SquashDela Cruz Farm12 \(1 Preorder\)0 kg₱0\.00₱660\.00$/);
    assert.match(rows[1].textContent, /^Tomato1511\.5 kg₱315\.05₱200\.00$/);
});

test("a range with nothing in it says so", async () => {
    const empty = {...ANSWER, active_listings: 0, totals: figures({}), by_month: [{month: "2026-12", ...figures({})}], by_crop: []};
    const page = await homeWith(empty);
    assert.equal(page.byId("analytics-months-none").hidden, false);
    assert.equal(page.byId("analytics-months").hidden, true, "no empty chart");
    assert.equal(page.find("analytics-crops", /^No Listings or Orders in this range\.$/).filter((node) => node.tagName === "TD").length, 1);
    assert.match(page.byId("analytics-summary").textContent, /: 0 Orders\.$/);
});

test("a refused range is shown, not drawn", async () => {
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "home",
        body: {api: "/api/farmers"},
        api: async () => ({status: 400, data: {detail: "The end date must be on or after the start date."}}),
    });
    await page.settle();
    assert.equal(page.byId("analytics-error").textContent, "The end date must be on or after the start date.");
    assert.equal(page.byId("analytics-crops").children.length, 0);
});
