// UI refresh ticket 19: the Orders pages name people instead of roles, and an
// Order notification shows what the Order is about now. Through the Order
// view-model, ordersV3.view(order, role, now) and ordersV3.noteDetails(...).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const context = {window: {}};
for (const file of ["format.js", "orders_v3.js"]) {
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "static", "shared", file), "utf8"), context);
}
const orders = context.window.ordersV3;
const plain = (value) => JSON.parse(JSON.stringify(value));
// Wed Dec 16 2026, 6 PM in Manila.
const NOW = Date.parse("2026-12-16T10:00:00Z");
// What each party may do, as the server sends it (architecture ticket 01;
// shared/test_data, written by businesses/test_order_fixtures.py).
const {actions: serverActions} = require("./test_data/fixtures.js");
const HISTORY = [
    {status: "proposed", at: "2026-12-14T02:00:00Z", by: "buyer"},
    {status: "accepted", at: "2026-12-14T05:00:00Z", by: "farmer"},
    {status: "picked_up", at: "2026-12-16T01:00:00Z", by: "mover"},
];
// What the Orders APIs send each party: the others by name.
const NAMES = {
    farm_name: "Dela Cruz Farm", farm_area: {barangay: "Sapangbato", municipality_city: "Arayat", province: "Pampanga"},
    farmer_name: "Ana Dela Cruz", farmer_first_name: "Ana", buyer_name: "Reyes Grocery",
    mover: {name: "Bautista Hauling", user_id: 30}, farmer_id: 9, buyer_id: 7,
};
const order = (fields) => ({
    order_id: 12, status: "accepted", fulfilment: "mover", crop_name: "Tomato", quantity_kg: "20.00",
    agreed_price_per_kg: "49.00", listing_price_per_kg: "49.00", produce_total: "980.00", delivery_fee: "229.00",
    total: "1209.00", pickup_date: "2026-12-17", history: HISTORY.slice(0, 2), ...NAMES, ...fields,
});
const view = (fields, role = "buyer") => plain(orders.view(order(fields), role, NOW));
// The details' lines as text, their parts most needed first.
const details = (item, role) => {
    const shown = plain(orders.noteDetails(item, role, NOW));
    return {...shown, lines: shown.lines.map((parts) => parts.join(" · "))};
};
const by = (fields, role) => view(fields, role).timeline.map((item) => `${item.label} · ${item.by}`);

test("the Timeline names who did what, and the reader is 'You'", () => {
    const history = {status: "picked_up", history: HISTORY};
    assert.deepEqual(by(history, "buyer"), ["Proposed · You", "Accepted · Ana Dela Cruz", "Picked up · Bautista Hauling"]);
    assert.deepEqual(by(history, "farmer"), ["Proposed · Reyes Grocery", "Accepted · You", "Picked up · Bautista Hauling"]);
    assert.deepEqual(by(history, "mover"), ["Proposed · Reyes Grocery", "Accepted · Ana Dela Cruz", "Picked up · You"]);
});

test("headlines and next steps name the other party", () => {
    assert.equal(view({status: "proposed"}).headline, "Waiting for Ana");
    assert.equal(view({status: "proposed"}).next, "Waiting for Ana Dela Cruz to accept and set a Pickup Date.");
    assert.equal(view({}).next, "Bautista Hauling will carry it tomorrow. You pay ₱1,209.00 once it has arrived.");
    assert.equal(view({}, "farmer").headline, "Bautista Hauling collects tomorrow");
    const pickup = {fulfilment: "buyer_pickup", delivery_fee: "0.00", mover: null};
    assert.equal(view(pickup, "farmer").headline, "Reyes Grocery collects tomorrow");
    assert.equal(view(pickup, "farmer").next, "Reyes Grocery collects tomorrow. Mark it collected when they come.");
    const farmerDelivers = {fulfilment: "farmer_delivers", mover: null};
    assert.equal(view(farmerDelivers).next, "Ana Dela Cruz delivers tomorrow. You pay ₱1,209.00 once it has arrived.");
    assert.deepEqual(view(farmerDelivers).details.find(([label]) => label === "How it travels"), ["How it travels", "Ana Dela Cruz delivers"]);
    assert.equal(view({status: "withdrawn"}, "farmer").next, "Withdrawn by Reyes Grocery.");
    assert.equal(view({status: "declined"}).next, "Declined by Ana Dela Cruz.");
    const arrived = {status: "arrived", payment_requested_at: "2026-12-16T08:00:00Z", has_arrival_photo: true};
    assert.equal(view(arrived, "farmer").next, "Arrived. Waiting for Reyes Grocery's Payment; Payouts follow.");
    assert.equal(view({status: "arrived"}, "mover").next, "Delivered. Your Delivery Fee is paid out once Reyes Grocery pays.");
});

test("the message buttons name whom they message", () => {
    const shown = orders.view(order({status: "picked_up"}), "buyer", NOW);
    assert.equal(orders.messageLabel(order({}), "message_farmer"), "Message Ana");
    assert.equal(orders.messageLabel(order({}), "message_mover"), "Message Bautista Hauling");
    assert.equal(orders.messageLabel(order({}), "message_buyer"), "Message Reyes Grocery");
    assert.ok(shown.actions.some((action) => action.key === "message_farmer"));
});

test("a missing name falls back to the Farm, then to the role word as before", () => {
    const farmOnly = {farmer_name: null, farmer_first_name: null};
    assert.equal(view({...farmOnly, status: "proposed"}).headline, "Waiting for Dela Cruz Farm");
    assert.equal(orders.messageLabel(order(farmOnly), "message_farmer"), "Message Dela Cruz Farm");
    const nameless = {farmer_name: null, farmer_first_name: null, farm_name: null, buyer_name: null, mover: null};
    assert.equal(view({...nameless, status: "proposed"}).headline, "Waiting for the Farmer");
    assert.equal(orders.messageLabel(order(nameless), "message_farmer"), "Message Farmer");
    assert.equal(orders.messageLabel(order(nameless), "message_buyer"), "Message Buyer");
    assert.equal(view({...nameless, fulfilment: "buyer_pickup"}, "farmer").headline, "Buyer collects tomorrow");
    assert.deepEqual(by({...nameless, status: "picked_up", history: HISTORY}, "mover"), ["Proposed · Buyer", "Accepted · Farmer", "Picked up · You"]);
});

test("an Order notification's details: the Farm and its place, money, Pickup Date and travel, and the stage now", () => {
    const arrived = order({status: "arrived", payment_requested_at: "2026-12-16T08:00:00Z", pay_by: "2026-12-17T08:00:00Z", has_arrival_photo: true, actions: serverActions("arrived", "buyer")});
    assert.deepEqual(details(arrived, "buyer"), {
        stage: "Ready to pay", tone: "you",
        lines: ["Total ₱1,209.00 · Pickup tomorrow · ₱49.00/kg", "Dela Cruz Farm · Arayat, Pampanga · Bautista Hauling delivers"],
    });
    const farmer = details(order({fulfilment: "buyer_pickup", delivery_fee: "0.00", total: "980.00", mover: null, actions: serverActions("pickup", "farmer")}), "farmer");
    assert.deepEqual(farmer.lines, ["Payout ₱980.00 · Pickup tomorrow · ₱49.00/kg", "Dela Cruz Farm · Arayat, Pampanga · Reyes Grocery collects it at the Farm"]);
    assert.equal(farmer.stage, "Reyes Grocery collects tomorrow");
    // A Mover's Delivery: their Delivery Fee, where it is collected.
    const delivery = {order_id: 12, status: "accepted", crop_name: "Tomato", weight_kg: "20.00", delivery_fee: "229.00", pickup_date: "2026-12-17",
        farm_name: "Dela Cruz Farm", pickup_area: NAMES.farm_area, trip_id: null, buyer_name: "Reyes Grocery", farmer_name: "Ana Dela Cruz", actions: serverActions("chosen", "mover")};
    assert.deepEqual(details(delivery, "mover"), {
        stage: "Add to a Trip", tone: "you",
        lines: ["Delivery Fee ₱229.00 · Pickup tomorrow", "Dela Cruz Farm · Arayat, Pampanga · You deliver it"],
    });
    // Once it is over, how it travels is no longer news.
    assert.deepEqual(details({...delivery, status: "completed"}, "mover").lines[1], "Dela Cruz Farm · Arayat, Pampanga");
});

// Ticket 18: the role words left on the Orders pages after ticket 19.
test("a Buyer Pickup's history note names who collected it, from stored notes too", () => {
    const collected = {
        status: "picked_up", fulfilment: "buyer_pickup", delivery_fee: "0.00", mover: null,
        history: [...HISTORY.slice(0, 2), {status: "picked_up", at: "2026-12-16T01:00:00Z", by: "farmer", note: "Collected by the Buyer"}],
    };
    const note = (role, fields = {}) => view({...collected, ...fields}, role).timeline[2].note;
    assert.equal(note("farmer"), "Collected by Reyes Grocery");
    assert.equal(note("buyer"), "You collected it");
    assert.equal(note("farmer", {buyer_name: null}), "Collected by the Buyer");
    // Any other note stays as written.
    const other = {...collected, history: [{status: "cancelled", at: "2026-12-16T01:00:00Z", by: "staff", note: "Asked by the Buyer"}]};
    assert.equal(view(other, "farmer").timeline[0].note, "Asked by the Buyer");
});

test("the Farmer's Payout waits for the Buyer by name", () => {
    assert.deepEqual(view({}, "farmer").details.find(([label]) => label === "Your Payout"), ["Your Payout", "₱980.00 when Reyes Grocery pays"]);
    assert.deepEqual(view({buyer_name: null}, "farmer").details.find(([label]) => label === "Your Payout"), ["Your Payout", "₱980.00 when the Buyer pays"]);
});

test("a page names an Order's parties for its own sentences, with the role word as a fallback", () => {
    assert.equal(orders.party(order({}), "buyer"), "Reyes Grocery");
    assert.equal(orders.party(order({}), "farmer"), "Ana Dela Cruz");
    assert.equal(orders.party(order({}), "mover"), "Bautista Hauling");
    assert.equal(orders.party(order({buyer_name: null}), "buyer"), "the Buyer");
    assert.equal(orders.party(order({buyer_name: null}), "buyer", {start: true}), "The Buyer");
});
