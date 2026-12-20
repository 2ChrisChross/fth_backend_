(() => {
    "use strict";
    // v3 Order rules shared by the Buyer, Farmer and Mover portals: labels, which
    // actions an Order allows right now, the status steps, the Order view-model and
    // the arrival-photo upload. The server checks every action again; these
    // rules only decide which buttons to show.
    const STATUS = {
        proposed: "Proposed",
        accepted: "Accepted",
        declined: "Declined",
        withdrawn: "Withdrawn",
        lapsed: "Lapsed",
        // Only in the history of an Order paid first, before ticket 41.
        paid: "Paid",
        picked_up: "Picked up",
        arrived: "Arrived",
        completed: "Completed",
        cancelled: "Cancelled",
        unpaid: "Unpaid",
    };
    const PROBLEM = {short: "Short", damaged: "Damaged", wrong: "Wrong produce"};
    const FULFILMENT = {buyer_pickup: "Buyer Pickup", farmer_delivers: "The Farmer delivers", mover: "A Mover delivers"};
    const BY = {buyer: "Buyer", farmer: "Farmer", mover: "Mover", staff: "Staff", system: "Automatic"};
    const ENDED = ["declined", "withdrawn", "lapsed", "cancelled", "unpaid"];
    const ACTIVE = ["proposed", "accepted", "picked_up", "arrived"];
    const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

    const time = (value) => (value ? new Date(value).getTime() : NaN);
    // Display formats live in the shared format helper (format.js, loaded
    // first by every page that loads this file).
    const format = () => window.fthFormat;
    const peso = (value) => format().money(Number(value || 0));
    const kg = (value) => format().weight(Number(value || 0));
    const when = (value, now = Date.now()) => format().dateTime(value, now);
    const RELATIVE = ["Today", "Tomorrow", "Yesterday"];
    // A day inside a sentence: "today", "tomorrow" or "on Sun, Dec 20".
    const onDay = (value, now) => { const day = format().date(value, now); return RELATIVE.includes(day) ? day.toLowerCase() : `on ${day}`; };
    // "tomorrow", "Sun, Dec 20": a day after a word like "by" or "Coming".
    const dayWord = (value, now) => { const day = format().date(value, now); return RELATIVE.includes(day) ? day.toLowerCase() : day; };
    const lowerRelative = (text) => text.replace(/^(Today|Tomorrow|Yesterday)\b/, (word) => word.toLowerCase());
    // Road distances come from OpenStreetMap data, which must be credited
    // wherever one is shown (ticket 13).
    const roadDistance = (item) => (item.distance_km === null || item.distance_km === undefined ? null : `${format().distance(item.distance_km)} by road (${item.route_attribution})`);

    // When a delivered Order should reach the Business (capstone ticket 02),
    // from the server's eta: always labelled an estimate (Delimitation 6).
    // Before pickup only the day is known, so no clock time is invented.
    function etaText(eta, now = Date.now()) {
        if (!eta) return null;
        if (!eta.arrives_at) return `${format().date(eta.arrives_on, now)}, the same day as pickup (about ${format().duration(eta.travel_minutes)} by road) · estimate`;
        return `About ${format().time(eta.arrives_at)} ${onDay(eta.arrives_at, now)} · estimate`;
    }

    // The other parties by name (UI refresh ticket 19), from what the Orders
    // APIs send each party: the Farmer as a person ("Ana Dela Cruz", else the
    // Farm), "Ana" where a word or two must do, the Buyer by their Business,
    // the Mover by its name. null where the server sent no name; callers then
    // use the role word, as before. The reader is never named: they are "You".
    function names(order) {
        const farmer = order.farmer_name || order.farm_name || null;
        return {
            farmer,
            farmerShort: order.farmer_first_name || farmer,
            buyer: order.buyer_name || null,
            mover: (order.mover && order.mover.name) || null,
        };
    }
    const cap = (text) => text.charAt(0).toUpperCase() + text.slice(1);
    const possessive = (name) => `${name}'s`;
    // "the Buyer" in a sentence, or their name.
    const buyerIn = (order) => names(order).buyer || "the Buyer";
    const farmerIn = (order) => names(order).farmer || "the Farmer";
    // An Order's party for a page's own sentence (ticket 18): "Reyes
    // Grocery", else "the Buyer" ("The Buyer" with start).
    const ROLE_WORD = {buyer: "the Buyer", farmer: "the Farmer", mover: "the Mover"};
    function party(order, role, {start = false} = {}) {
        const name = names(order)[role] || ROLE_WORD[role];
        return start ? cap(name) : name;
    }
    // A history note the server wrote with a role word, read with the name.
    // Notes are stored, so this also covers those written before ticket 18.
    function historyNote(order, role, note) {
        if (note !== "Collected by the Buyer") return note || "";
        return role === "buyer" ? "You collected it" : `Collected by ${buyerIn(order)}`;
    }
    const MESSAGE_WHO = {message_farmer: ["farmerShort", "Farmer"], message_buyer: ["buyer", "Buyer"], message_mover: ["mover", "Mover"]};
    // "Message Ana", "Message Reyes Grocery"; "Message Farmer" without a name.
    function messageLabel(order, key) {
        const [field, word] = MESSAGE_WHO[key];
        return `Message ${names(order)[field] || word}`;
    }

    // The Buyer pays on receipt (ADR 0005): a Buyer Pickup once it is
    // collected (ticket 39), a delivered Order once it has arrived (ticket 40).
    const pickup = (order) => order.fulfilment === "buyer_pickup";
    const paid = (order) => Boolean(order.payment && order.payment.status === "succeeded");
    // A reported problem pauses the Payment until Staff settle it (ticket 44).
    const problemOpen = (order) => Boolean(order.problem_reported_at) && !order.problem_settled_at;
    // Asked to pay, with no problem waiting for Staff and the Payment not yet cleared.
    const owes = (order) => Boolean(order.payment_requested_at) && !problemOpen(order) && !paid(order);
    // The Buyer has 24 hours to pay (ticket 43); past them the Payment is
    // overdue until it is made, and the Buyer can't propose new Orders.
    const overdue = (order) => Boolean(order.payment_overdue_at) && owes(order);
    const payBy = (order, now) => (order.pay_by ? ` by ${lowerRelative(when(order.pay_by, now))}` : "");
    const overdueText = (order, buyer) => (buyer ? `Your Payment of ${peso(order.total)} is overdue. Pay now, or report a problem; until you pay, you can't propose new Orders.` : `${cap(possessive(buyerIn(order)))} Payment is overdue; Farm to Home Staff are chasing it.`);
    // Instead of paying, a problem can be reported once while the Buyer is
    // asked to pay, even once it is overdue (ticket 44, decision of 2026-12-17).
    const canReport = (order) => owes(order) && !order.problem_reported_at;
    const problemText = (order) => (order.problem_reported_at ? `Problem reported${PROBLEM[order.problem_kind] ? ` (${PROBLEM[order.problem_kind]})` : ""}: ${order.problem_note || ""}` : null);
    // What Staff settled a problem at, and which Payout bears the shortfall.
    function settledText(order, role) {
        if (!order.problem_settled_at) return null;
        const full = Number(order.produce_total || 0) + (pickup(order) ? 0 : Number(order.delivery_fee || 0));
        const fee = Number(order.delivery_fee_shortfall || 0);
        const payout = role === "farmer" ? "your" : possessive(farmerIn(order));
        return `Settled at ${peso(order.total)} of ${peso(full)}: ${payout} Payout is ${peso(order.farmer_shortfall)} less${fee ? `, the Delivery Fee ${peso(fee)} less` : ""}.`;
    }
    const settledPay = (order, now) => `Staff settled the problem you reported. Pay ${peso(order.total)}${payBy(order, now)} to complete the Order.`;

    // Withdrawing an Accepted Order from 24 hours before its Pickup Date
    // gives the Buyer a Strike (ticket 42); the server says from when.
    // A Buyer Pickup lapses if not collected within 3 days after its Pickup
    // Date (ticket 45): the last day to collect it, as YYYY-MM-DD. After a
    // switch to Buyer Pickup later than the Pickup Date, the 3 days count from
    // the day of the switch in Manila (the server's days are Manila days).
    const COLLECT_WITHIN_DAYS = 3;
    const collectBy = (pickupDate) => new Date(Date.parse(`${pickupDate}T00:00:00Z`) + COLLECT_WITHIN_DAYS * 86400000).toISOString().slice(0, 10);
    const switchDay = (order) => format().today(Date.parse(order.switched_to_pickup_at));
    const switchedLate = (order) => Boolean(order.switched_to_pickup_at) && switchDay(order) > order.pickup_date;
    const collectFrom = (order) => (switchedLate(order) ? switchDay(order) : order.pickup_date);
    const withdrawGivesStrike = (order, now = Date.now()) => Boolean(order.withdraw_free_until) && now >= time(order.withdraw_free_until);

    // The Buyer's record (ticket 48): the Farmer and the Mover are paid only
    // if the Buyer pays, so they see it before committing. Null where the
    // server sends none (the Buyer's own view).
    const counted = (count, one, none) => (count ? `${count} ${one}${count === 1 ? "" : "s"}` : none);
    const buyerRecord = (record) => (record ? `${counted(record.completed_orders, "Completed Order", "No Completed Orders yet")} · ${counted(record.strikes, "Strike", "No Strikes")}` : null);

    function buyerActions(order, now = Date.now()) {
        const actions = [];
        if (["proposed", "accepted"].includes(order.status)) actions.push("withdraw");
        if (order.status === "accepted" && order.unchosen_choice_open) actions.push("unchosen");
        if (order.status === "picked_up" && pickup(order) && !paid(order) && !problemOpen(order)) actions.push("pay");
        if (order.status === "arrived" && owes(order)) actions.push("pay");
        if (["picked_up", "arrived"].includes(order.status) && canReport(order)) actions.push("report");
        if (order.has_arrival_photo) actions.push("photo");
        return actions;
    }

    function farmerActions(order) {
        const actions = [];
        if (order.status === "proposed") actions.push("accept", "decline");
        if (order.status === "accepted" && order.fulfilment === "farmer_delivers") actions.push("picked_up");
        if (order.status === "accepted" && pickup(order)) actions.push("collected");
        if (order.status === "picked_up" && order.fulfilment === "farmer_delivers") actions.push("arrived");
        if (order.has_arrival_photo) actions.push("photo");
        return actions;
    }

    // The path an Order takes. Paying completes it, so there is no Paid step
    // (ticket 41). A Buyer Pickup has no Arrived step.
    function steps(order) {
        const path = ["proposed", "accepted", "picked_up", "arrived", "completed"]
            .filter((status) => status !== "arrived" || !pickup(order));
        if (ENDED.includes(order.status)) {
            const reached = new Set((order.history || []).map((item) => item.status));
            return path.filter((status) => reached.has(status)).map((status) => ({status, label: STATUS[status], state: "done"}))
                .concat([{status: order.status, label: STATUS[order.status], state: "ended"}]);
        }
        const current = path.indexOf(order.status);
        return path.map((status, index) => ({
            status,
            label: STATUS[status],
            state: index < current || order.status === "completed" ? "done" : index === current ? "current" : "todo",
        }));
    }

    // One sentence about what happens next, for the viewer's role: "buyer",
    // "farmer" or "mover". Dates read "tomorrow" or "on Sun, Dec 20".
    function nextStep(order, role, now = Date.now()) {
        const buyer = role === "buyer";
        const mover = role === "mover";
        const pickupDay = onDay(order.pickup_date, now);
        switch (order.status) {
        case "proposed":
            return buyer ? `Waiting for ${farmerIn(order)} to accept and set a Pickup Date.` : "Accept with a Pickup Date, or decline.";
        case "accepted": {
            if (pickup(order) && switchedLate(order)) {
                const by = dayWord(collectBy(collectFrom(order)), now);
                return buyer ? `Collect the produce at the Farm by ${by}. You pay ${peso(order.total)} once you have collected it. If it isn't collected by then, it lapses and you get a Strike.` : `${cap(buyerIn(order))} collects by ${by}. Mark it collected when they come.`;
            }
            if (pickup(order)) return buyer ? `Collect the produce at the Farm ${pickupDay}. You pay ${peso(order.total)} once you have collected it. If it isn't collected by ${dayWord(collectBy(order.pickup_date), now)}, it lapses and you get a Strike.` : `${cap(buyerIn(order))} collects ${pickupDay}. Mark it collected when they come.`;
            const toPay = buyer ? ` You pay ${peso(order.total)} once it has arrived.` : "";
            if (order.fulfilment === "farmer_delivers") return buyer ? `${cap(farmerIn(order))} delivers ${pickupDay}.${toPay}` : `Deliver ${pickupDay}. Mark it picked up when you set off.`;
            if (mover && order.open) return `Choose it to carry it: the first Mover to choose it gets it. You then collect it at the Farm ${pickupDay}.`;
            if (mover) return order.trip_id ? `Collect it at the Farm ${pickupDay}. Mark it picked up when you set off.` : `Put it on a Trip before you collect it ${pickupDay}.`;
            if (order.unchosen_choice_open) return "No Mover chose this delivery. Cancel it, or collect it yourself with no Delivery Fee.";
            return order.mover ? `${order.mover.name} will carry it ${pickupDay}.${toPay}` : `Waiting for a Mover to choose this delivery (Pickup Date ${dayWord(order.pickup_date, now)}).${toPay}`;
        }
        case "picked_up":
            if (pickup(order) && problemOpen(order)) return "A problem was reported. Staff will settle it.";
            if (pickup(order) && overdue(order)) return overdueText(order, buyer);
            if (pickup(order) && order.problem_settled_at) return buyer ? settledPay(order, now) : `Staff settled the problem. Waiting for ${possessive(buyerIn(order))} Payment; your Payout follows.`;
            if (pickup(order)) return buyer ? `You collected it. Pay ${peso(order.total)}${payBy(order, now)} to complete the Order, or report a problem.` : `${cap(buyerIn(order))} collected it. Waiting for their Payment; your Payout follows.`;
            if (mover || (order.fulfilment === "farmer_delivers" && !buyer)) return "Mark it arrived with a photo at the business.";
            return "On the way.";
        case "arrived":
            if (problemOpen(order)) return "A problem was reported. Staff will settle it.";
            if (order.payment_requested_at) {
                if (paid(order)) return "Payment received.";
                if (overdue(order)) return overdueText(order, buyer);
                if (order.problem_settled_at) return buyer ? settledPay(order, now) : `Staff settled the problem. Waiting for ${possessive(buyerIn(order))} Payment; Payouts follow.`;
                return buyer ? `It arrived. Pay ${peso(order.total)}${payBy(order, now)} to complete the Order, or report a problem.` : `Arrived. Waiting for ${possessive(buyerIn(order))} Payment; Payouts follow.`;
            }
            return mover ? `Delivered. Your Delivery Fee is paid out once ${buyerIn(order)} pays.` : "Arrived.";
        case "completed":
            return "Completed.";
        case "declined":
            return order.decline_reason ? `Declined: ${order.decline_reason}` : `Declined by ${farmerIn(order)}.`;
        case "withdrawn":
            return buyer ? "Withdrawn by you." : `Withdrawn by ${buyerIn(order)}.`;
        case "lapsed":
            return switchedLate(order) ? "Lapsed: not collected within 3 days after switching to Buyer Pickup." : "Lapsed: not collected within 3 days after the Pickup Date.";
        case "unpaid":
            return buyer ? "Closed as Unpaid: you never paid, so nobody was paid. You can't propose new Orders until Farm to Home lifts the block." : `Closed as Unpaid: ${buyerIn(order)} never paid, so nobody was paid.`;
        case "cancelled": {
            const last = (order.history || []).filter((item) => item.status === "cancelled").pop();
            return last && last.note ? `Cancelled: ${last.note}` : "Cancelled.";
        }
        default:
            return "";
        }
    }

    // ---- The Order view-model (UI refresh ticket 06) ----
    // view(order, role, now) gives everything a screen draws for an Order,
    // for role "buyer", "farmer" or "mover". The Orders list (orders_list.js)
    // draws only what it returns; the rules above stay behind it.

    // What a Mover can do with a Delivery it chose, or with an Open Delivery
    // (open: true, set by the Mover page): choose it (ticket 11).
    function moverActions(order) {
        if (order.open) return ["choose"];
        const actions = [];
        if (order.status === "accepted") actions.push(order.trip_id ? "picked_up" : "add_to_trip");
        if (order.status === "picked_up") actions.push("arrived");
        if (order.status === "accepted") actions.push("give_back");
        if (order.has_arrival_photo || ["arrived", "completed"].includes(order.status)) actions.push("photo");
        return actions;
    }
    // Primary: the one filled main button. Danger: destructive or brings a
    // Strike, drawn red. Everything else is plain.
    const KIND = {
        pay: "primary", unchosen: "primary", accept: "primary", picked_up: "primary", collected: "primary", arrived: "primary", add_to_trip: "primary", choose: "primary",
        withdraw: "danger", report: "danger", decline: "danger", give_back: "danger",
    };
    const KIND_RANK = {primary: 0, plain: 1, danger: 2};
    // The icon on each action's button (code review P2), the same in every role.
    const ACTION_ICON = {
        pay: "wallet", unchosen: "circle-help", accept: "check", decline: "x", picked_up: "truck", collected: "hand",
        arrived: "camera", add_to_trip: "route", choose: "hand", give_back: "circle-x", withdraw: "circle-x", report: "flag",
        photo: "image", message_buyer: "message-circle", message_farmer: "message-circle", message_mover: "message-circle",
    };
    function allowedActions(order, role, now) {
        const keys = {buyer: () => buyerActions(order, now), farmer: () => farmerActions(order), mover: () => moverActions(order)}[role]();
        const talk = {
            buyer: [["message_farmer", order.farmer_id], ["message_mover", order.mover]],
            farmer: [["message_buyer", order.buyer_id], ["message_mover", order.mover]],
            mover: [["message_buyer", order.buyer_id], ["message_farmer", order.farmer_id]],
        }[role];
        talk.forEach(([key, who]) => { if (who) keys.push(key); });
        return keys.map((key) => ({key, kind: KIND[key] || "plain", icon: ACTION_ICON[key] || ""}))
            .sort((a, b) => KIND_RANK[a.kind] - KIND_RANK[b.kind]);
    }

    // The tracker: Ordered → Accepted → On the way → Arrived → Paid, or
    // Ordered → Accepted → Collected → Paid for a Buyer Pickup. Each step is
    // done, now, todo, or off (an ended Order never reached it), with the day
    // it happened.
    const TRACK = {
        proposed: ["Ordered", "receipt"], accepted: ["Accepted", "check"], picked_up: ["On the way", "truck"],
        collected: ["Collected", "hand"], arrived: ["Arrived", "package-check"], completed: ["Paid", "wallet"],
    };
    function tracker(order, now) {
        const path = ["proposed", "accepted", "picked_up", "arrived", "completed"].filter((status) => status !== "arrived" || !pickup(order));
        const history = order.history || [];
        const reached = Object.fromEntries(history.map((item) => [item.status, item.at]));
        const ended = ENDED.includes(order.status);
        const current = path.indexOf(order.status);
        return path.map((status, index) => {
            const [label, icon] = TRACK[status === "picked_up" && pickup(order) ? "collected" : status];
            let state;
            if (ended) state = status in reached ? "done" : "off";
            else state = order.status === "completed" || index < current ? "done" : index === current ? "now" : "todo";
            return {key: status, label, icon, state, day: state === "done" || state === "now" ? format().date(reached[status], now) : ""};
        });
    }

    const ENDED_HEADLINE = {completed: "Completed", declined: "Declined", withdrawn: "Withdrawn", lapsed: "Lapsed", cancelled: "Cancelled", unpaid: "Closed as Unpaid"};
    // A few words for where the Order stands, from the viewer's side.
    function headline(order, role, keys, now) {
        if (ENDED_HEADLINE[order.status]) return ENDED_HEADLINE[order.status];
        if (problemOpen(order)) return "Problem reported";
        if (overdue(order)) return "Payment overdue";
        const buyer = role === "buyer";
        const who = names(order);
        const day = dayWord(order.pickup_date, now);
        const readyToPay = () => (order.problem_settled_at ? "Settled: ready to pay" : "Ready to pay");
        switch (order.status) {
        case "proposed":
            return buyer ? `Waiting for ${who.farmerShort || "the Farmer"}` : "Accept or decline";
        case "accepted":
            if (buyer && order.unchosen_choice_open) return "No Mover: your choice";
            if (pickup(order)) {
                const by = switchedLate(order) ? `by ${dayWord(collectBy(collectFrom(order)), now)}` : day;
                return buyer ? `Collect it ${by}` : `${who.buyer || "Buyer"} collects ${by}`;
            }
            if (buyer) return `Coming ${day}`;
            if (order.fulfilment === "farmer_delivers") return role === "farmer" ? `Deliver ${day}` : `${who.farmerShort || "Farmer"} delivers ${day}`;
            if (role === "mover" && order.open) return `Pickup ${day}`;
            if (role === "mover") return order.trip_id ? `Collect it ${day}` : "Add to a Trip";
            return order.mover ? `${who.mover || "Mover"} collects ${day}` : "Waiting for a Mover";
        case "picked_up":
            if (pickup(order)) return paid(order) ? "Paid" : buyer ? readyToPay() : "Waiting for payment";
            if (role === "mover" || (role === "farmer" && order.fulfilment === "farmer_delivers")) return "Mark it arrived";
            return "On the way";
        case "arrived":
            if (keys.includes("pay")) return readyToPay();
            if (paid(order)) return "Paid";
            return order.payment_requested_at ? "Waiting for payment" : "Arrived";
        default:
            return STATUS[order.status] || order.status;
        }
    }

    function travels(order, role) {
        if (pickup(order)) return role === "buyer" ? "You collect it at the Farm" : `${cap(buyerIn(order))} collects it at the Farm`;
        if (order.fulfilment === "farmer_delivers") return role === "farmer" ? "You deliver it" : `${cap(farmerIn(order))} delivers`;
        if (role === "mover") return order.open ? "" : "You deliver it";
        return order.mover ? `${order.mover.name} delivers` : "A Mover delivers";
    }
    const has = (value) => value !== undefined && value !== null && value !== "";
    function details(order, role, now) {
        const rows = [];
        const add = (label, value) => { if (value) rows.push([label, value]); };
        add("Quantity", `${kg(order.quantity_kg ?? order.weight_kg)}${order.is_preorder ? " · Preorder" : ""}`);
        if (has(order.agreed_price_per_kg)) {
            const listed = role !== "buyer" && has(order.listing_price_per_kg) && Number(order.listing_price_per_kg) !== Number(order.agreed_price_per_kg) ? ` (listed at ${peso(order.listing_price_per_kg)})` : "";
            add(role === "buyer" ? "Your price" : "Agreed price", `${peso(order.agreed_price_per_kg)} per kg${listed}`);
        }
        if (has(order.produce_total)) add("Produce", peso(order.produce_total));
        if (!pickup(order) && has(order.delivery_fee)) add("Delivery Fee", `${peso(order.delivery_fee)}${has(order.distance_km) ? ` · ${format().distance(order.distance_km)}` : ""}`);
        if (has(order.total)) add(role === "farmer" ? "Buyer pays" : "Total", peso(order.total));
        if (role === "farmer") add("Your Payout", farmerPayoutText(order));
        add("How it travels", travels(order, role));
        add("Pickup Date", format().date(order.pickup_date, now));
        add("ETA", etaText(order.eta, now));
        // Consolidated with other Orders to the same town (capstone ticket 10): a count, never whose.
        if (Number(order.consolidated_with) > 0) add("Consolidated", `Travels with ${order.consolidated_with} other Order${Number(order.consolidated_with) === 1 ? "" : "s"} to your area`);
        // An estimate, never proof of quality (capstone ticket 01).
        if (order.freshness) add("Freshness", `${format().freshness(order.freshness, now)}. ${format().FRESHNESS_NOTE}`);
        if (order.pay_by && owes(order)) add("Pay by", when(order.pay_by, now));
        add("Buyer's record", buyerRecord(order.buyer_record));
        return rows;
    }

    // The Farmer's own Payout for an Order (UI refresh ticket 09): the
    // produce, plus the Delivery Fee when they deliver it themselves, less any
    // shortfall Staff settled. An ended Order pays nothing (null). A page may
    // put the Farmer's own Payouts for the Order (GET payouts/) on
    // `order.payouts`; then their amounts and status are used.
    const PAID_OUT = "succeeded";
    function farmerPayout(order) {
        if (ENDED.includes(order.status)) return null;
        const own = Array.isArray(order.payouts) ? order.payouts : [];
        if (own.length) {
            return {amount: own.reduce((sum, item) => sum + Number(item.amount || 0), 0), paidOut: own.every((item) => item.status === PAID_OUT), withFee: own.some((item) => item.kind === "delivery_fee")};
        }
        const settled = Boolean(order.problem_settled_at);
        const produce = Number(order.produce_total || 0) - (settled ? Number(order.farmer_shortfall || 0) : 0);
        const withFee = order.fulfilment === "farmer_delivers" && Number(order.delivery_fee || 0) > 0;
        const fee = withFee ? Number(order.delivery_fee) - (settled ? Number(order.delivery_fee_shortfall || 0) : 0) : 0;
        return {amount: produce + fee, paidOut: false, withFee};
    }
    function farmerPayoutText(order) {
        const payout = farmerPayout(order);
        if (!payout) return null;
        if (order.status === "completed") return `${peso(payout.amount)} · ${payout.paidOut ? "Paid out" : "On the way"}`;
        return `${peso(payout.amount)} when ${buyerIn(order)} pays${payout.withFee ? " (produce and Delivery Fee)" : ""}`;
    }
    // The amount on an Order's row: what the viewer pays (Buyer) or gets (Farmer).
    function rowAmount(order, role) {
        // A Mover earns the Delivery Fee, so that is the amount a Mover sees.
        if (role === "mover") return has(order.delivery_fee) ? peso(order.delivery_fee) : "";
        if (role === "farmer") { const payout = farmerPayout(order); return payout ? peso(payout.amount) : ""; }
        return has(order.total) ? peso(order.total) : "";
    }

    const TONE_ICON = {pay: "wallet", unchosen: "circle-help", accept: "inbox", picked_up: "truck", collected: "hand", arrived: "camera", add_to_trip: "route", choose: "hand"};
    // Where a Delivery goes, by area: "Arayat, Pampanga → Malolos, Bulacan".
    // Only a Mover's Deliveries carry areas; "" for an Order without them.
    const areaText = (area) => format().place(area, {short: true});
    function route(order) {
        const from = areaText(order.pickup_area), to = areaText(order.dropoff_area);
        return order.pickup_area || order.dropoff_area ? `${from || "Not set"} → ${to || "Not set"}` : "";
    }
    // Who changed an Order's status, for the Timeline: "You", the other
    // party by name, else the role word; Staff and Automatic as they are.
    function byWhom(order, role, by) {
        if (!by) return "";
        if (by === role) return "You";
        const who = names(order);
        return {buyer: who.buyer, farmer: who.farmer, mover: who.mover}[by] || BY[by] || by;
    }

    // What an Order notification shows under its text (UI refresh ticket
    // 19), from the Order as it is now: the stage as a label, then two short
    // lines, each a list of parts, most needed first: the money as the reader
    // sees it, the Pickup Date and the price; the Farm, its place and how it
    // travels. A narrow screen drops a line's last parts that don't fit.
    function noteDetails(order, role, now = Date.now()) {
        const shown = view(order, role, now);
        const price = has(order.agreed_price_per_kg) ? `${peso(order.agreed_price_per_kg)}/kg` : "";
        let money;
        if (role === "mover") money = has(order.delivery_fee) ? `Delivery Fee ${peso(order.delivery_fee)}` : "";
        else if (role === "farmer") money = shown.total ? `Payout ${shown.total}` : has(order.produce_total) ? `Produce ${peso(order.produce_total)}` : "";
        else money = has(order.total) ? `Total ${peso(order.total)}` : "";
        const pickupDay = order.pickup_date ? `Pickup ${dayWord(order.pickup_date, now)}` : "";
        const where = areaText(order.farm_area || order.pickup_area);
        // How it travels is news only while the Order is under way.
        const over = ENDED.includes(order.status) || order.status === "completed";
        return {
            stage: shown.headline,
            tone: shown.tone,
            lines: [[money, pickupDay, price], [order.farm_name, where, over ? "" : travels(order, role)]]
                .map((parts) => parts.filter(Boolean)).filter((parts) => parts.length),
        };
    }

    function view(order, role, now = Date.now()) {
        // An Open Delivery is an Accepted Order that no Mover has chosen yet.
        if (role === "mover" && order.open) order = {...order, status: "accepted", fulfilment: "mover"};
        const actions = allowedActions(order, role, now);
        const keys = actions.map((action) => action.key);
        const main = actions.find((action) => action.kind === "primary");
        const over = ENDED.includes(order.status) || order.status === "completed";
        // An Accepted Buyer Pickup has no button for the Buyer, but collecting
        // it is their move (code review P9).
        const collect = role === "buyer" && order.status === "accepted" && pickup(order);
        const bucket = main || collect ? "you" : over ? "past" : "waiting";
        // Colour by viewer (ticket 18): Arrived is done for the Mover, whose
        // job it was, and waiting for everyone else; Closed as Unpaid is red
        // for the Buyer, whom it blocks, and simply ended for the others.
        let tone = bucket === "you" ? "you" : "wait";
        if (order.status === "completed" || (order.status === "arrived" && role === "mover")) tone = "done";
        else if (order.status === "unpaid" && role === "buyer") tone = "danger";
        else if (ENDED.includes(order.status)) tone = "ended";
        else if (overdue(order)) tone = "danger";
        const icon = {done: "circle-check", ended: "circle-x", danger: "triangle-alert"}[tone]
            || (main && TONE_ICON[main.key]) || (collect && TONE_ICON.collected) || (problemOpen(order) ? "flag" : "clock");
        const rank = {you: 0, waiting: 2, past: order.status === "completed" ? 4 : 5}[bucket] + (bucket !== "past" && tone !== "danger" ? 1 : 0);
        const crop = order.crop_name || order.listing_title || "Crop";
        const farm = order.farm_name || "";
        const where = route(order);
        return {
            id: order.order_id,
            crop,
            farm,
            title: `${crop} · ${kg(order.quantity_kg ?? order.weight_kg)}`,
            total: rowAmount(order, role),
            route: where,
            bucket,
            stage: ENDED.includes(order.status) ? "ended" : order.status,
            headline: headline(order, role, keys, now),
            tone,
            icon,
            tracker: tracker(order, now),
            next: nextStep(order, role, now),
            notes: [problemText(order), settledText(order, role)].filter(Boolean),
            actions,
            details: details(order, role, now),
            timeline: (order.history || []).map((item) => ({label: STATUS[item.status] || item.status, when: when(item.at, now), by: byWhom(order, role, item.by), note: historyNote(order, role, item.note)})),
            credit: order.route_attribution ? `Road distance ${order.route_attribution}` : "",
            search: `${crop} ${farm} #${order.order_id} ${where}`.toLowerCase(),
            rank,
        };
    }

    function pickImage() {
        return new Promise((resolve) => {
            const input = document.createElement("input");
            input.type = "file"; input.accept = IMAGE_TYPES.join(","); input.capture = "environment";
            input.addEventListener("change", () => resolve(input.files[0] || null));
            // Closing the chooser without a photo gives null, so the button
            // that asked is enabled again (ticket 12).
            input.addEventListener("cancel", () => resolve(null));
            input.click();
        });
    }

    // Ask for an upload slot, PUT the photo to storage, and return the
    // upload token to send with "arrived". api(url, options) must throw on
    // an error response and return the parsed body otherwise.
    async function uploadArrivalPhoto(api, slotUrl, file) {
        if (!file) return null;
        if (!IMAGE_TYPES.includes(file.type)) throw new Error("Choose a JPG, PNG or WebP photo.");
        const slot = await api(slotUrl, {method: "POST", body: JSON.stringify({content_type: file.type, size: file.size})});
        const sent = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: file});
        if (!sent.ok) throw new Error("The photo could not be uploaded. Try again.");
        return slot.upload_token;
    }

    // A random key that makes retrying a proposal safe. Browsers give
    // crypto.randomUUID only on HTTPS or localhost; on plain http:// from
    // another address (a phone, LAN testing) build the same v4 UUID from
    // crypto.getRandomValues, which they always give.
    function idempotencyKey(source = globalThis.crypto) {
        if (typeof source.randomUUID === "function") return source.randomUUID();
        const bytes = source.getRandomValues(new Uint8Array(16));
        bytes[6] = (bytes[6] & 0x0f) | 0x40;
        bytes[8] = (bytes[8] & 0x3f) | 0x80;
        const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
        return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
    }

    window.ordersV3 = {STATUS, PROBLEM, problemText, settledText, FULFILMENT, ENDED, ACTIVE, when, roadDistance, etaText, buyerRecord, buyerActions, withdrawGivesStrike, collectBy, farmerActions, moverActions, steps, nextStep, view, noteDetails, messageLabel, party, pickImage, uploadArrivalPhoto, idempotencyKey};
})();
