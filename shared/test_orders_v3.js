const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const context = {window: {}};
// The Order wording formats dates and money through the shared format helper.
for (const file of ["format.js", "orders_v3.js"]) {
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "static", "shared", file), "utf8"), context);
}
const orders = context.window.ordersV3;
const HOUR = 3600 * 1000;
const NOW = Date.parse("2026-12-16T10:00:00Z");
const at = (hours) => new Date(NOW + hours * HOUR).toISOString();
const order = (fields) => ({status: "proposed", fulfilment: "mover", history: [], has_arrival_photo: false, ...fields});
const plain = (value) => JSON.parse(JSON.stringify(value));

test("a delivered Order is paid once it has arrived, not on acceptance (ticket 40)", () => {
    assert.deepEqual(plain(orders.buyerActions(order({status: "proposed"}), NOW)), ["withdraw"]);
    assert.deepEqual(plain(orders.buyerActions(order({status: "accepted", accepted_at: at(-30)}), NOW)), ["withdraw"]);
    assert.deepEqual(plain(orders.buyerActions(order({status: "picked_up"}), NOW)), []);
    const arrived = order({status: "arrived", arrived_at: at(-1), payment_requested_at: at(-1), has_arrival_photo: true});
    assert.deepEqual(plain(orders.buyerActions(arrived, NOW)), ["pay", "report", "photo"]);
    assert.deepEqual(plain(orders.buyerActions({...arrived, payment: {status: "pending"}}, NOW)), ["pay", "report", "photo"]);
    // A problem can be reported until the Buyer pays, even after the 24 hours to pay (2026-12-17).
    assert.deepEqual(plain(orders.buyerActions({...arrived, arrived_at: at(-25), payment_requested_at: at(-25)}, NOW)), ["pay", "report", "photo"]);
    // A reported problem pauses the Payment until Staff settle it.
    assert.deepEqual(plain(orders.buyerActions({...arrived, problem_reported_at: at(-1)}, NOW)), ["photo"]);
    assert.deepEqual(plain(orders.buyerActions({...arrived, payment: {status: "succeeded"}}, NOW)), ["photo"]);
    assert.match(orders.nextStep(order({status: "accepted", mover: {name: "Haul"}, pickup_date: "2026-12-20", total: "579.00"}), "buyer", NOW), /^Haul will carry it on Sun, Dec 20\. You pay ₱579\.00 once it has arrived\.$/);
    assert.equal(orders.nextStep(arrived, "farmer", NOW), "Arrived. Waiting for the Buyer's Payment; Payouts follow.");
    assert.equal(orders.nextStep({...arrived, total: "579.00"}, "buyer", NOW), "It arrived. Pay ₱579.00 to complete the Order, or report a problem.");
    const states = (fields) => plain(orders.steps(order(fields))).map((step) => `${step.status}:${step.state}`);
    assert.deepEqual(states({status: "accepted"}), ["proposed:done", "accepted:current", "picked_up:todo", "arrived:todo", "completed:todo"]);
    assert.deepEqual(states({status: "completed"}), ["proposed:done", "accepted:done", "picked_up:done", "arrived:done", "completed:done"]);
});

test("paying is the Buyer's only confirmation: there is no confirm step (ticket 41)", () => {
    const arrived = order({status: "arrived", arrived_at: at(-1), payment_requested_at: at(-1), has_arrival_photo: true});
    assert.deepEqual(plain(orders.buyerActions(arrived, NOW)), ["pay", "report", "photo"]);
    // Even an Order paid first under the old flow, with no Payment request.
    assert.deepEqual(plain(orders.buyerActions({...arrived, payment_requested_at: null, confirm_by: at(5)}, NOW)), ["photo"]);
    assert.ok(!orders.ACTIVE.includes("paid"));
});

test("the unchosen choice shows only when the server says it is open", () => {
    assert.deepEqual(plain(orders.buyerActions(order({status: "accepted"}), NOW)), ["withdraw"]);
    assert.deepEqual(plain(orders.buyerActions(order({status: "accepted", unchosen_choice_open: true}), NOW)), ["withdraw", "unchosen"]);
    assert.equal(orders.nextStep(order({status: "accepted", unchosen_choice_open: true}), "buyer", NOW), "No Mover chose this delivery. Cancel it, or collect it yourself with no Delivery Fee.");
});

test("the Farmer marks only the Orders they carry", () => {
    assert.deepEqual(plain(orders.farmerActions(order({status: "proposed"}))), ["accept", "decline"]);
    assert.deepEqual(plain(orders.farmerActions(order({status: "accepted"}))), []);
    assert.deepEqual(plain(orders.farmerActions(order({status: "accepted", fulfilment: "farmer_delivers"}))), ["picked_up"]);
    assert.deepEqual(plain(orders.farmerActions(order({status: "picked_up", fulfilment: "farmer_delivers"}))), ["arrived"]);
    assert.deepEqual(plain(orders.farmerActions(order({status: "picked_up"}))), []);
});

test("steps follow the Order, without Arrived for a Buyer Pickup", () => {
    const states = (fields) => plain(orders.steps(order(fields))).map((step) => `${step.status}:${step.state}`);
    assert.deepEqual(states({status: "picked_up"}), ["proposed:done", "accepted:done", "picked_up:current", "arrived:todo", "completed:todo"]);
    assert.deepEqual(states({status: "completed", fulfilment: "buyer_pickup"}), ["proposed:done", "accepted:done", "picked_up:done", "completed:done"]);
    const history = [{status: "proposed"}, {status: "accepted"}, {status: "lapsed"}];
    assert.deepEqual(states({status: "lapsed", history}), ["proposed:done", "accepted:done", "lapsed:ended"]);
});

test("the next step names the deadline and the reasons", () => {
    assert.equal(orders.nextStep(order({status: "arrived", problem_reported_at: at(-1)}), "buyer", NOW), "A problem was reported. Staff will settle it.");
    assert.equal(orders.nextStep(order({status: "declined", decline_reason: "Sold out"}), "buyer"), "Declined: Sold out");
    const cancelled = order({status: "cancelled", history: [{status: "cancelled", note: "Hail"}]});
    assert.equal(orders.nextStep(cancelled, "farmer"), "Cancelled: Hail");
    assert.match(orders.nextStep(order({status: "accepted", mover: {name: "Haul"}, pickup_date: "2026-12-20"}), "buyer"), /^Haul will carry it/);
    assert.equal(orders.nextStep(order({status: "accepted", fulfilment: "farmer_delivers", pickup_date: "2026-12-20"}), "farmer", NOW), "Deliver on Sun, Dec 20. Mark it picked up when you set off.");
});

test("a road distance always credits OpenStreetMap", () => {
    const credit = "© OpenStreetMap contributors";
    assert.equal(orders.roadDistance({distance_km: "12.40", route_attribution: credit}), "12.4 km by road (© OpenStreetMap contributors)");
    assert.equal(orders.roadDistance({distance_km: null, route_attribution: null}), null);
    assert.equal(orders.roadDistance({route_attribution: credit}), null);
});

test("a Buyer Pickup is paid once it is picked up, not on acceptance (ticket 39)", () => {
    const pickup = (fields) => order({fulfilment: "buyer_pickup", ...fields});
    assert.deepEqual(plain(orders.buyerActions(pickup({status: "accepted", accepted_at: at(-1)}), NOW)), ["withdraw"]);
    assert.deepEqual(plain(orders.buyerActions(pickup({status: "picked_up", payment_requested_at: at(-1)}), NOW)), ["pay", "report"]);
    assert.deepEqual(plain(orders.buyerActions(pickup({status: "picked_up", payment: {status: "pending"}}), NOW)), ["pay"]);
    assert.deepEqual(plain(orders.buyerActions(pickup({status: "picked_up", payment: {status: "succeeded"}}), NOW)), []);
    assert.deepEqual(plain(orders.farmerActions(pickup({status: "accepted"}))), ["collected"]);
    assert.deepEqual(plain(orders.farmerActions(pickup({status: "picked_up"}))), []);
    assert.match(orders.nextStep(pickup({status: "accepted", pickup_date: "2026-12-20", total: "350.00"}), "buyer", NOW), /^Collect the produce at the Farm on Sun, Dec 20\. You pay ₱350\.00 once you have collected it\. If it isn't collected by Dec 23, 2026, it lapses and you get a Strike\.$/);
    assert.equal(orders.nextStep(pickup({status: "picked_up", total: "350.00"}), "buyer", NOW), "You collected it. Pay ₱350.00 to complete the Order, or report a problem.");
    assert.equal(orders.nextStep(pickup({status: "picked_up"}), "farmer", NOW), "The Buyer collected it. Waiting for their Payment; your Payout follows.");
    const states = (fields) => plain(orders.steps(pickup(fields))).map((step) => `${step.status}:${step.state}`);
    assert.deepEqual(states({status: "picked_up"}), ["proposed:done", "accepted:done", "picked_up:current", "completed:todo"]);
    // There is no Paid step, even for an Order paid first under the old flow
    // (ticket 41); its history still names it.
    const history = [{status: "proposed"}, {status: "accepted"}, {status: "paid"}];
    assert.deepEqual(states({status: "accepted", history}), ["proposed:done", "accepted:current", "picked_up:todo", "completed:todo"]);
});

test("a Buyer Pickup not collected within 3 days after its Pickup Date lapses (ticket 45)", () => {
    const pickup = (fields) => order({fulfilment: "buyer_pickup", ...fields});
    assert.equal(orders.collectBy("2026-12-30"), "2027-01-02");
    assert.equal(orders.nextStep(pickup({status: "accepted", pickup_date: "2026-12-30", total: "350.00"}), "farmer", NOW), "The Buyer collects on Dec 30, 2026. Mark it collected when they come.");
    const lapsed = pickup({status: "lapsed"});
    assert.equal(orders.nextStep(lapsed, "buyer"), "Lapsed: not collected within 3 days after the Pickup Date.");
    assert.equal(orders.nextStep(lapsed, "farmer"), "Lapsed: not collected within 3 days after the Pickup Date.");
});

test("a late switch to Buyer Pickup counts the 3 days from the switch (2026-12-17)", () => {
    const switched = order({status: "accepted", fulfilment: "buyer_pickup", pickup_date: "2026-12-20", switched_to_pickup_at: "2026-12-23T05:00:00Z", total: "350.00"});
    assert.equal(orders.nextStep(switched, "buyer", NOW), "Collect the produce at the Farm by Dec 26, 2026. You pay ₱350.00 once you have collected it. If it isn't collected by then, it lapses and you get a Strike.");
    assert.equal(orders.nextStep(switched, "farmer", NOW), "The Buyer collects by Dec 26, 2026. Mark it collected when they come.");
    // A switch before the Pickup Date changes nothing.
    const early = {...switched, switched_to_pickup_at: "2026-12-19T05:00:00Z"};
    assert.match(orders.nextStep(early, "buyer", NOW), /^Collect the produce at the Farm on Sun, Dec 20\. .+ collected by Dec 23, 2026,/);
    assert.equal(orders.nextStep({...switched, status: "lapsed"}, "buyer"), "Lapsed: not collected within 3 days after switching to Buyer Pickup.");
    // The day of the switch is the Manila day: 01:00 on Dec 21 in Manila is
    // still Dec 20 in UTC, and that switch is after the Pickup Date.
    const overnight = {...switched, switched_to_pickup_at: "2026-12-20T17:00:00Z"};
    assert.equal(orders.nextStep(overnight, "buyer", NOW), "Collect the produce at the Farm by Dec 24, 2026. You pay ₱350.00 once you have collected it. If it isn't collected by then, it lapses and you get a Strike.");
});

test("withdrawing gives the Buyer a Strike only from 24 hours before the Pickup Date (ticket 42)", () => {
    assert.equal(orders.withdrawGivesStrike(order({status: "proposed", withdraw_free_until: null}), NOW), false);
    assert.equal(orders.withdrawGivesStrike(order({status: "accepted", withdraw_free_until: at(1)}), NOW), false);
    assert.equal(orders.withdrawGivesStrike(order({status: "accepted", withdraw_free_until: at(0)}), NOW), true);
    assert.equal(orders.withdrawGivesStrike(order({status: "accepted", withdraw_free_until: at(-5)}), NOW), true);
});

test("the Buyer sees when to pay by, an overdue Payment, and Unpaid (ticket 43)", () => {
    const arrived = order({status: "arrived", arrived_at: at(-2), payment_requested_at: at(-2), pay_by: at(22), total: "579.00"});
    assert.match(orders.nextStep(arrived, "buyer", NOW), /^It arrived\. Pay ₱579\.00 by .+ to complete the Order, or report a problem\.$/);
    const overdue = {...arrived, arrived_at: at(-26), payment_requested_at: at(-26), pay_by: at(-2), payment_overdue_at: at(-1)};
    assert.equal(orders.nextStep(overdue, "buyer", NOW), "Your Payment of ₱579.00 is overdue. Pay now, or report a problem; until you pay, you can't propose new Orders.");
    assert.deepEqual(plain(orders.buyerActions(overdue, NOW)), ["pay", "report"]);
    assert.equal(orders.nextStep(overdue, "farmer", NOW), "The Buyer's Payment is overdue; Farm to Home Staff are chasing it.");
    const collected = order({status: "picked_up", fulfilment: "buyer_pickup", payment_requested_at: at(-26), payment_overdue_at: at(-1), total: "350.00"});
    assert.match(orders.nextStep(collected, "buyer", NOW), /is overdue/);
    const unpaid = order({status: "unpaid", history: [{status: "proposed"}, {status: "accepted"}, {status: "picked_up"}, {status: "arrived"}, {status: "unpaid"}]});
    assert.ok(orders.ENDED.includes("unpaid"));
    assert.equal(orders.STATUS.unpaid, "Unpaid");
    assert.deepEqual(plain(orders.buyerActions(unpaid, NOW)), []);
    assert.equal(orders.nextStep(unpaid, "buyer", NOW), "Closed as Unpaid: you never paid, so nobody was paid. You can't propose new Orders until Farm to Home lifts the block.");
    assert.equal(orders.nextStep(unpaid, "farmer", NOW), "Closed as Unpaid: the Buyer never paid, so nobody was paid.");
    const states = plain(orders.steps(unpaid)).map((step) => `${step.status}:${step.state}`);
    assert.deepEqual(states, ["proposed:done", "accepted:done", "picked_up:done", "arrived:done", "unpaid:ended"]);
});

test("the Buyer's record reads as Completed Orders and Strikes (ticket 48)", () => {
    assert.equal(orders.buyerRecord({strikes: 2, completed_orders: 3}), "3 Completed Orders · 2 Strikes");
    assert.equal(orders.buyerRecord({strikes: 1, completed_orders: 1}), "1 Completed Order · 1 Strike");
    assert.equal(orders.buyerRecord({strikes: 0, completed_orders: 0}), "No Completed Orders yet · No Strikes");
    // The Buyer's own view has no record.
    assert.equal(orders.buyerRecord(undefined), null);
});

test("a reported problem waits for Staff, who settle what the Buyer pays (ticket 44)", () => {
    const arrived = order({status: "arrived", arrived_at: at(-2), payment_requested_at: at(-2), pay_by: at(22), total: "579.00", produce_total: "350.00", delivery_fee: "229.00"});
    const reported = {...arrived, pay_by: null, problem_kind: "damaged", problem_reported_at: at(-1), problem_note: "Crushed"};
    assert.deepEqual(plain(orders.buyerActions(reported, NOW)), []);
    assert.equal(orders.nextStep(reported, "buyer", NOW), "A problem was reported. Staff will settle it.");
    assert.equal(orders.problemText(reported), "Problem reported (Damaged): Crushed");
    // Settled: the Buyer pays the settled amount in a fresh 24 hours, and can't report again.
    const settled = {...reported, problem_settled_at: at(0), payment_requested_at: at(0), pay_by: at(24), total: "479.00", farmer_shortfall: "60.00", delivery_fee_shortfall: "40.00"};
    assert.deepEqual(plain(orders.buyerActions(settled, NOW)), ["pay"]);
    assert.match(orders.nextStep(settled, "buyer", NOW), /^Staff settled the problem you reported\. Pay ₱479\.00 by .+ to complete the Order\.$/);
    assert.equal(orders.nextStep(settled, "farmer", NOW), "Staff settled the problem. Waiting for the Buyer's Payment; Payouts follow.");
    assert.equal(orders.settledText(settled), "Settled at ₱479.00 of ₱579.00: the Farmer's Payout is ₱60.00 less, the Delivery Fee ₱40.00 less.");
    assert.equal(orders.settledText(arrived), null);
    // A collected Buyer Pickup can be reported too.
    const collected = order({status: "picked_up", fulfilment: "buyer_pickup", payment_requested_at: at(-2), total: "350.00"});
    assert.deepEqual(plain(orders.buyerActions({...collected, problem_reported_at: at(-1)}, NOW)), []);
    assert.equal(orders.nextStep({...collected, problem_reported_at: at(-1)}, "farmer", NOW), "A problem was reported. Staff will settle it.");
    assert.equal(orders.settledText({...collected, produce_total: "350.00", delivery_fee: "0.00", total: "0.00", problem_settled_at: at(0), farmer_shortfall: "350.00", delivery_fee_shortfall: "0.00"}), "Settled at ₱0.00 of ₱350.00: the Farmer's Payout is ₱350.00 less.");
});

test("a proposal key is made even where the page is not served over HTTPS", () => {
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
    // On plain http:// from another address (a phone or LAN testing),
    // browsers give no crypto.randomUUID, only crypto.getRandomValues.
    const insecure = {getRandomValues: (bytes) => require("node:crypto").getRandomValues(bytes)};
    const first = orders.idempotencyKey(insecure);
    assert.match(first, uuid);
    assert.notEqual(orders.idempotencyKey(insecure), first);
    assert.equal(orders.idempotencyKey({randomUUID: () => "from-the-browser"}), "from-the-browser");
});

test("taking a photo that the person cancels gives no photo, so the button works again", async () => {
    const input = {listeners: {}, addEventListener(type, listener) { this.listeners[type] = listener; }, click() {}, files: []};
    context.document = {createElement: () => input};
    const picking = orders.pickImage();
    assert.ok(input.listeners.cancel, "pickImage listens for the file chooser closing");
    input.listeners.cancel();
    assert.equal(await picking, null);
    delete context.document;
});

test("the ETA is labelled an estimate and invents no clock time before pickup (capstone ticket 02)", () => {
    const eta = (fields) => ({estimate: true, arrives_on: "2026-12-17", arrives_at: null, travel_minutes: 45, ...fields});
    assert.equal(orders.etaText(null, NOW), null);
    assert.equal(orders.etaText(eta(), NOW), "Tomorrow, the same day as pickup (about 45 min by road) · estimate");
    // 10:00Z is 6:00 PM in Manila; 45 minutes after a 5:15 PM pickup.
    assert.equal(orders.etaText(eta({arrives_on: "2026-12-16", arrives_at: at(0)}), NOW), "About 6:00 PM today · estimate");
    const accepted = order({status: "accepted", pickup_date: "2026-12-17", eta: eta()});
    const rows = plain(orders.view(accepted, "buyer", NOW).details);
    assert.deepEqual(rows.find(([label]) => label === "ETA"), ["ETA", "Tomorrow, the same day as pickup (about 45 min by road) · estimate"]);
    // No ETA, no row: an Order without a travel time shows nothing rather than a guess.
    assert.equal(plain(orders.view({...accepted, eta: null}, "farmer", NOW).details).find(([label]) => label === "ETA"), undefined);
});

test("the Buyer sees how many other Orders theirs travels with, as a count only (capstone ticket 10)", () => {
    const row = (fields, role = "buyer") => plain(orders.view(order({status: "accepted", ...fields}), role, NOW).details).find(([label]) => label === "Consolidated");
    assert.deepEqual(row({consolidated_with: 2}), ["Consolidated", "Travels with 2 other Orders to your area"]);
    assert.deepEqual(row({consolidated_with: 1}), ["Consolidated", "Travels with 1 other Order to your area"]);
    assert.equal(row({consolidated_with: 0}), undefined);
    assert.equal(row({}), undefined);
});
