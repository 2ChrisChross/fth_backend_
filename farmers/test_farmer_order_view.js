// The Order view-model from the Farmer's side (UI refresh ticket 09): each
// Order shows the Farmer's own Payout, not the Buyer's total.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const context = {window: {}};
for (const file of ["format.js", "orders_v3.js"]) {
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "shared", "static", "shared", file), "utf8"), context);
}
const orders = context.window.ordersV3;
const NOW = Date.parse("2026-12-16T10:00:00Z");
const order = (fields) => ({
    order_id: 12, status: "accepted", fulfilment: "mover", crop_name: "Tomato", farm_name: "Sunrise Farm",
    quantity_kg: "20.00", agreed_price_per_kg: "49.00", produce_total: "980.00",
    delivery_fee: "229.00", distance_km: "12.40", total: "1209.00", pickup_date: "2026-12-17",
    history: [], buyer_id: 7, ...fields,
});
const view = (fields, role = "farmer") => JSON.parse(JSON.stringify(orders.view(order(fields), role, NOW)));
const payout = (fields) => view(fields).details.find(([label]) => label === "Your Payout");

test("a Mover-delivered Order shows the Farmer the produce, not the Buyer's total with the Delivery Fee", () => {
    assert.equal(view({}).total, "₱980.00");
    assert.deepEqual(payout({}), ["Your Payout", "₱980.00 when the Buyer pays"]);
    assert.deepEqual(view({}).details.find(([label]) => label === "Buyer pays"), ["Buyer pays", "₱1,209.00"]);
});

test("an Order the Farmer delivers pays them the Delivery Fee too", () => {
    assert.equal(view({fulfilment: "farmer_delivers"}).total, "₱1,209.00");
    assert.deepEqual(payout({fulfilment: "farmer_delivers"}), ["Your Payout", "₱1,209.00 when the Buyer pays (produce and Delivery Fee)"]);
});

test("a settled problem takes the shortfall off the Farmer's Payout", () => {
    const settled = {status: "arrived", problem_settled_at: "2026-12-16T08:00:00Z", farmer_shortfall: "100.00", delivery_fee_shortfall: "0.00"};
    assert.equal(view(settled).total, "₱880.00");
});

test("a completed Order says whether its Payout was paid out or is on the way", () => {
    const completed = {status: "completed"};
    assert.deepEqual(payout({...completed, payouts: [{kind: "farmer", amount: "980.00", status: "succeeded"}]}), ["Your Payout", "₱980.00 · Paid out"]);
    assert.deepEqual(payout({...completed, payouts: [{kind: "farmer", amount: "980.00", status: "pending"}]}), ["Your Payout", "₱980.00 · On the way"]);
    assert.deepEqual(payout(completed), ["Your Payout", "₱980.00 · On the way"]);
});

test("an Order that ended pays the Farmer nothing", () => {
    for (const status of ["declined", "withdrawn", "lapsed", "cancelled", "unpaid"]) {
        assert.equal(view({status}).total, "", status);
        assert.equal(payout({status}), undefined, status);
    }
});

test("the Buyer still sees the total they pay", () => {
    assert.equal(view({}, "buyer").total, "₱1,209.00");
    assert.equal(view({}, "buyer").details.find(([label]) => label === "Your Payout"), undefined);
});
