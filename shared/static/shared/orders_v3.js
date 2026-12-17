(() => {
    "use strict";
    // v3 Order screens shared by the Buyer and Farmer portals: labels, which
    // actions an Order allows right now, the status steps, the Order card and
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
    const peso = (value) => `₱${Number(value || 0).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
    const kg = (value) => `${Number(value || 0).toLocaleString("en-US", {maximumFractionDigits: 2})} kg`;
    const when = (value) => (value ? new Date(value).toLocaleString() : "");
    // Road distances come from OpenStreetMap data, which must be credited
    // wherever one is shown (ticket 13).
    const roadDistance = (item) => (item.distance_km === null || item.distance_km === undefined ? null : `${Number(item.distance_km).toLocaleString("en-US", {maximumFractionDigits: 2})} km by road (${item.route_attribution})`);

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
    const payBy = (order) => (order.pay_by ? ` by ${when(order.pay_by)}` : "");
    const overdueText = (order, buyer) => (buyer ? `Your Payment of ${peso(order.total)} is overdue. Pay now, or report a problem; until you pay, you can't propose new Orders.` : "The Buyer's Payment is overdue; Farm to Home Staff are chasing it.");
    // Instead of paying, a problem can be reported once while the Buyer is
    // asked to pay, even once it is overdue (ticket 44, decision of 2026-12-17).
    const canReport = (order) => owes(order) && !order.problem_reported_at;
    const problemText = (order) => (order.problem_reported_at ? `Problem reported${PROBLEM[order.problem_kind] ? ` (${PROBLEM[order.problem_kind]})` : ""}: ${order.problem_note || ""}` : null);
    // What Staff settled a problem at, and which Payout bears the shortfall.
    function settledText(order) {
        if (!order.problem_settled_at) return null;
        const full = Number(order.produce_total || 0) + (pickup(order) ? 0 : Number(order.delivery_fee || 0));
        const fee = Number(order.delivery_fee_shortfall || 0);
        return `Settled at ${peso(order.total)} of ${peso(full)}: the Farmer's Payout is ${peso(order.farmer_shortfall)} less${fee ? `, the Delivery Fee ${peso(fee)} less` : ""}.`;
    }
    const settledPay = (order) => `Staff settled the problem you reported. Pay ${peso(order.total)}${payBy(order)} to complete the Order.`;

    // Withdrawing an Accepted Order from 24 hours before its Pickup Date
    // gives the Buyer a Strike (ticket 42); the server says from when.
    // A Buyer Pickup lapses if not collected within 3 days after its Pickup
    // Date (ticket 45): the last day to collect it, as YYYY-MM-DD. After a
    // switch to Buyer Pickup later than the Pickup Date, the 3 days count from
    // the day of the switch (server days are UTC).
    const COLLECT_WITHIN_DAYS = 3;
    const collectBy = (pickupDate) => new Date(Date.parse(`${pickupDate}T00:00:00Z`) + COLLECT_WITHIN_DAYS * 86400000).toISOString().slice(0, 10);
    const switchedLate = (order) => Boolean(order.switched_to_pickup_at) && order.switched_to_pickup_at.slice(0, 10) > order.pickup_date;
    const collectFrom = (order) => (switchedLate(order) ? order.switched_to_pickup_at.slice(0, 10) : order.pickup_date);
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

    // One sentence about what happens next, for the viewer's role.
    function nextStep(order, role, now = Date.now()) {
        const buyer = role === "buyer";
        switch (order.status) {
        case "proposed":
            return buyer ? "Waiting for the Farmer to accept and set a Pickup Date." : "Accept with a Pickup Date, or decline.";
        case "accepted": {
            if (pickup(order) && switchedLate(order)) {
                const by = collectBy(collectFrom(order));
                return buyer ? `Collect the produce at the Farm by ${by}. You pay ${peso(order.total)} once you have collected it. If it isn't collected by then, it lapses and you get a Strike.` : `The Buyer collects by ${by}. Mark it collected when they come.`;
            }
            if (pickup(order)) return buyer ? `Collect the produce at the Farm on ${order.pickup_date}. You pay ${peso(order.total)} once you have collected it. If it isn't collected by ${collectBy(order.pickup_date)}, it lapses and you get a Strike.` : `The Buyer collects on ${order.pickup_date}. Mark it collected when they come.`;
            const toPay = buyer ? ` You pay ${peso(order.total)} once it has arrived.` : "";
            if (order.fulfilment === "farmer_delivers") return buyer ? `The Farmer delivers on ${order.pickup_date}.${toPay}` : `Deliver on ${order.pickup_date}. Mark it picked up when you set off.`;
            if (order.unchosen_choice_open) return "No Mover chose this delivery. Cancel it, or collect it yourself with no Delivery Fee.";
            return order.mover ? `${order.mover.name} will carry it on ${order.pickup_date}.${toPay}` : `Waiting for a Mover to choose this delivery (Pickup Date ${order.pickup_date}).${toPay}`;
        }
        case "picked_up":
            if (pickup(order) && problemOpen(order)) return "A problem was reported. Staff will settle it.";
            if (pickup(order) && overdue(order)) return overdueText(order, buyer);
            if (pickup(order) && order.problem_settled_at) return buyer ? settledPay(order) : "Staff settled the problem. Waiting for the Buyer's Payment; your Payout follows.";
            if (pickup(order)) return buyer ? `You collected it. Pay ${peso(order.total)}${payBy(order)} to complete the Order, or report a problem.` : "The Buyer collected it. Waiting for their Payment; your Payout follows.";
            return order.fulfilment === "farmer_delivers" && !buyer ? "Mark it arrived with a photo at the business." : "On the way.";
        case "arrived":
            if (problemOpen(order)) return "A problem was reported. Staff will settle it.";
            if (order.payment_requested_at) {
                if (paid(order)) return "Payment received.";
                if (overdue(order)) return overdueText(order, buyer);
                if (order.problem_settled_at) return buyer ? settledPay(order) : "Staff settled the problem. Waiting for the Buyer's Payment; Payouts follow.";
                return buyer ? `It arrived. Pay ${peso(order.total)}${payBy(order)} to complete the Order, or report a problem.` : "Arrived. Waiting for the Buyer's Payment; Payouts follow.";
            }
            return "Arrived.";
        case "completed":
            return "Completed.";
        case "declined":
            return order.decline_reason ? `Declined: ${order.decline_reason}` : "Declined by the Farmer.";
        case "withdrawn":
            return "Withdrawn by the Buyer.";
        case "lapsed":
            return switchedLate(order) ? "Lapsed: not collected within 3 days after switching to Buyer Pickup." : "Lapsed: not collected within 3 days after the Pickup Date.";
        case "unpaid":
            return buyer ? "Closed as Unpaid: you never paid, so nobody was paid. You can't propose new Orders until Farm to Home lifts the block." : "Closed as Unpaid: the Buyer never paid, so nobody was paid.";
        case "cancelled": {
            const last = (order.history || []).filter((item) => item.status === "cancelled").pop();
            return last && last.note ? `Cancelled: ${last.note}` : "Cancelled.";
        }
        default:
            return "";
        }
    }

    function node(tag, text, className) {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    }

    // actions: [{label, run, kind: "primary" | "danger" | undefined}]; run may
    // be async; onError receives anything it throws.
    function card(order, {role, actions = [], onError = () => {}} = {}) {
        const article = node("article", undefined, "panel order-card");
        const head = node("div", undefined, "order-head");
        head.append(
            node("h2", `Order #${order.order_id} · ${order.crop_name || order.listing_title || "Crop"}`),
            node("span", STATUS[order.status] || order.status, `order-pill is-${ENDED.includes(order.status) ? "ended" : order.status}`),
        );
        article.append(head);
        const list = node("ol", undefined, "order-steps");
        steps(order).forEach((step) => list.append(node("li", step.label, `is-${step.state}`)));
        article.append(list);
        const facts = node("dl", undefined, "order-facts");
        const fact = (label, value) => { if (value) facts.append(node("dt", label), node("dd", value)); };
        fact("Quantity", `${kg(order.quantity_kg)}${order.is_preorder ? " (Preorder)" : ""}`);
        fact("Agreed price", `${peso(order.agreed_price_per_kg)}/kg${Number(order.agreed_price_per_kg) !== Number(order.listing_price_per_kg) ? ` (listed at ${peso(order.listing_price_per_kg)})` : ""}`);
        fact("Produce", peso(order.produce_total));
        if (order.fulfilment !== "buyer_pickup") fact("Delivery Fee", `${peso(order.delivery_fee)}${order.distance_km !== null && order.distance_km !== undefined ? ` · ${order.distance_km} km` : ""}`);
        fact("Total", peso(order.total));
        fact("How", FULFILMENT[order.fulfilment] || order.fulfilment);
        if (order.mover) fact("Mover", order.mover.name);
        fact("Pickup Date", order.pickup_date);
        fact("Buyer's record", buyerRecord(order.buyer_record));
        article.append(facts);
        if (order.route_attribution) article.append(node("p", `Road distance ${order.route_attribution}`, "muted order-attribution"));
        const next = nextStep(order, role);
        if (next) article.append(node("p", next, `order-next${ACTIVE.includes(order.status) ? " is-active" : ""}`));
        if (order.problem_reported_at) article.append(node("p", problemText(order), "order-problem"));
        if (order.problem_settled_at) article.append(node("p", settledText(order), "order-problem"));
        if (actions.length) {
            const row = node("div", undefined, "buyer-actions");
            actions.forEach((action) => {
                const button = node("button", action.label, action.kind === "primary" ? "primary small" : `secondary small${action.kind === "danger" ? " danger" : ""}`);
                button.type = "button";
                button.addEventListener("click", async () => {
                    button.disabled = true;
                    try { await action.run(); } catch (error) { onError(error); } finally { button.disabled = false; }
                });
                row.append(button);
            });
            article.append(row);
        }
        if (order.history && order.history.length) {
            const details = node("details", undefined, "order-history");
            details.append(node("summary", "History"));
            const items = node("ul");
            order.history.forEach((item) => {
                items.append(node("li", `${when(item.at)} · ${STATUS[item.status] || item.status} · ${BY[item.by] || item.by || ""}${item.note ? ` · ${item.note}` : ""}`));
            });
            details.append(items);
            article.append(details);
        }
        return article;
    }

    function pickImage() {
        return new Promise((resolve) => {
            const input = document.createElement("input");
            input.type = "file"; input.accept = IMAGE_TYPES.join(","); input.capture = "environment";
            input.addEventListener("change", () => resolve(input.files[0] || null));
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

    window.ordersV3 = {STATUS, PROBLEM, problemText, settledText, FULFILMENT, ENDED, ACTIVE, peso, kg, when, roadDistance, buyerRecord, buyerActions, withdrawGivesStrike, collectBy, farmerActions, steps, nextStep, card, pickImage, uploadArrivalPhoto, idempotencyKey};
})();
