// The Mover's Trips, Vehicles, Drivers and Payouts as the dashboard shows
// them (UI refresh ticket 12): window.moverFleet. Pure: it turns API rows
// into words, and the dashboard (dashboard.js) draws them. Loads after
// shared/format.js and shared/orders_v3.js. Tested in movers/test_fleet.js.
(() => {
    "use strict";
    const format = window.fthFormat;
    const TRIP = {
        1: {status: "Planned", tone: "wait", group: "planned"},
        2: {status: "In transit", tone: "you", group: "road"},
        3: {status: "Completed", tone: "done", group: "done"},
    };

    // "NBC 1234 · Isuzu Elf": a Vehicle is known by its plate; the model is optional.
    const vehicleName = (vehicle) => [vehicle.plate_number, vehicle.truck_model].filter(Boolean).join(" · ");
    // "Arayat, Pampanga": the town and province of an area or address.
    const areaText = (area) => format.place(area, {short: true});
    const route = (from, to) => `${areaText(from) || "Not set"} → ${areaText(to) || "Not set"}`;

    // One stop on a Trip, from the Mover's Delivery (v3) or an older
    // delivery (v1/v2) with the same Order. A Delivery's state and tone are
    // the Order view-model's headline and tone (code review S6).
    function stop(orderId, deliveries, older, finished, now) {
        const item = deliveries.find((row) => row.order_id === orderId);
        if (item) {
            const {headline: state, tone} = window.ordersV3.view(item, "mover", now);
            return {orderId, title: `${item.crop_name || "Crop"} · ${format.weight(item.weight_kg)}`, route: route(item.pickup_area, item.dropoff_area), state, tone, href: `#orders/${orderId}`, kg: Number(item.weight_kg), pickupDate: item.pickup_date};
        }
        const old = older.find((row) => row.order_id === orderId);
        if (old) return {orderId, title: `Order #${orderId} · ${format.weight(old.quantity_kg)}`, route: route(old.pickup_address, old.destination_address), state: "", tone: "ended", href: "#deliveries", kg: Number(old.quantity_kg), pickupDate: old.delivery_date};
        // A completed Order leaves the Mover's list.
        return {orderId, title: `Order #${orderId}`, route: "", state: finished ? "Completed" : "", tone: finished ? "done" : "ended", href: "", kg: null, pickupDate: null};
    }

    // "Suggested stop order: 70 km, about 1 h 10 min of driving (a
    // suggestion, not counting stops)"; "" when the Trip has none.
    function suggestionText(route) {
        if (!route) return "";
        const km = route.total_km === null || route.total_km === undefined ? "" : `${format.distance(route.total_km)}, `;
        return `Suggested stop order: ${km}about ${format.duration(route.total_minutes)} of driving (a suggestion, not counting stops)`;
    }

    const GROUPS = ["road", "planned", "done"];
    // The weight a Trip carries: its stops' weights, or, when some have left
    // the list, its share of the Vehicle's cap (weight_utilization_pct).
    function carried(trip, stops, vehicle) {
        if (stops.every((item) => item.kg !== null)) return stops.reduce((sum, item) => sum + item.kg, 0);
        if (!vehicle || trip.weight_utilization_pct === null || trip.weight_utilization_pct === undefined) return null;
        return Math.round(Number(trip.weight_utilization_pct) * Number(vehicle.max_weight_capacity_kg) / 100);
    }

    // Every Trip as a run sheet, those on the road first, newest first.
    function sheets(trips, {deliveries = [], older = [], vehicles = [], drivers = []} = {}, now = Date.now()) {
        return trips.map((trip) => {
            const kind = TRIP[trip.trip_status] || {status: "Unknown", tone: "ended", group: "done"};
            const vehicle = vehicles.find((row) => row.vehicle_id === trip.vehicle_id);
            const driver = drivers.find((row) => row.driver_id === trip.driver_id);
            // Each stop's ETA from the server (capstone ticket 02), an estimate.
            const etas = Object.fromEntries((trip.stops || []).map((row) => [row.order_id, window.ordersV3.etaText(row.eta, now) || undefined]));
            const stops = trip.order_ids.map((orderId) => ({...stop(orderId, deliveries, older, trip.trip_status === 3, now), eta: etas[orderId]}));
            const kg = carried(trip, stops, vehicle);
            const dates = stops.map((item) => item.pickupDate).filter(Boolean).sort();
            return {
                id: trip.trip_id,
                title: `Trip #${trip.trip_id}`,
                status: kind.status,
                tone: kind.tone,
                group: kind.group,
                vehicle: vehicle ? vehicleName(vehicle) : "",
                driver: trip.driver_name || (driver && driver.full_name) || "",
                phone: driver ? driver.phone_number : "",
                pickup: dates.length ? format.date(dates[0], now) : "",
                load: kg === null ? "" : vehicle ? `${format.weight(kg)} of ${format.weight(vehicle.max_weight_capacity_kg)}` : format.weight(kg),
                // The ETA the Mover typed, else the last stop's (an estimate).
                eta: trip.eta ? `${format.dateTime(trip.eta, now)}${trip.eta_is_estimate ? " · estimate" : ""}` : "",
                stops: stops.map(({kg: _kg, pickupDate: _date, ...rest}) => rest),
                older: trip.flow !== "v3",
                // The Suggested Stop Order (capstone ticket 13): a Planned
                // v3 Trip can ask for one; once given it is shown as a
                // suggestion, with the pickups in their order.
                canSuggest: trip.flow === "v3" && trip.trip_status === 1,
                suggestion: suggestionText(trip.route),
                pickupOrder: (trip.pickup_order_ids || []).map((orderId) => stops.find((item) => item.orderId === orderId)).filter(Boolean).map((item) => item.title),
            };
        }).sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group) || b.id - a.id);
    }

    // Which Driver and Vehicle each active (Planned or In transit) Trip holds:
    // {drivers: {driverId: tripId}, vehicles: {vehicleId: tripId}}. The server
    // refuses a busy one for another Trip, and refuses to remove it.
    function busy(trips) {
        const held = {drivers: {}, vehicles: {}};
        trips.filter((trip) => trip.trip_status === 1 || trip.trip_status === 2).forEach((trip) => {
            if (trip.driver_id) held.drivers[trip.driver_id] = trip.trip_id;
            if (trip.vehicle_id) held.vehicles[trip.vehicle_id] = trip.trip_id;
        });
        return held;
    }
    // The pickers' options, a busy one marked with its Trip.
    const choice = (value, label, tripId) => ({value, label: tripId ? `${label} · on Trip #${tripId}` : label, busy: Boolean(tripId)});
    const driverChoices = (drivers, trips) => {
        const held = busy(trips).drivers;
        return drivers.map((driver) => choice(driver.driver_id, driver.full_name, held[driver.driver_id]));
    };
    const vehicleChoices = (vehicles, trips) => {
        const held = busy(trips).vehicles;
        return vehicles.map((vehicle) => choice(vehicle.vehicle_id, `${vehicleName(vehicle)} · up to ${format.weight(vehicle.max_weight_capacity_kg)}`, held[vehicle.vehicle_id]));
    };

    // "Up to 1,000 kg · 12.5 m³ · Closed van · Refrigerated". Only the weight
    // cap is checked on a Trip; the volume is for the Mover Manager.
    const vehicleFacts = (vehicle, bodyTypes = {}) => [
        `Up to ${format.weight(vehicle.max_weight_capacity_kg)}`,
        vehicle.max_volume_capacity_m3 ? `${format.weight(vehicle.max_volume_capacity_m3).replace(/ kg$/, "")} m³` : "",
        bodyTypes[vehicle.body_type] || "",
        vehicle.is_refrigerated ? "Refrigerated" : "",
    ].filter(Boolean).join(" · ");

    // A Driver's licence, flagged when it has expired or expires within 30 days.
    const DAY = 86400000;
    function licence(driver, now = Date.now()) {
        const number = `Licence ${driver.licence_number}`;
        if (!driver.licence_expiry) return {text: number, flag: "", tone: ""};
        // The expiry is a calendar day: the licence is good through it.
        const ends = Date.parse(`${driver.licence_expiry}T23:59:59+08:00`);
        const day = format.date(driver.licence_expiry, now);
        if (ends < now) return {text: `${number} · expired ${day}`, flag: "Licence expired", tone: "danger"};
        return {text: `${number} · expires ${day}`, flag: ends - now <= 30 * DAY ? "Expires soon" : "", tone: ends - now <= 30 * DAY ? "wait" : ""};
    }

    // A Payout's state in a word, with what happened and what happens next
    // when it needs the Mover to know (Failed, No Payout number).
    function payoutState(payout) {
        const what = `${format.money(payout.amount)} for Order #${payout.order_id}`;
        if (payout.status === "failed") return {label: "Failed", tone: "danger", note: `GCash could not send ${what}. Farm to Home Staff check failed Payouts and send them again. If your Payout number below is wrong, change it now.`};
        if (payout.status === "no_number") return {label: "No Payout number", tone: "wait", note: `Add your Payout number below: ${what} is sent once it is saved.`};
        if (payout.status === "succeeded") return {label: "Paid out", tone: "done", note: ""};
        if (payout.status === "cancelled") return {label: "Cancelled", tone: "ended", note: ""};
        return {label: "On the way", tone: "wait", note: ""};
    }

    window.moverFleet = {sheets, vehicleName, busy, driverChoices, vehicleChoices, vehicleFacts, licence, payoutState};
})();
