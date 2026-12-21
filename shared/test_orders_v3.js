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
// The Orders below are the server's own (shared/test_data, written by
// businesses/test_order_fixtures.py), so these tests and the server can't
// drift. NOW is the time every fixture is set from.
const {NOW, fixture: server} = require("./test_data/fixtures.js");
const HOUR = 3600 * 1000;
const at = (hours) => new Date(NOW + hours * HOUR).toISOString();
const order = (fields) => ({status: "proposed", fulfilment: "mover", history: [], has_arrival_photo: false, ...fields});
const plain = (value) => JSON.parse(JSON.stringify(value));
// The buttons an Order shows, from the Available Actions the server sent
// (architecture ticket 01); messaging is left out. One the server holds
// back for now reads "key (off)".
const buttons = (shown, role) => plain(orders.view(shown, role, NOW).actions)
    .filter((action) => !action.key.startsWith("message_"))
    .map((action) => (action.available ? action.key : `${action.key} (off)`));

test("the screens draw the server's Available Actions and keep no rules of their own", () => {
    // The server's list is what is drawn (main move first), whatever
    // the Order's fields say.
    const arrived = server("arrived", "buyer");
    assert.deepEqual(buttons(arrived, "buyer"), ["pay", "photo", "report_problem"]);
    assert.deepEqual(buttons({...arrived, actions: []}, "buyer"), []);
    assert.deepEqual(buttons({...arrived, actions: [{action: "photo", available: true}]}, "buyer"), ["photo"]);
    // An Order from a server that sends no actions shows no buttons.
    const {actions: _sent, ...older} = arrived;
    assert.deepEqual(buttons(older, "buyer"), []);
    for (const name of ["owes", "canReport", "buyerActions", "farmerActions", "moverActions", "collectBy", "withdrawGivesStrike"]) {
        assert.equal(orders[name], undefined, `${name} is the server's to decide`);
    }
});

test("a delivered Order is paid once it has arrived, not on acceptance (ticket 40)", () => {
    assert.deepEqual(buttons(server("proposed", "buyer"), "buyer"), ["withdraw"]);
    assert.deepEqual(buttons(server("accepted", "buyer"), "buyer"), ["withdraw"]);
    assert.deepEqual(buttons(server("picked_up", "buyer"), "buyer"), []);
    const arrived = server("arrived", "buyer");
    assert.deepEqual(buttons(arrived, "buyer"), ["pay", "photo", "report_problem"]);
    // A reported problem pauses the Payment until Staff settle it.
    assert.deepEqual(buttons(server("problem", "buyer"), "buyer"), ["photo"]);
    assert.deepEqual(buttons(server("completed", "buyer"), "buyer"), ["photo"]);
    assert.match(orders.nextStep(order({status: "accepted", mover: {name: "Haul"}, pickup_date: "2026-12-20", total: "579.00"}), "buyer", NOW), /^Haul will carry it on Sun, Dec 20\. You pay ₱579\.00 once it has arrived\.$/);
    assert.equal(orders.nextStep(server("arrived", "farmer"), "farmer", NOW), "Arrived. Waiting for V3 Buyer's Payment; Payouts follow.");
    assert.match(orders.nextStep(arrived, "buyer", NOW), /^It arrived\. Pay ₱404\.00 by tomorrow.* to complete the Order, or report a problem\.$/);
    const states = (fields) => plain(orders.steps(order(fields))).map((step) => `${step.status}:${step.state}`);
    assert.deepEqual(states({status: "accepted"}), ["proposed:done", "accepted:current", "picked_up:todo", "arrived:todo", "completed:todo"]);
    assert.deepEqual(states({status: "completed"}), ["proposed:done", "accepted:done", "picked_up:done", "arrived:done", "completed:done"]);
});

test("while the Buyer's Payment is in progress, Report a problem is off and says why (architecture ticket 01, Q3)", () => {
    // This was once allowed here; the server refuses it, so the screen draws
    // it off, with the server's reason.
    const paying = server("paying", "buyer");
    assert.equal(paying.payment.status, "pending");
    assert.deepEqual(buttons(paying, "buyer"), ["pay", "photo", "report_problem (off)"]);
    const report = plain(orders.view(paying, "buyer", NOW).actions).find((action) => action.key === "report_problem");
    assert.equal(report.reason, "Your Payment for this Order is in progress. Report a problem only if it fails.");
    // Pay is still the main move, so the Order needs the Buyer.
    assert.equal(orders.view(paying, "buyer", NOW).bucket, "you");
});

test("paying is the Buyer's only confirmation: there is no confirm step (ticket 41)", () => {
    assert.deepEqual(buttons(server("arrived", "buyer"), "buyer"), ["pay", "photo", "report_problem"]);
    assert.ok(!orders.ACTIVE.includes("paid"));
});

test("the unchosen choice shows only when the server sends it", () => {
    const unchosen = server("unchosen", "buyer");
    assert.deepEqual(buttons(unchosen, "buyer"), ["unchosen_choice", "withdraw"]);
    assert.equal(orders.nextStep(unchosen, "buyer", NOW), "No Mover chose this delivery. Cancel it, or collect it yourself with no Delivery Fee.");
    assert.equal(orders.view(unchosen, "buyer", NOW).headline, "No Mover: your choice");
    // The hints stay for the mobile app; the screens read the actions.
    assert.equal(unchosen.unchosen_choice_open, true);
    assert.deepEqual(buttons({...unchosen, unchosen_choice_open: false}, "buyer"), ["unchosen_choice", "withdraw"]);
    assert.deepEqual(buttons({...server("accepted", "buyer"), unchosen_choice_open: true}, "buyer"), ["withdraw"]);
});

test("the Farmer marks only the Orders they carry", () => {
    assert.deepEqual(buttons(server("proposed", "farmer"), "farmer"), ["accept", "decline"]);
    assert.deepEqual(buttons(server("accepted", "farmer"), "farmer"), []);
    assert.deepEqual(buttons(server("farmer_delivers", "farmer"), "farmer"), ["picked_up"]);
    assert.deepEqual(buttons(server("farmer_delivers_picked_up", "farmer"), "farmer"), ["arrived"]);
    assert.deepEqual(buttons(server("picked_up", "farmer"), "farmer"), []);
});

test("the Mover chooses a Delivery, puts it on a Trip, collects and delivers it, and may give it back", () => {
    assert.deepEqual(buttons({...server("accepted", "mover"), open: true}, "mover"), ["choose"]);
    // With Ratings Due, choosing waits until the Mover rates or skips.
    const due = {...server("accepted", "mover_ratings_due"), open: true};
    assert.deepEqual(buttons(due, "mover"), ["choose (off)"]);
    assert.match(plain(orders.view(due, "mover", NOW).actions)[0].reason, /rate/i);
    assert.deepEqual(buttons(server("chosen", "mover"), "mover"), ["add_to_trip", "give_back"]);
    assert.deepEqual(buttons(server("on_trip", "mover"), "mover"), ["picked_up", "give_back"]);
    assert.deepEqual(buttons(server("picked_up", "mover"), "mover"), ["arrived"]);
    assert.deepEqual(buttons(server("arrived", "mover"), "mover"), ["photo"]);
});

test("giving back or withdrawing brings a Strike from when the server says (ticket 42)", () => {
    // Both fixtures' Pickup Date is tomorrow, so the free time ended at
    // midnight in Manila, 24 hours before it.
    const accepted = server("accepted", "buyer");
    assert.equal(Date.parse(accepted.actions[0].deadline.at), Date.parse("2026-12-16T00:00:00+08:00"));
    assert.equal(orders.strikeNow(accepted, "withdraw", NOW), true);
    assert.equal(orders.strikeNow(accepted, "withdraw", Date.parse("2026-12-16T00:00:00+08:00") - 1), false);
    assert.equal(orders.strikeNow(server("chosen", "mover"), "give_back", NOW), true);
    // A Proposed Order is free to withdraw.
    assert.equal(orders.strikeNow(server("proposed", "buyer"), "withdraw", NOW), false);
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
    const accepted = server("pickup", "buyer");
    // Collecting it has no button, but it is the Buyer's move.
    assert.deepEqual(buttons(accepted, "buyer"), ["collect", "withdraw"]);
    assert.equal(orders.view(accepted, "buyer", NOW).bucket, "you");
    assert.deepEqual(buttons(server("pickup_collected", "buyer"), "buyer"), ["pay", "report_problem"]);
    assert.deepEqual(buttons(server("pickup", "farmer"), "farmer"), ["collected"]);
    assert.deepEqual(buttons(server("pickup_collected", "farmer"), "farmer"), []);
    assert.equal(orders.nextStep(accepted, "buyer", NOW), "Collect the produce at the Farm tomorrow. You pay ₱175.00 once you have collected it. If it isn't collected by Sun, Dec 20, it lapses and you get a Strike.");
    assert.match(orders.nextStep(server("pickup_collected", "buyer"), "buyer", NOW), /^You collected it\. Pay ₱175\.00 by tomorrow.* to complete the Order, or report a problem\.$/);
    assert.equal(orders.nextStep(pickup({status: "picked_up"}), "farmer", NOW), "The Buyer collected it. Waiting for their Payment; your Payout follows.");
    const states = (fields) => plain(orders.steps(pickup(fields))).map((step) => `${step.status}:${step.state}`);
    assert.deepEqual(states({status: "picked_up"}), ["proposed:done", "accepted:done", "picked_up:current", "completed:todo"]);
    // There is no Paid step, even for an Order paid first under the old flow
    // (ticket 41); its history still names it.
    const history = [{status: "proposed"}, {status: "accepted"}, {status: "paid"}];
    assert.deepEqual(states({status: "accepted", history}), ["proposed:done", "accepted:current", "picked_up:todo", "completed:todo"]);
});

test("a Buyer Pickup not collected within 3 days after its Pickup Date lapses (ticket 45)", () => {
    // The server says when it lapses: the start of the 4th day after the
    // Pickup Date (Dec 17) in Manila, so Dec 20 is the last day.
    assert.equal(orders.collectDay(server("pickup", "buyer")), "2026-12-20");
    assert.equal(orders.collectDay(server("pickup", "farmer")), "2026-12-20");
    assert.equal(orders.collectDay(server("accepted", "buyer")), null);
    assert.equal(orders.nextStep(server("pickup", "farmer"), "farmer", NOW), "V3 Buyer collects tomorrow. Mark it collected when they come.");
    const lapsed = order({fulfilment: "buyer_pickup", status: "lapsed"});
    assert.equal(orders.nextStep(lapsed, "buyer"), "Lapsed: not collected within 3 days after the Pickup Date.");
    assert.equal(orders.nextStep(lapsed, "farmer"), "Lapsed: not collected within 3 days after the Pickup Date.");
});

test("a late switch to Buyer Pickup counts the 3 days from the switch (2026-12-17)", () => {
    // Pickup Date Dec 14; switched on Dec 16 in Manila: Dec 19 is the last day.
    const switched = server("pickup_switched", "buyer");
    assert.equal(orders.collectDay(switched), "2026-12-19");
    assert.equal(orders.nextStep(switched, "buyer", NOW), "Collect the produce at the Farm by Sat, Dec 19. You pay ₱175.00 once you have collected it. If it isn't collected by then, it lapses and you get a Strike.");
    assert.equal(orders.nextStep(server("pickup_switched", "farmer"), "farmer", NOW), "V3 Buyer collects by Sat, Dec 19. Mark it collected when they come.");
    assert.equal(orders.nextStep({...switched, status: "lapsed"}, "buyer"), "Lapsed: not collected within 3 days after switching to Buyer Pickup.");
});

test("the switch to Buyer Pickup is in the Order's history (architecture ticket 03)", () => {
    // The server's entry keeps the status it was made in (Accepted) and says
    // what it was with `type`; status steps and the tracker skip it.
    const switched = server("pickup_switched", "buyer");
    assert.deepEqual(switched.history.map((item) => `${item.type}:${item.status}`), ["status:proposed", "status:accepted", "switched_to_buyer_pickup:accepted"]);
    const timeline = plain(orders.view(switched, "buyer", NOW).timeline);
    assert.deepEqual(timeline.map((item) => item.label), ["Proposed", "Accepted", "Switched to Buyer Pickup"]);
    assert.deepEqual(timeline[2], {label: "Switched to Buyer Pickup", when: timeline[2].when, by: "You", note: "No Mover chose the Delivery"});
    const accepted = plain(orders.view(switched, "buyer", NOW).tracker).find((step) => step.key === "accepted");
    const acceptedAt = switched.history[1].at;
    assert.equal(accepted.day, plain(orders.view({...switched, history: switched.history.slice(0, 2)}, "buyer", NOW).tracker).find((step) => step.key === "accepted").day);
    assert.notEqual(acceptedAt, switched.history[2].at);
    // A cancelled Order's reason is its last cancellation's note, whatever
    // other entries follow; entries from before `type` count as status changes.
    const cancelled = order({status: "cancelled", history: [{status: "cancelled", note: "Hail"}, {type: "switched_to_buyer_pickup", status: "cancelled", note: "Other"}]});
    assert.equal(orders.nextStep(cancelled, "farmer"), "Cancelled: Hail");
});

test("the Buyer sees when to pay by, an overdue Payment, and Unpaid (ticket 43)", () => {
    assert.match(orders.nextStep(server("arrived", "buyer"), "buyer", NOW), /^It arrived\. Pay ₱404\.00 by .+ to complete the Order, or report a problem\.$/);
    const overdue = server("overdue", "buyer");
    assert.equal(orders.nextStep(overdue, "buyer", NOW), "Your Payment of ₱404.00 is overdue. Pay now, or report a problem; until you pay, you can't propose new Orders.");
    assert.deepEqual(buttons(overdue, "buyer"), ["pay", "photo", "report_problem"]);
    assert.equal(orders.view(overdue, "buyer", NOW).tone, "danger");
    assert.equal(orders.nextStep(server("overdue", "farmer"), "farmer", NOW), "V3 Buyer's Payment is overdue; Farm to Home Staff are chasing it.");
    const unpaid = server("unpaid", "buyer");
    assert.ok(orders.ENDED.includes("unpaid"));
    assert.equal(orders.STATUS.unpaid, "Unpaid");
    assert.deepEqual(buttons(unpaid, "buyer"), ["photo"]);
    assert.equal(orders.view(unpaid, "buyer", NOW).tone, "danger");
    assert.equal(orders.nextStep(unpaid, "buyer", NOW), "Closed as Unpaid: you never paid, so nobody was paid. You can't propose new Orders until Farm to Home lifts the block.");
    assert.equal(orders.nextStep(server("unpaid", "farmer"), "farmer", NOW), "Closed as Unpaid: V3 Buyer never paid, so nobody was paid.");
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
    const reported = server("problem", "buyer");
    assert.deepEqual(buttons(reported, "buyer"), ["photo"]);
    assert.equal(orders.nextStep(reported, "buyer", NOW), "A problem was reported. Staff will settle it.");
    assert.equal(orders.problemText(reported), "Problem reported (Damaged): Crushed");
    // Settled: the Buyer pays the settled amount in a fresh 24 hours, and can't report again.
    const settled = server("settled", "buyer");
    assert.deepEqual(buttons(settled, "buyer"), ["pay", "photo"]);
    assert.match(orders.nextStep(settled, "buyer", NOW), /^Staff settled the problem you reported\. Pay ₱150\.00 by .+ to complete the Order\.$/);
    assert.equal(orders.nextStep(server("settled", "farmer"), "farmer", NOW), "Staff settled the problem. Waiting for V3 Buyer's Payment; Payouts follow.");
    assert.equal(orders.settledText(settled), "Settled at ₱150.00 of ₱404.00: the Farmer's Payout is ₱50.00 less, the Delivery Fee ₱204.00 less.");
    assert.equal(orders.settledText(server("arrived", "buyer")), null);
    // A collected Buyer Pickup can be reported too.
    const collected = order({status: "picked_up", fulfilment: "buyer_pickup", payment_requested_at: at(-2), total: "350.00"});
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
