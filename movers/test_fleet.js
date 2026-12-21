// The Mover's Trips, Vehicles, Drivers and Payouts, as the page shows them
// (UI refresh ticket 12): window.moverFleet in movers/static/movers/fleet.js.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const context = {window: {}};
const load = (file) => vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", file), "utf8"), context);
load("shared/static/shared/format.js");
// A stop's state comes from the Order view-model (code review S6).
load("shared/static/shared/orders_v3.js");
load("movers/static/movers/fleet.js");
const fleet = context.window.moverFleet;
// Plain copies, so deepEqual doesn't trip on the sandbox's prototypes.
const plain = (value) => JSON.parse(JSON.stringify(value));

// Noon on Fri, Dec 18, 2026 in Manila.
const NOW = Date.parse("2026-12-18T04:00:00Z");
const ARAYAT = {barangay: "San Juan", municipality_city: "Arayat", province: "Pampanga"};
const MALOLOS = {barangay: "", municipality_city: "Malolos", province: "Bulacan"};
const TARLAC = {barangay: "", municipality_city: "Capas", province: "Tarlac"};
const ELF = {vehicle_id: 2, truck_model: "Isuzu Elf", plate_number: "NBC 1234", max_weight_capacity_kg: "1000.00"};
const VAN = {vehicle_id: 3, truck_model: "", plate_number: "NBC 5678", max_weight_capacity_kg: "500.00"};
const ANA = {driver_id: 5, full_name: "Ana Cruz", phone_number: "+639171234567", licence_number: "N01"};
const RICO = {driver_id: 6, full_name: "Rico Mendoza", phone_number: "+639170000000", licence_number: "N02"};
const trip = (trip_id, fields) => ({trip_id, trip_status: 2, vehicle_id: 2, driver_id: 5, driver_name: "Ana Cruz", flow: "v3", eta: null, weight_utilization_pct: "5.00", order_ids: [], ...fields});
// Each Delivery carries the Available Actions the server gave the Mover for
// the same state (architecture ticket 01; shared/test_data).
const {actions: serverActions} = require("../shared/test_data/fixtures.js");
const serverCase = ({status, trip_id}) => (status === "accepted" ? (trip_id ? "on_trip" : "chosen") : status);
const delivery = (order_id, fields) => {
    const shown = {order_id, status: "accepted", crop_name: "Tomato", weight_kg: "20.00", pickup_date: "2026-12-18", pickup_area: ARAYAT, dropoff_area: MALOLOS, ...fields};
    return {actions: serverActions(serverCase(shown), "mover"), ...shown};
};

test("a Trip reads as a run sheet: plate, Driver, stops in order with their areas, total kg and Pickup Date", () => {
    const [sheet] = fleet.sheets([trip(4, {order_ids: [13, 12]})], {
        deliveries: [
            delivery(12, {status: "picked_up", trip_id: 4}),
            delivery(13, {status: "arrived", trip_id: 4, crop_name: "Rice", weight_kg: "30.00", pickup_date: "2026-12-17", dropoff_area: TARLAC}),
        ],
        vehicles: [ELF],
        drivers: [ANA],
    }, NOW);
    assert.deepEqual(plain(sheet), {
        id: 4,
        title: "Trip #4",
        status: "In transit",
        tone: "you",
        group: "road",
        vehicle: "NBC 1234 · Isuzu Elf",
        driver: "Ana Cruz",
        phone: "+639171234567",
        pickup: "Yesterday",
        load: "50 kg of 1,000 kg",
        eta: "",
        stops: [
            {orderId: 13, title: "Rice · 30 kg", route: "Arayat, Pampanga → Capas, Tarlac", state: "Arrived", tone: "done", href: "#orders/13"},
            {orderId: 12, title: "Tomato · 20 kg", route: "Arayat, Pampanga → Malolos, Bulacan", state: "Mark it arrived", tone: "you", href: "#orders/12"},
        ],
        older: false,
        canSuggest: false,
        suggestion: "",
        pickupOrder: [],
    });
});

test("each stop shows its ETA, and a Trip's worked-out ETA is labelled an estimate (capstone ticket 02)", () => {
    const sameDay = {estimate: true, arrives_on: "2026-12-18", arrives_at: null, travel_minutes: 45};
    const clock = {estimate: true, arrives_on: "2026-12-18", arrives_at: "2026-12-18T06:30:00Z", travel_minutes: 45};
    const stops = [{order_id: 13, dropoff_sequence: 1, eta: clock}, {order_id: 12, dropoff_sequence: 2, eta: sameDay}, {order_id: 11, dropoff_sequence: 3, eta: null}];
    const [sheet] = fleet.sheets([trip(4, {order_ids: [13, 12, 11], stops, eta: "2026-12-18T06:30:00Z", eta_is_estimate: true})], {
        deliveries: [delivery(13, {status: "picked_up", trip_id: 4}), delivery(12, {trip_id: 4}), delivery(11, {trip_id: 4})],
    }, NOW);
    assert.equal(sheet.eta, "Today, 2:30 PM · estimate");
    assert.deepEqual(plain(sheet.stops).map((item) => item.eta), ["About 2:30 PM today · estimate", "Today, the same day as pickup (about 45 min by road) · estimate", undefined]);
    // An ETA the Mover typed is theirs, not an estimate.
    const [typed] = fleet.sheets([trip(5, {eta: "2026-12-18T06:30:00Z", eta_is_estimate: false})], {}, NOW);
    assert.equal(typed.eta, "Today, 2:30 PM");
});

test("a Planned v3 Trip offers a suggested stop order, labelled a suggestion, with both sequences (capstone ticket 13)", () => {
    const [planned] = fleet.sheets([trip(4, {trip_status: 1, order_ids: [12, 13]})], {deliveries: [delivery(12, {trip_id: 4}), delivery(13, {trip_id: 4})]}, NOW);
    assert.equal(planned.canSuggest, true);
    assert.equal(planned.suggestion, "");
    assert.deepEqual(plain(planned.pickupOrder), []);
    const route = {suggestion: true, estimate: true, total_km: "70.00", total_minutes: 70, stops: []};
    const [suggested] = fleet.sheets([trip(4, {trip_status: 1, order_ids: [13, 12], pickup_order_ids: [12, 13], route})], {deliveries: [delivery(12, {trip_id: 4}), delivery(13, {trip_id: 4, crop_name: "Rice"})]}, NOW);
    assert.equal(suggested.suggestion, "Suggested stop order: 70 km, about 1 h 10 min of driving (a suggestion, not counting stops)");
    assert.deepEqual(plain(suggested.pickupOrder), ["Tomato · 20 kg", "Rice · 20 kg"]);
    assert.deepEqual(plain(suggested.stops).map((item) => item.orderId), [13, 12]);
    // On the road, or an older Trip: the order is the Driver's.
    assert.equal(fleet.sheets([trip(5, {trip_status: 2})], {}, NOW)[0].canSuggest, false);
    assert.equal(fleet.sheets([trip(6, {trip_status: 1, flow: "v1"})], {}, NOW)[0].canSuggest, false);
});

test("Trips on the road come first, then planned ones, then completed ones, newest first in each", () => {
    const trips = [trip(9, {trip_status: 3}), trip(8, {trip_status: 1}), trip(7, {trip_status: 2}), trip(6, {trip_status: 3}), trip(5, {trip_status: 2})];
    assert.deepEqual(fleet.sheets(trips, {}, NOW).map((sheet) => [sheet.id, sheet.status]), [
        [7, "In transit"], [5, "In transit"], [8, "Planned"], [9, "Completed"], [6, "Completed"],
    ]);
});

test("a completed Trip whose Deliveries have left the list still says what it carried, from its load", () => {
    // 5% of a 1,000 kg Vehicle: 50 kg. Its Orders are completed and no longer listed.
    const [sheet] = fleet.sheets([trip(4, {trip_status: 3, order_ids: [11], weight_utilization_pct: "5.00"})], {vehicles: [ELF]}, NOW);
    assert.equal(sheet.load, "50 kg of 1,000 kg");
    assert.equal(sheet.pickup, "");
    assert.deepEqual(plain(sheet.stops), [{orderId: 11, title: "Order #11", route: "", state: "Completed", tone: "done", href: ""}]);
});

test("an older (v1/v2) Trip takes its stops from the older deliveries", () => {
    const [sheet] = fleet.sheets([trip(2, {trip_status: 1, flow: "v1", order_ids: [3]})], {
        older: [{order_id: 3, trip_id: 2, quantity_kg: "15.50", delivery_date: "2026-12-19", reservation_status: "reserved", pickup_address: {street_address: "Purok 3", ...ARAYAT}, destination_address: {street_address: "12 Rizal St", ...MALOLOS}}],
        vehicles: [ELF],
    }, NOW);
    assert.deepEqual(plain(sheet.stops), [{orderId: 3, title: "Order #3 · 15.5 kg", route: "Arayat, Pampanga → Malolos, Bulacan", state: "", tone: "ended", href: "#deliveries"}]);
    assert.equal(sheet.pickup, "Tomorrow");
    assert.equal(sheet.load, "15.5 kg of 1,000 kg");
    assert.equal(sheet.older, true);
});

test("the Driver and Vehicle pickers mark who is on an active Trip, and can't pick them", () => {
    // Trip 4 is in transit and Trip 5 planned: both hold their Carrier. Trip 3 is done.
    const trips = [trip(4, {driver_id: 5, vehicle_id: 2}), trip(5, {trip_status: 1, driver_id: 7, vehicle_id: 9}), trip(3, {trip_status: 3, driver_id: 6, vehicle_id: 3})];
    assert.deepEqual(plain(fleet.driverChoices([ANA, RICO], trips)), [
        {value: 5, label: "Ana Cruz · on Trip #4", busy: true},
        {value: 6, label: "Rico Mendoza", busy: false},
    ]);
    assert.deepEqual(plain(fleet.vehicleChoices([ELF, VAN], trips)), [
        {value: 2, label: "NBC 1234 · Isuzu Elf · up to 1,000 kg · on Trip #4", busy: true},
        {value: 3, label: "NBC 5678 · up to 500 kg", busy: false},
    ]);
    assert.deepEqual(plain(fleet.busy(trips)), {drivers: {5: 4, 7: 5}, vehicles: {2: 4, 9: 5}});
});

test("a Vehicle shows its caps and body type in the shared formats", () => {
    const vehicle = {...ELF, max_volume_capacity_m3: "12.50", body_type: 2, is_refrigerated: 1};
    assert.equal(fleet.vehicleFacts(vehicle, {2: "Closed van"}), "Up to 1,000 kg · 12.5 m³ · Closed van · Refrigerated");
    assert.equal(fleet.vehicleFacts({...vehicle, body_type: 8, is_refrigerated: 0}, {2: "Closed van"}), "Up to 1,000 kg · 12.5 m³");
});

test("a Driver's licence is flagged when it has expired or expires within 30 days", () => {
    assert.deepEqual(plain(fleet.licence({...ANA, licence_expiry: "2026-12-10"}, NOW)), {text: "Licence N01 · expired Dec 10, 2026", flag: "Licence expired", tone: "danger"});
    assert.deepEqual(plain(fleet.licence({...ANA, licence_expiry: "2027-01-10"}, NOW)), {text: "Licence N01 · expires Jan 10, 2027", flag: "Expires soon", tone: "wait"});
    assert.deepEqual(plain(fleet.licence({...ANA, licence_expiry: "2027-06-01"}, NOW)), {text: "Licence N01 · expires Jun 1, 2027", flag: "", tone: ""});
    assert.deepEqual(plain(fleet.licence(ANA, NOW)), {text: "Licence N01", flag: "", tone: ""});
});

test("a failed Payout says what happened and what happens next", () => {
    const payout = (status, status_label) => ({payout_id: 1, order_id: 2, amount: 554.2, status, status_label, created_at: "2026-12-17T09:00:00Z", completed_at: null});
    assert.deepEqual(plain(fleet.payoutState(payout("failed", "Failed"))), {
        label: "Failed", tone: "danger",
        note: "GCash could not send ₱554.20 for Order #2. Farm to Home Staff check failed Payouts and send them again. If your Payout number below is wrong, change it now.",
    });
    assert.deepEqual(plain(fleet.payoutState(payout("no_number", "No Payout number"))), {
        label: "No Payout number", tone: "wait",
        note: "Add your Payout number below: ₱554.20 for Order #2 is sent once it is saved.",
    });
    assert.deepEqual(plain(fleet.payoutState(payout("succeeded", "Paid out"))), {label: "Paid out", tone: "done", note: ""});
    assert.deepEqual(plain(fleet.payoutState(payout("sent", "Sent, awaiting confirmation"))), {label: "On the way", tone: "wait", note: ""});
});
