(() => {
    "use strict";
    // v3 Order screens shared by the Buyer and Farmer portals: labels, which
    // actions an Order allows right now, the status steps, the Order card and
    // the arrival-photo upload. The server checks every action again; these
    // rules only decide which buttons to show.
    const HOUR = 3600 * 1000;
    const STATUS = {
        proposed: "Proposed",
        accepted: "Accepted",
        declined: "Declined",
        withdrawn: "Withdrawn",
        lapsed: "Lapsed",
        paid: "Paid",
        picked_up: "Picked up",
        arrived: "Arrived",
        completed: "Completed",
        cancelled: "Cancelled",
        unpaid: "Unpaid",
    };
    const FULFILMENT = {buyer_pickup: "Buyer Pickup", farmer_delivers: "The Farmer delivers", mover: "A Mover delivers"};
    const BY = {buyer: "Buyer", farmer: "Farmer", mover: "Mover", staff: "Staff", system: "Automatic"};
    const ENDED = ["declined", "withdrawn", "lapsed", "cancelled", "unpaid"];
    const ACTIVE = ["proposed", "accepted", "paid", "picked_up", "arrived"];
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
    // Asked to pay, with no problem reported and the Payment not yet cleared.
    const owes = (order) => Boolean(order.payment_requested_at) && !order.problem_reported_at && !paid(order);
    // The Buyer has 24 hours to pay (ticket 43); past them the Payment is
    // overdue until it is made, and the Buyer can't propose new Orders.
    const overdue = (order) => Boolean(order.payment_overdue_at) && owes(order);
    const payBy = (order) => (order.pay_by ? ` by ${when(order.pay_by)}` : "");
    const overdueText = (order, buyer) => (buyer ? `Your Payment of ${peso(order.total)} is overdue. Pay now; until you do, you can't propose new Orders.` : "The Buyer's Payment is overdue; Farm to Home Staff are chasing it.");
    // A problem can be reported for 24 hours after arrival.
    const canReport = (order, now) => !order.problem_reported_at && now < time(order.arrived_at) + 24 * HOUR;

    // Withdrawing an Accepted Order from 24 hours before its Pickup Date
    // gives the Buyer a Strike (ticket 42); the server says from when.
    const withdrawGivesStrike = (order, now = Date.now()) => Boolean(order.withdraw_free_until) && now >= time(order.withdraw_free_until);

    function buyerActions(order, now = Date.now()) {
        const actions = [];
        if (["proposed", "accepted"].includes(order.status)) actions.push("withdraw");
        if (["accepted", "paid"].includes(order.status) && order.unchosen_choice_open) actions.push("unchosen");
        if (order.status === "picked_up" && pickup(order) && !paid(order)) actions.push("pay");
        if (order.status === "arrived" && order.payment_requested_at) {
            if (owes(order)) actions.push("pay");
            if (!paid(order) && canReport(order, now)) actions.push("report");
        } else if (order.status === "arrived" && order.confirm_by && !order.problem_reported_at && now < time(order.confirm_by)) {
            // An Order paid first is confirmed instead (ticket 41 removes this).
            actions.push("confirm", "report");
        }
        if (order.has_arrival_photo) actions.push("photo");
        return actions;
    }

    function farmerActions(order) {
        const actions = [];
        if (order.status === "proposed") actions.push("accept", "decline");
        if (["accepted", "paid"].includes(order.status) && order.fulfilment === "farmer_delivers") actions.push("picked_up");
        if (["accepted", "paid"].includes(order.status) && pickup(order)) actions.push("collected");
        if (order.status === "picked_up" && order.fulfilment === "farmer_delivers") actions.push("arrived");
        if (order.has_arrival_photo) actions.push("photo");
        return actions;
    }

    // The path an Order takes. Paying completes it, so there is no Paid step
    // unless the Order was paid first under the old flow (ticket 41 removes
    // that). A Buyer Pickup has no Arrived step.
    function steps(order) {
        const paidFirst = order.status === "paid" || (order.history || []).some((item) => item.status === "paid");
        const path = ["proposed", "accepted", "paid", "picked_up", "arrived", "completed"]
            .filter((status) => (status !== "paid" || paidFirst) && (status !== "arrived" || !pickup(order)));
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
            if (pickup(order)) return buyer ? `Collect the produce at the Farm on ${order.pickup_date}. You pay ${peso(order.total)} once you have collected it.` : `The Buyer collects on ${order.pickup_date}. Mark it collected when they come.`;
            const toPay = buyer ? ` You pay ${peso(order.total)} once it has arrived.` : "";
            if (order.fulfilment === "farmer_delivers") return buyer ? `The Farmer delivers on ${order.pickup_date}.${toPay}` : `Deliver on ${order.pickup_date}. Mark it picked up when you set off.`;
            if (order.unchosen_choice_open) return "No Mover chose this delivery. Cancel it, or collect it yourself with no Delivery Fee.";
            return order.mover ? `${order.mover.name} will carry it on ${order.pickup_date}.${toPay}` : `Waiting for a Mover to choose this delivery (Pickup Date ${order.pickup_date}).${toPay}`;
        }
        case "paid":
            if (order.fulfilment === "buyer_pickup") return buyer ? `Collect the produce at the Farm on ${order.pickup_date}.` : `The Buyer collects on ${order.pickup_date}. Mark it collected when they come.`;
            if (order.fulfilment === "farmer_delivers") return buyer ? `The Farmer delivers on ${order.pickup_date}.` : `Deliver on ${order.pickup_date}. Mark it picked up when you set off.`;
            if (order.unchosen_choice_open) return "No Mover chose this delivery. Choose a full refund, or collect it yourself and get the Delivery Fee back.";
            return order.mover ? `${order.mover.name} will carry it on ${order.pickup_date}.` : `Waiting for a Mover to choose this delivery (Pickup Date ${order.pickup_date}).`;
        case "picked_up":
            if (pickup(order) && overdue(order)) return overdueText(order, buyer);
            if (pickup(order)) return buyer ? `You collected it. Pay ${peso(order.total)}${payBy(order)} to complete the Order.` : "The Buyer collected it. Waiting for their Payment; your Payout follows.";
            return order.fulfilment === "farmer_delivers" && !buyer ? "Mark it arrived with a photo at the business." : "On the way.";
        case "arrived":
            if (order.problem_reported_at) return "A problem was reported. Staff will settle it.";
            if (order.payment_requested_at) {
                if (paid(order)) return "Payment received.";
                if (overdue(order)) return overdueText(order, buyer);
                return buyer ? `It arrived. Pay ${peso(order.total)}${payBy(order)} to complete the Order, or report a problem.` : "Arrived. Waiting for the Buyer's Payment; Payouts follow.";
            }
            if (order.confirm_by) return buyer ? `Confirm it, or report a problem, by ${when(order.confirm_by)}. Otherwise it completes by itself.` : `The Buyer has until ${when(order.confirm_by)} to confirm or report a problem.`;
            return "Arrived.";
        case "completed":
            return "Completed.";
        case "declined":
            return order.decline_reason ? `Declined: ${order.decline_reason}` : "Declined by the Farmer.";
        case "withdrawn":
            return "Withdrawn by the Buyer.";
        case "lapsed":
            return "Not paid within 24 hours.";
        case "unpaid":
            return "Closed as Unpaid: the Buyer never paid, so nobody was paid.";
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
        article.append(facts);
        if (order.route_attribution) article.append(node("p", `Road distance ${order.route_attribution}`, "muted order-attribution"));
        const next = nextStep(order, role);
        if (next) article.append(node("p", next, `order-next${ACTIVE.includes(order.status) ? " is-active" : ""}`));
        if (order.problem_note) article.append(node("p", `Problem reported: ${order.problem_note}`, "order-problem"));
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

    window.ordersV3 = {STATUS, FULFILMENT, ENDED, ACTIVE, peso, kg, when, roadDistance, buyerActions, withdrawGivesStrike, farmerActions, steps, nextStep, card, pickImage, uploadArrivalPhoto};
})();
