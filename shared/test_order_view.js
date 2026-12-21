// The Order view-model (UI refresh ticket 06): ordersV3.view(order, role, now)
// gives every screen what to draw for an Order, for the Buyer, the Farmer or
// the Mover. Screens draw only what it returns.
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
// Wed Dec 16 2026, 6 PM in Manila: the time the server's fixtures are set
// from (shared/test_data, written by businesses/test_order_fixtures.py).
const {NOW, fixture: server} = require("./test_data/fixtures.js");
const HOUR = 3600 * 1000;
const at = (hours) => new Date(NOW + hours * HOUR).toISOString();
const order = (fields) => ({
    order_id: 12, status: "proposed", fulfilment: "mover", crop_name: "Tomato", farm_name: "Sunrise Farm",
    quantity_kg: "20.00", agreed_price_per_kg: "49.00", listing_price_per_kg: "50.00", produce_total: "980.00",
    delivery_fee: "229.00", distance_km: "12.40", total: "1209.00", pickup_date: "2026-12-17",
    history: [], has_arrival_photo: false, farmer_id: 9, ...fields,
});
// What a party may do is the server's to say (architecture ticket 01):
// `from: "<case>"` gives the Order the Available Actions the server sent for
// that case, to that party; the rest of the fields are drawn as given.
const withServer = ({from, ...fields}, role) => (from ? {...fields, actions: server(from, role).actions} : fields);
const view = (fields, role = "buyer") => plain(orders.view(order(withServer(fields, role)), role, NOW));
const tracker = (fields, role = "buyer") => view(fields, role).tracker.map((step) => `${step.label}:${step.state}`);
const actions = (fields, role = "buyer") => view(fields, role).actions.map((action) => `${action.key}:${action.kind}`);

const ARRIVED = {
    from: "arrived", status: "arrived", payment_requested_at: at(-2), pay_by: at(22), has_arrival_photo: true,
    mover: {name: "Haul", user_id: 30},
    history: [
        {status: "proposed", at: "2026-12-14T02:00:00Z", by: "buyer"},
        {status: "accepted", at: "2026-12-14T05:00:00Z", by: "farmer"},
        {status: "picked_up", at: "2026-12-16T01:00:00Z", by: "mover"},
        {status: "arrived", at: at(-2), by: "mover"},
    ],
};

test("a delivered Order that arrived is the Buyer's to pay", () => {
    const arrived = view(ARRIVED);
    assert.equal(arrived.bucket, "you");
    assert.equal(arrived.stage, "arrived");
    assert.equal(arrived.headline, "Ready to pay");
    assert.equal(arrived.tone, "you");
    assert.deepEqual(tracker(ARRIVED), ["Ordered:done", "Accepted:done", "On the way:done", "Arrived:now", "Paid:todo"]);
    assert.deepEqual(arrived.tracker.map((step) => step.day), ["Mon, Dec 14", "Mon, Dec 14", "Today", "Today", ""]);
    assert.equal(arrived.next, "It arrived. Pay ₱1,209.00 by tomorrow, 4:00 PM to complete the Order, or report a problem.");
    assert.deepEqual(actions(ARRIVED), ["pay:primary", "photo:plain", "message_farmer:plain", "message_mover:plain", "report_problem:danger"]);
});

test("a Buyer Pickup is tracked Ordered, Accepted, Collected, Paid, with no Arrived step", () => {
    const accepted = {from: "pickup", status: "accepted", fulfilment: "buyer_pickup", history: [{status: "proposed", at: at(-30)}, {status: "accepted", at: at(-5)}]};
    assert.deepEqual(tracker(accepted), ["Ordered:done", "Accepted:now", "Collected:todo", "Paid:todo"]);
    assert.equal(view(accepted).headline, "Collect it tomorrow");
    // Collecting it is the Buyer's move, so it needs them (code review P9):
    // Home's "Waiting on you" and the "Needs you" filter agree.
    assert.equal(view(accepted).bucket, "you");
    assert.equal(view(accepted).tone, "you");
    assert.equal(view(accepted).icon, "hand");
    // From the Farmer's side it is theirs too: mark it collected.
    assert.equal(view(accepted, "farmer").bucket, "you");
    assert.equal(view(accepted).next, "Collect the produce at the Farm tomorrow. You pay ₱1,209.00 once you have collected it. If it isn't collected by Sun, Dec 20, it lapses and you get a Strike.");
    const collected = {...accepted, from: "pickup_collected", status: "picked_up", payment_requested_at: at(-1)};
    assert.deepEqual(tracker(collected), ["Ordered:done", "Accepted:done", "Collected:now", "Paid:todo"]);
    assert.equal(view(collected).headline, "Ready to pay");
    assert.deepEqual(actions(collected), ["pay:primary", "message_farmer:plain", "report_problem:danger"]);
    assert.ok(!view(collected).details.some(([label]) => label === "Delivery Fee"));
    assert.deepEqual(view(collected).details.find(([label]) => label === "How it travels"), ["How it travels", "You collect it at the Farm"]);
});

test("an accepted delivery is coming on its Pickup Date and waits on others", () => {
    const accepted = view({from: "chosen", status: "accepted", pickup_date: "2026-12-20", mover: {name: "Haul", user_id: 30}});
    assert.equal(accepted.headline, "Coming Sun, Dec 20");
    assert.equal(accepted.bucket, "waiting");
    assert.equal(accepted.stage, "accepted");
    assert.equal(accepted.next, "Haul will carry it on Sun, Dec 20. You pay ₱1,209.00 once it has arrived.");
    assert.deepEqual(accepted.actions.map((action) => `${action.key}:${action.kind}`), ["message_farmer:plain", "message_mover:plain", "withdraw:danger"]);
    // No Mover chose it: the Buyer's choice is the main button.
    const unchosen = view({from: "unchosen", status: "accepted"});
    assert.equal(unchosen.headline, "No Mover: your choice");
    assert.equal(unchosen.bucket, "you");
    assert.deepEqual(unchosen.actions.map((action) => `${action.key}:${action.kind}`), ["unchosen_choice:primary", "message_farmer:plain", "withdraw:danger"]);
});

test("an overdue Payment is red and comes first", () => {
    const overdue = view({...ARRIVED, from: "overdue", pay_by: at(-2), payment_overdue_at: at(-1)});
    assert.equal(overdue.headline, "Payment overdue");
    assert.equal(overdue.tone, "danger");
    assert.equal(overdue.bucket, "you");
    assert.ok(overdue.rank < view(ARRIVED).rank);
    assert.ok(view(ARRIVED).rank < view({status: "proposed"}).rank);
    // For the Farmer the overdue Payment is red but not theirs to act on.
    const farmerSide = view({...ARRIVED, from: "overdue", pay_by: at(-2), payment_overdue_at: at(-1)}, "farmer");
    assert.equal(farmerSide.tone, "danger");
    assert.equal(farmerSide.bucket, "waiting");
});

test("a reported problem waits for Staff", () => {
    const reported = view({...ARRIVED, from: "problem", problem_kind: "damaged", problem_reported_at: at(-1), problem_note: "Crushed"});
    assert.equal(reported.headline, "Problem reported");
    assert.equal(reported.bucket, "waiting");
    assert.equal(reported.tone, "wait");
    assert.deepEqual(reported.notes, ["Problem reported (Damaged): Crushed"]);
});

test("an ended Order is past, grey, and its tracker shows the steps it never reached as off", () => {
    const withdrawn = {status: "withdrawn", history: [{status: "proposed", at: "2026-12-14T02:00:00Z"}, {status: "accepted", at: "2026-12-14T05:00:00Z"}, {status: "withdrawn", at: at(-1)}]};
    const ended = view(withdrawn);
    assert.equal(ended.bucket, "past");
    assert.equal(ended.stage, "ended");
    assert.equal(ended.tone, "ended");
    assert.equal(ended.headline, "Withdrawn");
    assert.deepEqual(tracker(withdrawn), ["Ordered:done", "Accepted:done", "On the way:off", "Arrived:off", "Paid:off"]);
    assert.deepEqual(ended.actions.map((action) => action.key), ["message_farmer"]);
    const unpaid = view({status: "unpaid"});
    assert.equal(unpaid.headline, "Closed as Unpaid");
    assert.equal(unpaid.stage, "ended");
    const completed = view({status: "completed", history: [{status: "completed", at: at(-1)}]});
    assert.equal(completed.bucket, "past");
    assert.equal(completed.tone, "done");
    assert.equal(completed.headline, "Completed");
    assert.deepEqual(completed.tracker.map((step) => step.state), ["done", "done", "done", "done", "done"]);
    assert.equal(completed.tracker[4].day, "Today");
    assert.ok(completed.rank < ended.rank);
});

test("every row names the Farm from the Order's own data and can be found by crop, Farm or number", () => {
    const shown = view({status: "proposed"});
    assert.equal(shown.farm, "Sunrise Farm");
    assert.equal(shown.title, "Tomato · 20 kg");
    assert.equal(shown.total, "₱1,209.00");
    assert.match(shown.search, /tomato/);
    assert.match(shown.search, /sunrise farm/);
    assert.match(shown.search, /#12/);
    assert.equal(view({status: "proposed", farm_name: null}).farm, "");
});

test("the Buyer's Details read in shared formats, and the Timeline names who did what", () => {
    const shown = view(ARRIVED);
    assert.deepEqual(shown.details, [
        ["Quantity", "20 kg"],
        ["Your price", "₱49.00 per kg"],
        ["Produce", "₱980.00"],
        ["Delivery Fee", "₱229.00 · 12.4 km"],
        ["Total", "₱1,209.00"],
        ["How it travels", "Haul delivers"],
        ["Pickup Date", "Tomorrow"],
        ["Pay by", "Tomorrow, 4:00 PM"],
    ]);
    // The reader is "You"; the others by name (UI refresh ticket 19).
    assert.deepEqual(shown.timeline[0], {label: "Proposed", when: "Mon, Dec 14, 10:00 AM", by: "You", note: ""});
    assert.equal(shown.timeline[1].by, "Sunrise Farm");
});

test("the Farmer sees what to do from their side", () => {
    const proposed = view({from: "proposed", status: "proposed", buyer_id: 7, buyer_record: {strikes: 1, completed_orders: 3}}, "farmer");
    assert.equal(proposed.headline, "Accept or decline");
    assert.equal(proposed.bucket, "you");
    assert.deepEqual(proposed.actions.map((action) => `${action.key}:${action.kind}`), ["accept:primary", "message_buyer:plain", "decline:danger"]);
    assert.deepEqual(proposed.details.find(([label]) => label === "Agreed price"), ["Agreed price", "₱49.00 per kg (listed at ₱50.00)"]);
    assert.deepEqual(proposed.details.find(([label]) => label === "Buyer's record"), ["Buyer's record", "3 Completed Orders · 1 Strike"]);
    const delivers = view({from: "farmer_delivers", status: "accepted", fulfilment: "farmer_delivers"}, "farmer");
    assert.equal(delivers.headline, "Deliver tomorrow");
    assert.equal(delivers.next, "Deliver tomorrow. Mark it picked up when you set off.");
    assert.equal(view({from: "pickup", status: "accepted", fulfilment: "buyer_pickup"}, "farmer").headline, "Buyer collects tomorrow");
    assert.equal(view({...ARRIVED}, "farmer").headline, "Waiting for payment");
    assert.equal(view({...ARRIVED}, "farmer").bucket, "waiting");
});

test("the Mover is asked to put a Delivery on a Trip, then to collect and deliver it", () => {
    const delivery = {from: "chosen", status: "accepted", buyer_id: 7, weight_kg: "20.00", quantity_kg: undefined};
    const untripped = view(delivery, "mover");
    assert.equal(untripped.headline, "Add to a Trip");
    assert.deepEqual(untripped.actions.map((action) => `${action.key}:${action.kind}`), ["add_to_trip:primary", "message_buyer:plain", "message_farmer:plain", "give_back:danger"]);
    assert.equal(untripped.title, "Tomato · 20 kg");
    const onTrip = view({...delivery, from: "on_trip", trip_id: 4}, "mover");
    assert.equal(onTrip.headline, "Collect it tomorrow");
    assert.equal(onTrip.next, "Collect it at the Farm tomorrow. Mark it picked up when you set off.");
    const carrying = view({...delivery, from: "picked_up", status: "picked_up", trip_id: 4}, "mover");
    assert.equal(carrying.headline, "Mark it arrived");
    assert.equal(carrying.actions[0].key, "arrived");
    assert.equal(view({...delivery, from: "picked_up", status: "picked_up"}, "buyer").headline, "On the way");
});

// The Mover portal (UI refresh ticket 11): an Open Delivery as
// open-deliveries/ sends it, which the page marks open: true.
const OPEN = {
    from: "accepted", order_id: 21, open: true, crop_name: "Rice", weight_kg: "50.00", pickup_date: "2026-12-17", delivery_fee: "180.76", distance_km: "21.96",
    route_attribution: "(© OpenStreetMap contributors)", buyer_record: {completed_orders: 2, strikes: 0},
    pickup_area: {barangay: "San Juan", municipality_city: "Arayat", province: "Pampanga"},
    dropoff_area: {barangay: "", municipality_city: "Malolos", province: "Bulacan"},
};
const moverView = (fields) => plain(orders.view(withServer(fields, "mover"), "mover", NOW));

test("an Open Delivery is the Mover's to choose, with its Delivery Fee and where it goes", () => {
    const open = moverView(OPEN);
    assert.equal(open.bucket, "you");
    assert.equal(open.headline, "Pickup tomorrow");
    assert.deepEqual(open.actions.map((action) => `${action.key}:${action.kind}`), ["choose:primary"]);
    assert.equal(open.total, "₱180.76");
    assert.equal(open.route, "Arayat, Pampanga → Malolos, Bulacan");
    assert.equal(open.next, "Choose it to carry it: the first Mover to choose it gets it. You then collect it at the Farm tomorrow.");
    assert.ok(open.search.includes("arayat"));
    assert.deepEqual(open.details.map(([label]) => label), ["Quantity", "Delivery Fee", "Pickup Date", "Buyer's record"]);
});

test("a Mover's own Delivery shows its Delivery Fee as the amount and says what follows arrival", () => {
    const mine = moverView({...OPEN, from: "arrived", open: undefined, status: "arrived", trip_id: 4, buyer_id: 7, farmer_id: 9});
    assert.equal(mine.total, "₱180.76");
    assert.equal(mine.headline, "Arrived");
    assert.equal(mine.next, "Delivered. Your Delivery Fee is paid out once the Buyer pays.");
    assert.equal(moverView({...OPEN, from: "chosen", open: undefined, status: "accepted", pickup_area: null, dropoff_area: null}).route, "");
});

test("the main actions carry an icon for their button, in every role (code review P2)", () => {
    const icons = (fields, role) => Object.fromEntries(view(fields, role).actions.map((action) => [action.key, action.icon]));
    assert.deepEqual(icons(ARRIVED, "buyer"), {pay: "wallet", photo: "image", message_farmer: "message-circle", message_mover: "message-circle", report_problem: "flag"});
    assert.equal(icons({from: "chosen", status: "accepted", pickup_date: "2026-12-20"}, "buyer").withdraw, "circle-x");
    assert.deepEqual(icons({from: "proposed", status: "proposed", buyer_id: 7}, "farmer"), {accept: "check", message_buyer: "message-circle", decline: "x"});
    assert.equal(icons({from: "accepted", open: true}, "mover").choose, "hand");
    const carrying = {from: "picked_up", status: "picked_up", trip_id: 3, buyer_id: 7};
    assert.equal(icons(carrying, "mover").arrived, "camera");
    assert.equal(icons({from: "on_trip", status: "accepted", trip_id: 3}, "mover").picked_up, "truck");
});

// Colour by viewer (UI refresh ticket 18, owner's decision of 2026-12-18):
// the same state can mean "done" to one party and "waiting" to another.
test("an Arrived Order is green for the Mover, whose job is done, and amber for the Farmer and Buyer still waiting for payment", () => {
    // Arrived but not asked to pay (an Order from before ticket 40): the
    // server offers the Buyer only the photo, as for a Completed Order.
    const waiting = {...ARRIVED, from: "completed", payment_requested_at: null, pay_by: null};
    assert.equal(view(ARRIVED, "mover").tone, "done");
    assert.equal(view(ARRIVED, "mover").icon, "circle-check");
    assert.equal(view(ARRIVED, "farmer").tone, "wait");
    assert.equal(view(waiting, "buyer").tone, "wait");
    // Paying is still the Buyer's own move, drawn in their accent.
    assert.equal(view(ARRIVED, "buyer").tone, "you");
});

test("an Order closed as Unpaid is red for the Buyer, whom it blocks, and grey for the Farmer and Mover", () => {
    const unpaid = {status: "unpaid", mover: {name: "Haul", user_id: 30}};
    assert.equal(view(unpaid, "buyer").tone, "danger");
    assert.equal(view(unpaid, "buyer").bucket, "past");
    assert.equal(view(unpaid, "farmer").tone, "ended");
    assert.equal(view(unpaid, "mover").tone, "ended");
});

test("an Order's Details give its Freshness with the estimate wording, for every party (capstone ticket 01)", () => {
    const freshness = {harvested_at: "2026-12-14T08:00:00+08:00", good_until: "2026-12-18", best_before: "2026-12-19", days_left: 3, level: "use_soon"};
    for (const role of ["buyer", "farmer", "mover"]) {
        assert.deepEqual(view({status: "accepted", freshness}, role).details.find(([label]) => label === "Freshness"),
            ["Freshness", "Use soon · good until Fri, Dec 18. An estimate from the harvest date and the crop's shelf life, not proof of quality."], role);
    }
    assert.ok(!view({status: "accepted", freshness: null}).details.some(([label]) => label === "Freshness"));
});
