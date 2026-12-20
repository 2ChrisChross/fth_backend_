// The Ratings panel (capstone ticket 37), shared by the Farmer, Buyer and
// Mover portals: rate the people on each Completed Order within 7 days, and
// see one's own Ratings with what each was about. The rules are the server's
// (businesses/ratings.py); this only shows them.
(() => {
    "use strict";
    const box = document.querySelector("[data-ratings]");
    if (!box || !window.portal || !portal.hasSession()) return;
    const base = `${box.dataset.api}/ratings`;
    const toGive = box.querySelector("[data-to-give]");
    const summary = box.querySelector("[data-summary]");
    const receivedList = box.querySelector("[data-received]");
    const result = box.querySelector("[data-result]");
    const format = window.fthFormat;
    const ROLE = {buyer: "Buyer", farmer: "Farmer", mover: "Mover"};
    const FRESHNESS = {fresh: "Fresh", use_soon: "Use soon", past: "Past"};

    function node(tag, className, text) {
        const el = document.createElement(tag);
        if (className) el.className = className;
        if (text !== undefined) el.textContent = text;
        return el;
    }
    const day = (value) => (format ? format.date(value) : value);
    const stars = (count) => `${count} star${count === 1 ? "" : "s"}`;
    const answerText = (rating) => (rating.no_opinion ? "No opinion" : stars(rating.stars));

    // What the person already answered, and whether it is still hidden.
    function answered(rating, rateBy) {
        const parts = [`You gave ${answerText(rating)}`];
        if (rating.comment) parts.push(rating.comment_state === "approved" ? "comment shown" : "comment waiting for Staff");
        parts.push(rating.revealed ? "revealed" : `hidden until they rate you or ${day(rateBy)} ends`);
        return parts.join(" · ");
    }

    function personForm(order, person) {
        const wrap = node("div", "fth-ratings-person");
        wrap.append(node("p", "", `${ROLE[person.rated]}: ${person.name}`));
        const meta = node("p", "fth-ratings-meta", person.rating ? answered(person.rating, order.rate_by) : "Not rated yet");
        wrap.append(meta);
        if (!person.can_answer) return wrap;
        const choices = node("fieldset", "fth-ratings-stars");
        choices.append(node("legend", "fth-sr-only", `Your Rating of ${person.name}`));
        const radios = [];
        for (const value of [1, 2, 3, 4, 5, "none"]) {
            const label = node("label");
            const input = document.createElement("input");
            input.type = "radio";
            input.name = `rating-${order.order_id}-${person.rated}`;
            input.value = String(value);
            const current = person.rating;
            input.checked = Boolean(current) && (value === "none" ? current.no_opinion : current.stars === value);
            label.append(input, node("span", "", value === "none" ? "No opinion" : stars(value)));
            choices.append(label);
            radios.push(input);
        }
        const comment = document.createElement("textarea");
        comment.maxLength = 500;
        comment.placeholder = "Comment (optional). Staff check it before anyone else sees it.";
        comment.value = (person.rating && person.rating.comment) || "";
        const error = node("p", "fth-error");
        error.setAttribute("role", "alert");
        const save = node("button", "fth-btn is-primary", person.rating ? "Change Rating" : "Save Rating");
        save.type = "button";
        save.addEventListener("click", async () => {
            error.textContent = ""; result.textContent = "";
            const chosen = radios.find((input) => input.checked);
            if (!chosen) { error.textContent = "Choose 1 to 5 stars, or No opinion."; return; }
            const body = chosen.value === "none" ? {no_opinion: true} : {stars: Number(chosen.value), comment: comment.value.trim()};
            if (body.no_opinion && comment.value.trim()) { error.textContent = "A comment needs stars."; return; }
            save.disabled = true;
            try {
                const response = await portal.api(`${base}/orders/${order.order_id}/${person.rated}/`, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
                if (!response.ok) { error.textContent = portal.flatten(response.data) || "Could not save the Rating."; return; }
                result.textContent = response.data.revealed ? "Saved. Both of you have answered, so your Ratings are now shown." : "Saved. It stays hidden until they rate you or the 7 days end.";
                await load();
            } catch (failure) { error.textContent = "Could not reach the server."; }
            finally { save.disabled = false; }
        });
        wrap.append(choices, comment, save, error);
        return wrap;
    }

    function showToGive(orders) {
        if (!orders.length) { toGive.textContent = "Nothing to rate right now."; return; }
        toGive.replaceChildren(...orders.map((order) => {
            const card = node("div", "fth-ratings-order");
            card.append(node("p", "", `Order #${order.order_id}: ${format ? format.weight(order.quantity_kg) : order.quantity_kg} of ${order.crop_name}. Rate by ${day(order.rate_by)}.`));
            order.people.forEach((person) => card.append(personForm(order, person)));
            return card;
        }));
    }

    // What a Rating was about, for the person rated only.
    function aboutText(about, role) {
        if (!about) return "";
        if (role === "mover") {
            const vehicle = about.vehicle ? [about.vehicle.name, about.vehicle.plate].filter(Boolean).join(" ") : "";
            return `Driver: ${about.driver || "not recorded"} · Vehicle: ${vehicle || "not recorded"}`;
        }
        if (role === "farmer") {
            const fresh = about.freshness_at_pickup ? ` · ${FRESHNESS[about.freshness_at_pickup.level] || about.freshness_at_pickup.level} at pickup` : "";
            return `${about.crop}${about.farm ? ` from ${about.farm}` : ""} · Pickup Date ${day(about.pickup_date)}${fresh}`;
        }
        return `${about.dropoff ? `Drop-off ${about.dropoff}` : "Buyer Pickup"} · Pickup Date ${day(about.pickup_date)} · ${about.paid_on_time ? "paid on time" : "paid late"}`;
    }

    function showMine(mine, received, role) {
        summary.textContent = mine.average !== null && mine.average !== undefined
            ? `Average ${mine.average} from ${mine.count} Rating${mine.count === 1 ? "" : "s"}.`
            : `Your average shows once you have ${mine.shown_from} Ratings with stars (${mine.count} so far).`;
        receivedList.replaceChildren(...received.map((rating) => {
            const item = node("li");
            item.append(node("p", "", `${answerText(rating)} from ${rating.from} · Order #${rating.order_id}`));
            if (rating.comment) item.append(node("p", "", `“${rating.comment}”`));
            item.append(node("p", "fth-ratings-meta", aboutText(rating.about, role)));
            return item;
        }));
    }

    async function load() {
        const [owed, mine, received] = await Promise.all([
            portal.api(`${base}/to-give/`),
            portal.api(`${base}/summary/`),
            portal.api(`${base}/received/?limit=20`),
        ]);
        if (owed.ok) showToGive(owed.data); else toGive.textContent = "Could not load your Ratings to give.";
        if (mine.ok && received.ok) showMine(mine.data, received.data.results || [], box.dataset.role);
        else summary.textContent = "Could not load your Ratings.";
    }
    window.fthRatings = {load};
    load();
})();
