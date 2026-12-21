// The Orders list (UI refresh ticket 06), look D: its pure parts, the stage
// menu, search and order of rows. The drawing is checked in the browser and
// through the Buyer dashboard test.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const context = {window: {}};
for (const file of ["format.js", "orders_v3.js", "orders_list.js"]) {
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "static", "shared", file), "utf8"), context);
}
const {ordersV3: orders, fthOrdersList: list} = context.window;
const plain = (value) => JSON.parse(JSON.stringify(value));
const NOW = Date.parse("2026-12-16T10:00:00Z");
const order = (order_id, fields) => ({
    order_id, status: "proposed", fulfilment: "mover", crop_name: "Tomato", farm_name: "Sunrise Farm",
    quantity_kg: "10", total: "500.00", pickup_date: "2026-12-20", history: [], farmer_id: 9, ...fields,
});
// Each Order carries the Available Actions the server gave the Buyer for the
// same state (architecture ticket 01; shared/test_data).
const {actions: serverActions} = require("./test_data/fixtures.js");
const ORDERS = [
    order(1, {status: "completed", actions: serverActions("completed", "buyer")}),
    order(2, {status: "proposed", crop_name: "Cabbage", farm_name: "Hilltop Farm", actions: serverActions("proposed", "buyer")}),
    order(3, {status: "arrived", payment_requested_at: "2026-12-16T08:00:00Z", pay_by: "2026-12-17T08:00:00Z", actions: serverActions("arrived", "buyer")}),
    order(4, {status: "withdrawn", actions: serverActions("withdrawn", "buyer")}),
    order(5, {status: "accepted", actions: serverActions("chosen", "buyer")}),
    order(6, {status: "arrived", payment_requested_at: "2026-12-14T08:00:00Z", pay_by: "2026-12-15T08:00:00Z", payment_overdue_at: "2026-12-15T08:00:00Z", actions: serverActions("overdue", "buyer")}),
];
const views = ORDERS.map((item) => orders.view(item, "buyer", NOW));
const ids = (shown) => shown.map((item) => item.id);

test("what needs the Buyer comes first, overdue first of all, then waiting, then past", () => {
    assert.deepEqual(ids(list.arrange(views, {stage: "all", query: ""})), [6, 3, 5, 2, 1, 4]);
});

test("the stage menu counts each stage and hides empty ones, except All and the current one", () => {
    const menu = (stage) => plain(list.menu(views, stage)).map((item) => `${item.label}:${item.count}${item.current ? "*" : ""}`);
    assert.deepEqual(menu("all"), ["All:6*", "Needs you:2", "Proposed:1", "Accepted:1", "Arrived:2", "Completed:1", "Ended:1"]);
    assert.deepEqual(menu("picked_up"), ["All:6", "Needs you:2", "Proposed:1", "Accepted:1", "Picked up:0*", "Arrived:2", "Completed:1", "Ended:1"]);
});

test("a stage filters the rows and the search box says which stage is on", () => {
    assert.deepEqual(ids(list.arrange(views, {stage: "you", query: ""})), [6, 3]);
    assert.deepEqual(ids(list.arrange(views, {stage: "ended", query: ""})), [4]);
    assert.equal(list.placeholder("all"), "Search crop, Farm or #");
    assert.equal(list.placeholder("accepted"), "Search accepted orders");
    assert.equal(list.placeholder("picked_up"), "Search picked up orders");
    assert.equal(list.placeholder("you"), "Search orders that need you");
});

test("search finds Orders by crop, Farm or Order number", () => {
    const find = (query) => ids(list.arrange(views, {stage: "all", query}));
    assert.deepEqual(find("cabbage"), [2]);
    assert.deepEqual(find("HILLTOP"), [2]);
    assert.deepEqual(find("#4"), [4]);
    assert.deepEqual(find("4"), [4]);
    assert.deepEqual(find(" tomato "), [6, 3, 5, 1, 4]);
});

test("rows can be grouped, in the groups' order, leaving out empty groups (the Mover's To do, On the road, Done)", () => {
    const deliveries = [
        order(7, {status: "arrived", delivery_fee: "90"}),
        order(8, {status: "accepted", trip_id: 2}),
        order(9, {status: "accepted"}),
        order(10, {status: "arrived"}),
    ].map((item) => orders.view(item, "mover", NOW));
    const groups = [{key: "todo", label: "To do"}, {key: "road", label: "On the road"}, {key: "done", label: "Done"}];
    const groupOf = (view) => ({accepted: "todo", picked_up: "road"}[view.stage] || "done");
    const shown = plain(list.grouped(list.arrange(deliveries), groups, groupOf)).map((group) => `${group.label}: ${group.views.map((view) => view.id).join(" ")}`);
    assert.deepEqual(shown, ["To do: 9 8", "Done: 10 7"]);
    assert.deepEqual(plain(list.grouped(list.arrange(deliveries))).map((group) => group.views.length), [4]);
});
