// The rating screen (capstone ticket 40), shared by the Farmer, Buyer and
// Mover portals. When the person opens their portal, or signs in, with
// Ratings Due, it comes first: each Order to rate with its people (stars or
// "No opinion"), "Skip this Order", "Skip all" and "Later". Both skips ask
// first, in neutral words with two equal buttons (capstone ticket 47: FTC,
// OECD, EU DSA recital 67). The rules are the server's
// (businesses/ratings_due.py); this only shows them. Never show an app-store
// review prompt from here.
(() => {
    "use strict";
    const dialog = document.querySelector("[data-ratings-due]");
    if (!dialog || !window.portal || !portal.hasSession()) return;
    const base = `${dialog.dataset.api}/ratings`;
    const list = dialog.querySelector("[data-due-list]");
    const skipAllButton = dialog.querySelector("[data-skip-all]");
    const later = dialog.querySelector("[data-later]");
    const result = dialog.querySelector("[data-due-result]");
    const format = window.fthFormat;
    const ROLE = {buyer: "Buyer", farmer: "Farmer", mover: "Mover"};
    const LATER_KEY = "fth-ratings-due-later";
    // The skip question says the skip is final, and nothing more.
    const FINAL = {
        one: (orderId) => `A skip is final. You can't rate Order #${orderId} later.`,
        all: (count) => `A skip is final. You can't rate ${count === 1 ? "this Order" : `these ${plural(count)}`} later.`,
    };
    let orders = [];

    function node(tag, className, text) {
        const el = document.createElement(tag);
        if (className) el.className = className;
        if (text !== undefined) el.textContent = text;
        return el;
    }
    const day = (value) => (format ? format.date(value) : value);
    const stars = (count) => `${count} star${count === 1 ? "" : "s"}`;
    const plural = (count) => `${count} Order${count === 1 ? "" : "s"}`;
    // Which Orders "Later" was chosen for: a newly due Order opens it again.
    const dueKey = () => orders.map((order) => order.order_id).join(",");

    function button(text, className = "fth-btn") {
        const el = node("button", className, text);
        el.type = "button";
        return el;
    }

    // "Skip?": resolves true only for Skip. Both buttons look the same, so
    // neither is pushed; Escape, like Rate now, keeps the Order.
    function askSkip(title, message) {
        return new Promise((resolve) => {
            const ask = node("dialog", "fth-dialog");
            ask.setAttribute("aria-label", title);
            const rateNow = button("Rate now");
            const skip = button("Skip");
            const actions = node("div", "fth-dialog-actions");
            actions.append(skip, rateNow);
            ask.append(node("h2", "fth-dialog-title", title), node("p", "fth-dialog-body", message), actions);
            const finish = (answer) => {
                ask.close();
                if (typeof ask.remove === "function") ask.remove();
                resolve(answer);
            };
            rateNow.addEventListener("click", () => finish(false));
            skip.addEventListener("click", () => finish(true));
            ask.addEventListener("cancel", () => finish(false));
            document.body.append(ask);
            ask.showModal();
            rateNow.focus();
        });
    }

    function personChoice(order, person) {
        const wrap = node("div", "fth-ratings-person");
        wrap.append(node("p", "", `${ROLE[person.rated]}: ${person.name}`));
        if (person.rating) {
            wrap.append(node("p", "fth-ratings-meta", "Answered"));
            return {wrap, read: () => null};
        }
        const choices = node("fieldset", "fth-ratings-stars");
        choices.append(node("legend", "fth-sr-only", `Your Rating of ${person.name}`));
        const radios = [];
        for (const value of [1, 2, 3, 4, 5, "none"]) {
            const label = node("label");
            const input = document.createElement("input");
            input.type = "radio";
            input.name = `due-${order.order_id}-${person.rated}`;
            input.value = String(value);
            label.append(input, node("span", "", value === "none" ? "No opinion" : stars(value)));
            choices.append(label);
            radios.push(input);
        }
        const comment = document.createElement("textarea");
        comment.maxLength = 500;
        comment.placeholder = "Comment (optional). Staff check it before anyone else sees it.";
        wrap.append(choices, comment);
        const read = () => {
            const chosen = radios.find((input) => input.checked);
            if (!chosen) return null;
            if (chosen.value === "none") return comment.value.trim() ? {commentWithoutStars: true} : {no_opinion: true};
            return {stars: Number(chosen.value), comment: comment.value.trim()};
        };
        return {wrap, read};
    }

    function orderCard(order) {
        const card = node("div", "fth-ratings-order");
        const weight = format ? format.weight(order.quantity_kg) : order.quantity_kg;
        card.append(node("p", "", `Order #${order.order_id}: ${weight} of ${order.crop_name}. Rate by ${day(order.rate_by)}.`));
        const people = order.people.map((person) => ({person, ...personChoice(order, person)}));
        people.forEach(({wrap}) => card.append(wrap));
        const error = node("p", "fth-error");
        error.setAttribute("role", "alert");
        const save = button("Save Ratings", "fth-btn is-primary");
        const skip = button("Skip this Order");
        save.addEventListener("click", async () => {
            error.textContent = "";
            const answers = people.map(({person, read}) => ({person, body: read()})).filter((item) => item.body);
            if (!answers.length) { error.textContent = "Choose 1 to 5 stars, or No opinion, for someone."; return; }
            if (answers.some(({body}) => body.commentWithoutStars)) { error.textContent = "A comment needs stars."; return; }
            save.disabled = true;
            try {
                for (const {person, body} of answers) {
                    const response = await portal.api(`${base}/orders/${order.order_id}/${person.rated}/`, {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
                    if (!response.ok) { error.textContent = portal.flatten(response.data) || "Could not save the Rating."; return; }
                }
                result.textContent = "Thank you. Your Ratings are saved.";
                await load();
            } catch (failure) { error.textContent = "Could not reach the server."; }
            finally { save.disabled = false; }
        });
        skip.addEventListener("click", async () => {
            if (!(await askSkip(`Skip Order #${order.order_id}?`, FINAL.one(order.order_id)))) return;
            await post(`${base}/due/orders/${order.order_id}/skip/`, error);
        });
        const actions = node("div", "fth-actions");
        actions.append(save, skip);
        card.append(actions, error);
        return card;
    }

    async function post(url, error) {
        try {
            const response = await portal.api(url, {method: "POST"});
            if (!response.ok) { error.textContent = portal.flatten(response.data) || "Could not skip."; return; }
            show(response.data.due);
        } catch (failure) { error.textContent = "Could not reach the server."; }
    }

    function refreshPanel() {
        if (window.fthRatings && typeof window.fthRatings.load === "function") window.fthRatings.load();
    }

    function show(due) {
        orders = due.orders || [];
        refreshPanel();
        if (!orders.length) { dialog.close(); return; }
        list.replaceChildren(...orders.map(orderCard));
        skipAllButton.textContent = `Skip all ${plural(orders.length)}`;
    }

    async function load() {
        const response = await portal.api(`${base}/due/`);
        if (!response.ok) return;
        show(response.data);
    }

    skipAllButton.addEventListener("click", async () => {
        if (!(await askSkip(`Skip all ${plural(orders.length)}?`, FINAL.all(orders.length)))) return;
        await post(`${base}/due/skip-all/`, result);
    });
    later.addEventListener("click", () => {
        sessionStorage.setItem(LATER_KEY, dueKey());
        dialog.close();
    });

    async function open() {
        const response = await portal.api(`${base}/due/`);
        if (!response.ok || !response.data.count) return;
        orders = response.data.orders;
        if (sessionStorage.getItem(LATER_KEY) === dueKey()) return;
        show(response.data);
        // Out of any hidden portal panel, so the dialog can show.
        document.body.append(dialog);
        dialog.showModal();
    }
    window.fthRatingsDue = {open};
    open();
})();
