(() => {
    "use strict";
    const API = "/api/businesses";
    const V3 = `${API}/v3`;
    const orders = window.ordersV3;
    const format = window.fthFormat;
    const banner = document.getElementById("banner");
    const listingBox = document.getElementById("listings");
    const orderBox = document.getElementById("orders");
    const earlierBox = document.getElementById("earlier-orders");
    const pendingBox = document.getElementById("pending");
    const orderDialog = document.getElementById("order-dialog");
    const orderForm = document.getElementById("order-form");
    const quoteBox = document.getElementById("order-quote");
    const reportDialog = document.getElementById("report-dialog");
    const reportForm = document.getElementById("report-form");
    const unchosenDialog = document.getElementById("unchosen-dialog");
    const unchosenForm = document.getElementById("unchosen-form");
    const profileForm = document.getElementById("profile-form");
    const VIEWS = ["home", "marketplace", "orders", "messages", "notifications", "profile"];
    // pendingNotice: a result to show on the Orders page once it has loaded
    // ({orderId, text, tone}; orderId null puts it above the list).
    let profile, standing = null, listings = [], currentListing, currentOrder, quoteTimer, quoteSeq = 0, keepBanner = false, shownView = null, pendingNotice = null;
    const node = (tag, text, cls) => { const element = document.createElement(tag); if (text !== undefined) element.textContent = text; if (cls) element.className = cls; return element; };
    // A button whose errors show beside it, in `near` (code review P1).
    function button(label, action, kind = "", {icon = "", near = null} = {}) {
        const element = node("button", undefined, `fth-btn${kind ? ` ${kind}` : ""}`); element.type = "button";
        if (icon) element.append(window.fthLook.icon(icon));
        element.append(node("span", label));
        element.addEventListener("click", () => Promise.resolve().then(action).catch((error) => (near ? noteIn(near, errorText(error), "danger") : showError(error))));
        return element;
    }
    const errorText = (error) => error.message || "Could not reach the server.";
    // A closable result or error inside `box`, replacing the one before.
    function noteIn(box, text, tone = "done") {
        box.querySelectorAll(":scope > .fth-orders-notice").forEach((old) => old.remove());
        box.append(window.fthOrdersList.noticeBox(text, tone));
    }
    // The page banner is only for the page itself failing to load; results
    // and errors of an action show next to it (code review P1).
    function showError(error) {
        banner.className = "buyer-banner is-error";
        const close = node("button", undefined, "fth-close buyer-banner-close"); close.type = "button";
        close.setAttribute("aria-label", "Close"); close.append(window.fthLook.icon("x"));
        close.addEventListener("click", () => { banner.hidden = true; });
        banner.replaceChildren(window.fthLook.icon("circle-alert"), node("p", errorText(error)), close);
        banner.hidden = false;
    }
    // A result about an Order, next to its buttons on the Orders page: now
    // when the list shows, otherwise once it has loaded.
    function tellOrder(orderId, text, tone = "done") {
        if (shownView === "orders" && route().view === "orders") orderList.notice(orderId, text, tone);
        else pendingNotice = {orderId, text, tone};
    }
    function sayPending() {
        if (!pendingNotice) return;
        orderList.notice(pendingNotice.orderId, pendingNotice.text, pendingNotice.tone);
        pendingNotice = null;
    }
    async function api(url, options = {}) {
        const response = await portal.api(url, options);
        if (!response.ok) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
        return response.data;
    }
    const post = (url, body = {}) => api(url, {method: "POST", body: JSON.stringify(body)});
    // The hash names the view; "#orders/<order_id>" opens the Orders view
    // with that Order open (notifications link there).
    function route() {
        const [view, id] = location.hash.slice(1).split("/");
        const known = VIEWS.includes(view) ? view : "home";
        return {view: known, orderId: known === "orders" && /^\d+$/.test(id || "") ? Number(id) : null};
    }
    function showView() {
        const {view, orderId} = route();
        shownView = view;
        document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = panel.dataset.panel !== view; });
        window.fthLook.select(view);
        if (view === "home") loadHome().catch(showError);
        if (view === "orders") loadOrders().then(() => { orderList.select(orderId); sayPending(); }).catch(showError);
        if (view === "marketplace") loadListings().catch(showError);
        if (view === "messages") window.messaging.refresh();
    }
    // Switching tabs clears the banner; a switch the page makes itself keeps
    // it, since the banner says why ("Order #N proposed").
    function goTo(view) {
        if (location.hash === `#${view}`) { showView(); return; }
        keepBanner = true; location.hash = view;
    }

    // Home: what needs the Buyer now. "To pay" holds the Orders with a Pay
    // button; "Waiting on you" the other Orders whose next move is the
    // Buyer's (a choice to make, or a Buyer Pickup to collect): the Order
    // view-model's bucket "you", as the Orders page's "Needs you" filter.
    const PAY = (view) => view.actions.some((action) => action.key === "pay");
    function homeRow(order, view) {
        const item = node("li");
        const row = node("a", undefined, "fth-orders-row buyer-home-row");
        row.href = `#orders/${order.order_id}`;
        const main = node("span", undefined, "fth-orders-row-main");
        main.append(node("span", view.title, "fth-orders-crop"), node("span", [`#${view.id}`, view.farm].filter(Boolean).join(" · "), "fth-orders-sub"));
        const side = node("span", undefined, "fth-orders-row-side");
        side.append(node("span", view.headline, `fth-badge tone-${view.tone}`));
        if (view.total) side.append(node("span", view.total, "fth-orders-amount"));
        row.append(main, side);
        item.append(row);
        return item;
    }
    function fillGroup(key, rows) {
        document.getElementById(`home-${key}-section`).hidden = !rows.length;
        document.getElementById(`home-${key}-count`).textContent = rows.length ? String(rows.length) : "";
        document.getElementById(`home-${key}`).replaceChildren(...rows.map(([order, view]) => homeRow(order, view)));
    }
    function renderHome(items) {
        const views = items.map((order) => [order, orders.view(order, "buyer")]).sort((a, b) => a[1].rank - b[1].rank);
        const pay = views.filter(([, view]) => PAY(view));
        const you = views.filter(([, view]) => !PAY(view) && view.bucket === "you");
        fillGroup("pay", pay);
        fillGroup("you", you);
        document.getElementById("home-clear").hidden = Boolean(pay.length || you.length);
        const others = views.filter(([, view]) => view.bucket === "waiting").length;
        const more = document.getElementById("home-more");
        more.hidden = !others;
        if (others) {
            const link = node("a", "See all orders"); link.href = "#orders";
            more.replaceChildren(`${others} other Order${others === 1 ? " is" : "s are"} in progress. `, link);
        }
    }
    async function loadHome() { renderHome(await api(`${V3}/orders/`)); }

    // Marketplace: each card leads with the crop and its price per kg, then
    // the Farm and where it is. The browse filters (capstone ticket 06) go to
    // v3/listings/: Crop, In stock or Preorder and Sort always shown, the rest
    // behind "Filters". Search and Farm narrow the cards it sends, in the browser.
    const marketSearch = document.getElementById("market-search");
    const marketFarm = document.getElementById("market-farm");
    const marketForm = document.getElementById("market-filters");
    const marketResult = document.getElementById("market-filters-result");
    const marketFilterCount = document.getElementById("market-filters-count");
    const MARKET_FILTERS = {
        crop_type_id: "Crop", kind: "In stock or Preorder", sort: "Sort", category: "Category", province: "Province",
        municipality_city: "Town or city", min_kg: "At least (kg)", max_price: "Price per kg up to", harvest_from: "Harvest from",
        harvest_to: "Harvest to", freshness: "Fresh only",
    };
    const SHOWN_FILTERS = ["crop_type_id", "kind", "sort"];
    const marketField = (name) => marketForm.elements[name];
    // The filters that are set, trimmed, in the order of MARKET_FILTERS.
    const marketFilterValues = () => Object.fromEntries(Object.keys(MARKET_FILTERS)
        .map((name) => [name, name === "freshness" ? (marketField(name).checked ? "fresh" : "") : String(marketField(name).value || "").trim()])
        .filter(([, value]) => value));
    // Narrowed by the server: any filter but the sort.
    const serverNarrowed = () => Object.keys(marketFilterValues()).some((name) => name !== "sort");
    // Every crop type seen, so the Crop list keeps them all while one is chosen.
    const knownCrops = new Map();
    const cropOf = (listing) => listing.crop_name || listing.title || "Crop";
    const placeOf = (area) => format.place(area, {short: true});
    function stockLine(listing) {
        if (listing.is_preorder) {
            const harvest = listing.harvesting_start && listing.harvesting_end ? ` · harvest ${format.date(listing.harvesting_start)} – ${format.date(listing.harvesting_end)}` : "";
            return `Up to ${format.weight(listing.preorder_available_kg)}${harvest}`;
        }
        return `${format.weight(listing.available_stock_kg)} available`;
    }
    // `choices` are [value, label] pairs.
    function fillOptions(select, choices, all) {
        const current = select.value;
        select.replaceChildren(...[["", all], ...choices].map(([value, label]) => { const option = node("option", label); option.value = value; return option; }));
        select.value = choices.some(([value]) => value === current) ? current : "";
    }
    const distinct = (values) => [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b));
    function shownListings() {
        const query = marketSearch.value.trim().toLowerCase();
        return listings.filter((listing) => (!marketFarm.value || listing.farm_name === marketFarm.value)
            && (!query || [cropOf(listing), listing.title, listing.farm_name, placeOf(listing.farm_area)].join(" ").toLowerCase().includes(query)));
    }
    function photoBox(listing) {
        const box = node("div", undefined, "buyer-card-photo");
        const empty = () => { box.className = "buyer-card-photo is-empty"; box.replaceChildren(window.fthLook.icon("sprout")); };
        if (!listing.image_url) { empty(); return box; }
        const image = document.createElement("img");
        image.src = listing.image_url; image.alt = ""; image.loading = "lazy";
        image.addEventListener("error", empty);
        box.append(image);
        return box;
    }
    function listingCard(listing) {
        const card = node("article", undefined, "buyer-card");
        const body = node("div", undefined, "buyer-card-body");
        const head = node("div", undefined, "buyer-card-head");
        head.append(node("h2", cropOf(listing)));
        if (listing.is_preorder) head.append(node("span", "Preorder", "fth-badge tone-wait"));
        body.append(head);
        if (listing.title && listing.title !== cropOf(listing)) body.append(node("p", listing.title, "buyer-card-title"));
        const price = node("p", undefined, "buyer-card-price");
        price.append(node("strong", format.money(listing.price_per_kg)), node("span", " per kg"));
        body.append(price, node("p", [listing.farm_name || "Farm", placeOf(listing.farm_area)].filter(Boolean).join(" · "), "buyer-card-farm"), node("p", stockLine(listing), "buyer-card-stock"));
        if (listing.farmer_delivers) body.append(node("p", "The Farmer delivers", "buyer-card-stock"));
        // Freshness is an estimate, so it always comes with its wording (capstone ticket 01).
        if (listing.freshness) body.append(node("p", format.freshness(listing.freshness), `buyer-card-fresh is-${listing.freshness.level}`), node("p", format.FRESHNESS_NOTE, "buyer-card-note"));
        // A Preorder's typical season is for planning only (capstone ticket 08).
        if (listing.regional_season) body.append(node("p", `${listing.regional_season.availability} A typical season, not a guarantee of the harvest.`, "buyer-card-note"));
        const actions = node("div", undefined, "fth-actions buyer-card-actions");
        actions.append(button(listing.is_preorder ? "Preorder" : "Order", () => openOrderDialog(listing), "is-primary", {icon: "package", near: body}));
        if (listing.farmer_id) actions.append(button("Message Farmer", () => window.messaging.start(listing.farmer_id), "", {icon: "message-circle", near: body}));
        const photos = (listing.stage_photos || []).filter((photo) => photo.photo_url);
        if (photos.length) {
            const details = node("details", undefined, "buyer-card-growing");
            details.append(node("summary", `Growing photos (${photos.length})`));
            photos.forEach((photo) => {
                const figure = node("figure");
                const img = document.createElement("img"); img.src = photo.photo_url; img.alt = photo.caption || photo.stage_label; img.loading = "lazy";
                figure.append(img, node("figcaption", [photo.stage_label, format.date(photo.taken_on), photo.caption].filter(Boolean).join(" · ")));
                details.append(figure);
            });
            body.append(details);
        }
        // The buttons last, so they line up at the foot of every card.
        body.append(actions);
        card.append(photoBox(listing), body);
        return card;
    }
    function renderListings() {
        const shown = shownListings();
        const narrowed = serverNarrowed();
        const filtered = Boolean(marketSearch.value.trim() || marketFarm.value);
        const noun = (count) => `Listing${count === 1 ? "" : "s"}`;
        // Narrowed by the server, the full count is not known here.
        document.getElementById("market-count").textContent = narrowed ? `${shown.length} ${noun(shown.length)} ${shown.length === 1 ? "matches" : "match"}`
            : filtered ? `${shown.length} of ${listings.length} ${noun(listings.length)}` : `${listings.length} ${noun(listings.length)}`;
        if (!shown.length) {
            const none = node("div", undefined, "fth-empty buyer-market-none");
            if (!listings.length && !narrowed) {
                none.append(window.fthLook.icon("store"), node("h2", "Nothing for sale right now"), node("p", "Farms list their produce here. Check again soon."));
            } else {
                const clear = button("Show all Listings", () => { marketSearch.value = ""; marketFarm.value = ""; return clearMarketFilters(); }, "is-quiet");
                none.append(window.fthLook.icon("search"), node("h2", "No Listings match"), node("p", "Try another search or filter."), clear);
            }
            listingBox.replaceChildren(none);
            return;
        }
        listingBox.replaceChildren(...shown.map(listingCard));
    }
    // Each refused filter by its label, as the API names them.
    const marketRefusal = (data) => (data && typeof data === "object" && !data.detail
        ? Object.entries(data).map(([name, words]) => `${MARKET_FILTERS[name] || name}: ${[].concat(words).join(" ")}`).join(" ")
        : portal.flatten(data));
    // The Category filter offers the Produce Categories Staff keep (capstone
    // ticket 25), asked once; without them it still offers Any category.
    let categoriesAsked = false;
    async function loadCategories() {
        if (categoriesAsked) return;
        categoriesAsked = true;
        const response = await portal.api(`${V3}/produce-categories/`);
        if (response.ok) fillOptions(marketField("category"), response.data.map((item) => [item.category, item.category_name]), "Any category");
    }
    async function loadListings() {
        await loadCategories();
        const values = marketFilterValues();
        const hidden = Object.keys(values).filter((name) => !SHOWN_FILTERS.includes(name)).length;
        marketFilterCount.textContent = String(hidden); marketFilterCount.hidden = !hidden;
        const query = new URLSearchParams(values).toString();
        const response = await portal.api(`${V3}/listings/${query ? `?${query}` : ""}`);
        if (!response.ok) {
            if (response.status !== 400) throw new Error(portal.flatten(response.data) || `Request failed (${response.status}).`);
            marketResult.textContent = marketRefusal(response.data) || `Request failed (${response.status}).`;
            return;
        }
        marketResult.textContent = "";
        listings = response.data;
        listings.forEach((listing) => { if (listing.crop_type_id) knownCrops.set(String(listing.crop_type_id), cropOf(listing)); });
        fillOptions(marketField("crop_type_id"), [...knownCrops].sort(([, a], [, b]) => a.localeCompare(b)), "All crops");
        fillOptions(marketFarm, distinct(listings.map((listing) => listing.farm_name)).map((name) => [name, name]), "All Farms");
        renderListings();
    }
    function clearMarketFilters() {
        Object.keys(MARKET_FILTERS).forEach((name) => { if (name === "freshness") marketField(name).checked = false; else marketField(name).value = ""; });
        return loadListings();
    }
    marketSearch.addEventListener("input", renderListings);
    marketFarm.addEventListener("change", renderListings);
    marketForm.addEventListener("submit", (event) => { event.preventDefault(); loadListings().catch(showError); });
    // A changed choice (a list, a date or Fresh only) applies at once; typed numbers on Apply.
    marketForm.addEventListener("change", (event) => {
        const field = event && event.target;
        if (!field || !Object.keys(MARKET_FILTERS).some((name) => marketField(name) === field)) return;
        if (field.tagName === "SELECT" || field.type === "date" || field.type === "checkbox") loadListings().catch(showError);
    });
    document.getElementById("market-filters-clear").addEventListener("click", () => { clearMarketFilters().catch(showError); });

    // Proposing an Order
    function openOrderDialog(listing) {
        if (pending()) {
            // Said beside the Retry button, on the Orders page.
            noteIn(pendingBox, "Retry the pending proposal before proposing another order.", "danger");
            goTo("orders");
            return;
        }
        currentListing = listing;
        orderForm.reset();
        orderForm.elements.agreed_price_per_kg.value = Number(listing.price_per_kg).toFixed(2);
        const max = listing.is_preorder ? listing.preorder_available_kg : listing.available_stock_kg;
        orderForm.elements.quantity_kg.dataset.max = max;
        document.getElementById("order-title").textContent = `${listing.is_preorder ? "Preorder" : "Order"} ${cropOf(listing)}`;
        document.getElementById("order-description").textContent = `From ${listing.farm_name || "the Farm"}, listed at ${format.money(listing.price_per_kg)} per kg.`;
        document.getElementById("order-max").textContent = `Up to ${format.weight(max)}`;
        document.getElementById("delivery-who").textContent = listing.farmer_delivers
            ? "The Farmer brings it to your Business, for a Delivery Fee by road distance."
            : "A Mover brings it to your Business, for a Delivery Fee by road distance.";
        orderForm.querySelector("[data-result]").textContent = "";
        quoteNote("Enter a quantity to see the price.");
        orderDialog.showModal();
    }
    function quoteParams() {
        const e = orderForm.elements;
        if (!e.quantity_kg.value || Number(e.quantity_kg.value) <= 0) return null;
        return new URLSearchParams({quantity_kg: e.quantity_kg.value, agreed_price_per_kg: e.agreed_price_per_kg.value || "0", delivery_choice: e.delivery_choice.value});
    }
    // The price as a short receipt: produce, any Delivery Fee, and the total
    // with when it is paid. The road distance's map credit stays small.
    function quoteNote(text, error = false) {
        quoteBox.replaceChildren(node("p", text, error ? "buyer-receipt-note is-error" : "buyer-receipt-note"));
    }
    function receipt(quote) {
        const pickupOnly = quote.fulfilment === "buyer_pickup";
        const rows = [["Produce", `${format.weight(quote.quantity_kg)} × ${format.money(quote.agreed_price_per_kg)}`, quote.produce_total]];
        if (!pickupOnly) rows.push(["Delivery Fee", quote.distance_km === null || quote.distance_km === undefined ? "" : `${format.distance(quote.distance_km)} by road`, quote.delivery_fee]);
        rows.push(["Total", pickupOnly ? "Pay once you collect it" : "Pay once it arrives", quote.total]);
        const list = node("dl");
        rows.forEach(([label, what, amount], index) => {
            const row = node("div", undefined, index === rows.length - 1 ? "buyer-receipt-row is-total" : "buyer-receipt-row");
            row.append(node("dt", label), node("dd", what, "buyer-receipt-what"), node("dd", format.money(amount), "buyer-receipt-amount"));
            list.append(row);
        });
        quoteBox.replaceChildren(list);
        if (!pickupOnly && quote.route_attribution) quoteBox.append(node("small", `Road distance ${quote.route_attribution}`, "buyer-receipt-credit"));
    }
    async function refreshQuote() {
        const params = quoteParams();
        if (!params || !currentListing) { quoteNote("Enter a quantity to see the price."); return; }
        const seq = ++quoteSeq;
        quoteNote("Working out the price…");
        const response = await portal.api(`${V3}/listings/${currentListing.listing_id}/quote/?${params}`);
        if (seq !== quoteSeq) return;
        if (!response.ok) { quoteNote(portal.flatten(response.data) || "The price could not be worked out.", true); return; }
        receipt(response.data);
    }
    orderForm.addEventListener("input", () => { clearTimeout(quoteTimer); quoteTimer = setTimeout(() => refreshQuote().catch(showError), 400); });
    function pendingKey() { return `fth_buyer_pending_proposal_${profile.user_id}`; }
    function pending() { const value = sessionStorage.getItem(pendingKey()); return value ? JSON.parse(value) : null; }
    function refreshPending() { pendingBox.hidden = !pending(); }
    function clearPending() { sessionStorage.removeItem(pendingKey()); refreshPending(); }
    // The idempotency keys are stored before sending, so an unknown outcome
    // can be retried without placing a second Order. A payload with `items`
    // is a selection proposed together (capstone ticket 07).
    // Every message in a server answer, as one line.
    // A string `code` beside the words is for the app, never shown (as in
    // portal.flatten; mobile-app-asks ticket 04).
    const said = (value) => (typeof value === "string" ? value
        : Array.isArray(value) ? value.map(said).filter(Boolean).join(" ")
            : value && typeof value === "object" ? Object.entries(value).filter(([key, item]) => key !== "code" || typeof item !== "string").map(([, item]) => said(item)).filter(Boolean).join(" ") : "");
    class ProposalRefused extends Error {
        constructor(data) { super(said(data && data.detail !== undefined ? data.detail : data) || "The order could not be proposed."); this.data = data; }
    }
    async function sendProposal(payload) {
        sessionStorage.setItem(pendingKey(), JSON.stringify(payload)); refreshPending();
        const together = Array.isArray(payload.items);
        let response;
        try {
            response = await portal.api(together ? `${V3}/orders/batch/` : `${V3}/orders/`, {method: "POST", body: JSON.stringify(payload)});
        } catch (error) {
            throw new Error("The proposal outcome is unknown. Use Retry pending proposal before proposing again.");
        }
        if (!response.ok) {
            if (response.status >= 500 && response.status !== 503) {
                throw new Error("The proposal outcome is unknown. Use Retry pending proposal before proposing again.");
            }
            clearPending();
            if (together) throw new ProposalRefused(response.data);
            throw new Error(portal.flatten(response.data) || "The order could not be proposed.");
        }
        clearPending();
        if (orderDialog.open) orderDialog.close();
        if (together) {
            emptyBasket();
            const ids = response.data.orders.map((order) => `#${order.order_id}`);
            pendingNotice = {orderId: null, text: `${ids.length === 1 ? "Order" : "Orders"} ${ids.join(", ")} proposed, ${format.money(response.data.total)} in all. Each Farmer will accept or decline theirs.`, tone: "done"};
            goTo("orders");
            return;
        }
        pendingNotice = {orderId: response.data.order_id, text: `Order #${response.data.order_id} proposed. The Farmer will accept or decline it.`, tone: "done"};
        goTo(`orders/${response.data.order_id}`);
    }

    // The selection: Listings, possibly from different Farms, each with its
    // own quote, proposed together through v3/orders/batch/ (all or nothing).
    // It lives on this page only; leaving the portal empties it.
    let basket = [];
    const basketBox = document.getElementById("basket");
    const basketItems = document.getElementById("basket-items");
    const basketResult = document.getElementById("basket-result");
    function emptyBasket() { basket = []; renderBasket(); }
    function itemLine(item) {
        const quote = item.quote;
        if (item.error) return node("span", item.error, "buyer-basket-error");
        if (!quote) return node("span", "Working out the price…", "buyer-basket-sub");
        const fee = quote.fulfilment === "buyer_pickup" ? "Buyer Pickup, no Delivery Fee" : `Delivery Fee ${format.money(quote.delivery_fee)}`;
        return node("span", `${format.weight(quote.quantity_kg)} × ${format.money(quote.agreed_price_per_kg)} = ${format.money(quote.produce_total)} · ${fee}`, "buyer-basket-sub");
    }
    function renderBasket() {
        basketBox.hidden = !basket.length;
        document.getElementById("basket-count").textContent = basket.length ? `${basket.length} item${basket.length === 1 ? "" : "s"}` : "";
        basketItems.replaceChildren(...basket.map((item, index) => {
            const row = node("li", undefined, item.error ? "buyer-basket-item is-error" : "buyer-basket-item");
            const main = node("span", undefined, "buyer-basket-main");
            main.append(node("strong", `${cropOf(item.listing)} from ${item.listing.farm_name || "the Farm"}`), itemLine(item));
            const side = node("span", undefined, "buyer-basket-side");
            side.append(node("span", item.quote ? format.money(item.quote.total) : "", "buyer-basket-amount"), button("Remove", () => { basket.splice(index, 1); basketResult.textContent = ""; renderBasket(); }, "is-quiet"));
            row.append(main, side);
            return row;
        }));
        const quoted = basket.every((item) => item.quote);
        const total = basket.reduce((sum, item) => sum + (item.quote ? Number(item.quote.total) : 0), 0);
        document.getElementById("basket-total").textContent = basket.length ? (quoted ? `Total ${format.money(total)}, paid Order by Order once each one reaches you.` : "Working out the total…") : "";
        document.getElementById("basket-propose").disabled = !basket.length || !quoted;
    }
    async function quoteItem(item) {
        const {payload} = item;
        const params = new URLSearchParams({quantity_kg: payload.quantity_kg, agreed_price_per_kg: payload.agreed_price_per_kg, delivery_choice: payload.delivery_choice});
        const response = await portal.api(`${V3}/listings/${payload.listing_id}/quote/?${params}`);
        if (response.ok) { item.quote = response.data; item.error = ""; } else item.error = portal.flatten(response.data) || "The price could not be worked out.";
        renderBasket();
    }
    document.getElementById("add-to-basket").addEventListener("click", () => {
        if (!orderForm.reportValidity() || !currentListing) return;
        const e = orderForm.elements;
        const item = {listing: currentListing, payload: {listing_id: currentListing.listing_id, quantity_kg: e.quantity_kg.value, agreed_price_per_kg: Number(e.agreed_price_per_kg.value).toFixed(2), delivery_choice: e.delivery_choice.value}, quote: null, error: ""};
        basket.push(item);
        basketResult.textContent = "";
        orderDialog.close();
        renderBasket();
        quoteItem(item).catch(showError);
    });
    renderBasket();
    document.getElementById("basket-clear").addEventListener("click", () => { basketResult.textContent = ""; emptyBasket(); });
    document.getElementById("basket-propose").addEventListener("click", async (event) => {
        if (!basket.length) return;
        if (pending()) { noteIn(pendingBox, "Retry the pending proposal before proposing another order.", "danger"); goTo("orders"); return; }
        const send = event.currentTarget; send.disabled = true;
        basketResult.textContent = "";
        try {
            await sendProposal({items: basket.map((item) => ({...item.payload, idempotency_key: orders.idempotencyKey()}))});
        } catch (error) {
            // Nothing was proposed; each item says what stopped it.
            const answers = error.data && Array.isArray(error.data.items) ? error.data.items : [];
            basket.forEach((item, index) => { item.error = said(answers[index]); });
            renderBasket();
            basketResult.textContent = error.message;
        } finally { send.disabled = !basket.length; }
    });
    orderForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!orderForm.reportValidity() || !currentListing) return;
        const e = orderForm.elements;
        const payload = {listing_id: currentListing.listing_id, quantity_kg: e.quantity_kg.value, agreed_price_per_kg: Number(e.agreed_price_per_kg.value).toFixed(2), delivery_choice: e.delivery_choice.value, idempotency_key: orders.idempotencyKey()};
        const submit = orderForm.querySelector("button:not([type])"); submit.disabled = true;
        try { await sendProposal(payload); } catch (error) { orderForm.querySelector("[data-result]").textContent = error.message; }
        finally { submit.disabled = false; }
    });
    document.getElementById("retry-order").addEventListener("click", async (event) => {
        const payload = pending(); if (!payload) return;
        event.currentTarget.disabled = true;
        const retry = event.currentTarget;
        try { await sendProposal(payload); } catch (error) { noteIn(pendingBox, errorText(error), "danger"); }
        finally { retry.disabled = false; }
    });
    document.getElementById("close-order").addEventListener("click", () => orderDialog.close());

    // Orders
    // The Buyer's action map for the Orders list: label and what to do for
    // each action the Order view-model allows.
    function orderActions(order) {
        const base = `${V3}/orders/${order.order_id}`;
        const reload = () => loadOrders();
        const about = {order_id: order.order_id, crop_name: order.crop_name || order.listing_title || ""};
        return {
            pay: {label: order.payment && order.payment.status === "pending" ? "Continue to GCash" : `Pay ${format.money(order.total)} with GCash`, kind: "primary", run: async () => {
                const payment = await post(`${base}/pay/`);
                if (!payment.checkout_url) throw new Error("The payment page is not ready. Try again in a moment.");
                location.href = payment.checkout_url;
            }},
            withdraw: {label: "Withdraw", kind: "danger", run: async () => {
                const strike = orders.strikeNow(order, "withdraw")
                    ? " It is less than 24 hours before the Pickup Date, so this records a Strike against you."
                    : " No Strike: it is more than 24 hours before the Pickup Date.";
                const yes = await window.fthLook.confirm({
                    title: `Withdraw Order #${order.order_id} (${order.crop_name || order.listing_title || "Crop"})?`,
                    message: `This ends the Order and the Farmer is told. It can't be undone.${strike}`,
                    confirmLabel: "Withdraw", cancelLabel: "Keep the Order", tone: "danger",
                });
                if (!yes) return;
                const result = await post(`${base}/withdraw/`); await reload();
                orderList.notice(order.order_id, result.strike ? `Order #${order.order_id} was withdrawn and a Strike was recorded.` : `Order #${order.order_id} was withdrawn. The Farmer is told.`, result.strike ? "danger" : "done");
            }},
            report_problem: {label: "Report a problem", kind: "danger", run: () => openDialog(reportDialog, reportForm, order)},
            unchosen_choice: {label: "Cancel or collect it", kind: "primary", run: () => openDialog(unchosenDialog, unchosenForm, order)},
            photo: {label: "Arrival photo", run: async () => {
                const photo = await api(`${base}/arrival-photo/`);
                window.open(photo.url, "_blank", "noopener");
            }},
            // The conversation starts with "Order #12 (Tomato): ", so the
            // Farmer or Mover sees which Order it is about.
            message_farmer: {label: orders.messageLabel(order, "message_farmer"), run: () => window.messaging.start(order.farmer_id, about)},
            message_mover: {label: orders.messageLabel(order, "message_mover"), run: () => window.messaging.start(order.mover.user_id, about)},
        };
    }
    const orderList = window.fthOrdersList.create(orderBox, {
        role: "buyer",
        actions: orderActions,
        onError: (error) => orderList.notice(orderList.selected, errorText(error), "danger"),
        onSelect: (orderId) => { location.hash = orderId ? `orders/${orderId}` : "orders"; },
        empty: "No orders yet. Propose one from the Marketplace.",
    });
    function openDialog(dialog, form, order) {
        currentOrder = order; form.reset(); form.querySelector("[data-result]").textContent = ""; dialog.showModal();
    }
    reportForm.addEventListener("submit", async (event) => {
        event.preventDefault(); if (!reportForm.reportValidity() || !currentOrder) return;
        try {
            await post(`${V3}/orders/${currentOrder.order_id}/report-problem/`, {kind: reportForm.elements.kind.value, note: reportForm.elements.note.value.trim()});
            reportDialog.close(); await loadOrders();
            orderList.notice(currentOrder.order_id, `Problem reported for Order #${currentOrder.order_id}. Your 24 hours to pay are paused; Staff will be in touch.`);
        } catch (error) { reportForm.querySelector("[data-result]").textContent = error.message; }
    });
    unchosenForm.addEventListener("submit", async (event) => {
        event.preventDefault(); if (!unchosenForm.reportValidity() || !currentOrder) return;
        try {
            const choice = unchosenForm.elements.choice.value;
            await post(`${V3}/orders/${currentOrder.order_id}/unchosen-choice/`, {choice});
            unchosenDialog.close();
            await loadOrders();
            orderList.notice(currentOrder.order_id, choice === "cancel" ? `Order #${currentOrder.order_id} is cancelled. Nothing was paid, so nothing is owed.` : `Order #${currentOrder.order_id} is now a Buyer Pickup with no Delivery Fee. Pay for the produce when you collect it.`);
        } catch (error) { unchosenForm.querySelector("[data-result]").textContent = error.message; }
    });
    document.querySelectorAll("[data-close]").forEach((element) => element.addEventListener("click", () => element.closest("dialog").close()));
    async function loadOrders() {
        const [items, earlier] = await Promise.all([api(`${V3}/orders/`), api(`${API}/orders/`)]);
        refreshPending();
        orderList.render(items);
        renderEarlier(earlier);
    }
    function renderEarlier(items) {
        document.getElementById("earlier").hidden = !items.length;
        earlierBox.replaceChildren();
        items.forEach((order) => {
            const card = node("article", undefined, "fth-card");
            card.append(node("h3", `Reservation #${order.order_id} · ${order.crop_name || "Crop"}`), node("p", `${order.farm_name || "Farm"} · ${order.reservation_status} · quoted total ${format.money(order.total_payment)}`));
            const actions = node("div", undefined, "fth-actions");
            const action = (label, kind, run) => button(label, run, kind.trim(), {near: card});
            if (order.reservation_status === "reserved" && !order.trip_id) actions.append(action("Cancel reservation", " is-danger", async () => {
                const yes = await window.fthLook.confirm({
                    title: `Cancel Reservation #${order.order_id} (${order.crop_name || "Crop"})?`,
                    message: "The reservation ends and the Farmer is told. It can't be undone.",
                    confirmLabel: "Cancel reservation", cancelLabel: "Keep it", tone: "danger",
                });
                if (!yes) return;
                await post(`${API}/orders/${order.order_id}/cancel/`); await loadOrders();
            }));
            const about = {order_id: order.order_id, crop_name: order.crop_name || ""};
            if (order.farmer_id) actions.append(action("Message Farmer", "", () => window.messaging.start(order.farmer_id, about)));
            if (order.delivery_manager_id) actions.append(action("Message Mover", "", () => window.messaging.start(order.delivery_manager_id, about)));
            card.append(actions); earlierBox.append(card);
        });
    }

    // Back from GCash: ?payment=success|failed&order=<id>
    function paymentReturn() {
        const params = new URLSearchParams(location.search);
        const result = params.get("payment"); const orderId = params.get("order");
        if (!result || !orderId) return;
        history.replaceState(null, "", `${location.pathname}#orders/${orderId}`);
        // Shown next to the Order once the Orders page has loaded.
        pendingNotice = result === "success"
            ? {orderId: Number(orderId), text: `Thank you. Order #${orderId} is updated as soon as GCash confirms the payment.`, tone: "done"}
            : {orderId: Number(orderId), text: `The payment for Order #${orderId} did not go through. You can try again from the Order.`, tone: "danger"};
    }

    // Profile
    function renderProfile() {
        const details = document.getElementById("profile-details"); details.replaceChildren();
        [["Name", [profile.first_name, profile.middle_name, profile.last_name].filter(Boolean).join(" ")], ["Username", profile.username], ["Phone", format.phone(profile.phone_number)], ["Business", profile.organization?.business_name]].forEach(([label, value]) => {
            const row = node("div"); row.append(node("dt", label), node("dd", value || "Not set", value ? "" : "is-empty")); details.append(row);
        });
    }
    // The Buyer's standing: Strikes, and any Order closed as Unpaid that
    // keeps them from proposing (shown on Profile, and on Home too).
    function blockNotice(box, blocks) {
        box.hidden = !blocks.length;
        if (!blocks.length) { box.replaceChildren(); return; }
        const text = node("div");
        const which = blocks.map((block) => `Order #${block.order_id}${block.crop_name ? ` (${block.crop_name})` : ""}`).join(", ");
        const settle = blocks[0].next_step || "Contact Farm to Home to lift the block.";
        text.append(node("strong", "You can't propose new Orders"), node("p", `${which} ${blocks.length === 1 ? "was" : "were"} closed as Unpaid. ${settle}`));
        box.replaceChildren(window.fthLook.icon("ban"), text);
    }
    // One Strike (ticket 20): what happened, the Order, Staff's note, what to
    // do now, and its Strike Review: asked, decided, or the offer to ask.
    function strikeItem(strike) {
        const item = node("li", undefined, strike.removed ? "is-removed" : "");
        const head = node("span", undefined, "buyer-strike-head");
        head.append(node("strong", strike.reason_label));
        if (strike.removed) head.append(node("span", "Removed after review", "fth-badge tone-done"));
        item.append(head);
        const meta = node("span", undefined, "buyer-strike-meta");
        meta.append(format.date(strike.created_at));
        if (strike.order_id) {
            const link = node("a", `Order #${strike.order_id}`); link.href = `#orders/${strike.order_id}`;
            meta.append(" · ", link);
        }
        item.append(meta);
        if (strike.note) item.append(node("span", `Staff note: ${strike.note}`, "buyer-strike-note"));
        if (!strike.removed && strike.next_step) {
            const step = node("p", undefined, "buyer-strike-step");
            step.append(node("strong", "What to do now: "), strike.next_step);
            item.append(step);
        }
        if (strike.review) item.append(reviewState(strike.review));
        else if (strike.can_ask_review) item.append(reviewAsk(strike));
        return item;
    }
    // "on Nov 3, 2026", or "today" / "yesterday" as the date helper says it.
    function onDay(value) {
        const shown = format.date(value);
        return ["Today", "Tomorrow", "Yesterday"].includes(shown) ? shown.toLowerCase() : `on ${shown}`;
    }
    function reviewState(review) {
        const box = node("p", undefined, `buyer-strike-review is-${review.state}`);
        if (review.state === "asked") box.append(`Review asked ${onDay(review.asked_at)}. Farm to Home will reply here.`);
        else if (review.state === "removed") box.append(node("strong", "Removed after review."), " It no longer counts against you.", review.reply ? ` Staff wrote: ${review.reply}` : "");
        else box.append(node("strong", "Kept: "), review.reply);
        return box;
    }
    function reviewAsk(strike) {
        const wrap = node("div", undefined, "buyer-strike-ask");
        const form = node("form", undefined, "buyer-form buyer-review-form"); form.hidden = true;
        const reason = node("textarea"); reason.name = "reason"; reason.required = true; reason.maxLength = 500; reason.rows = 3;
        const label = node("label", undefined, "fth-field");
        label.append("Why was this Strike a mistake?", reason, node("span", `Ask once, until ${format.date(strike.review_until)}. Staff reply here and tell you.`, "fth-hint"));
        const open = button("This was a mistake? Ask for a review", () => { form.hidden = false; open.hidden = true; reason.focus(); }, "is-quiet", {icon: "flag"});
        const send = node("button", undefined, "fth-btn is-primary"); send.type = "submit"; send.append(node("span", "Ask for a review"));
        const actions = node("div", undefined, "fth-actions");
        actions.append(send, button("Cancel", () => { form.hidden = true; open.hidden = false; }));
        form.append(label, actions);
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const text = reason.value.trim();
            if (!text) { noteIn(form, "Tell Staff why you think this Strike was a mistake.", "danger"); return; }
            send.disabled = true;
            try {
                await post(`${API}/strikes/${strike.strike_id}/review/`, {reason: text});
                await loadStanding();
            } catch (error) { noteIn(form, errorText(error), "danger"); } finally { send.disabled = false; }
        });
        wrap.append(open, form);
        return wrap;
    }
    function renderStanding() {
        const strikes = standing ? standing.strikes : [];
        const counted = standing ? standing.count : 0;
        const count = document.getElementById("strike-count");
        count.textContent = counted ? `${counted} Strike${counted === 1 ? "" : "s"}` : "No Strikes";
        count.className = `fth-badge ${counted ? "tone-danger" : "tone-done"}`;
        const list = document.getElementById("strike-list");
        list.replaceChildren(...strikes.map(strikeItem));
        list.hidden = !strikes.length;
        const blocks = standing ? standing.unpaid_blocks : [];
        ["profile-block", "home-block"].forEach((id) => blockNotice(document.getElementById(id), blocks));
    }
    async function loadStanding() { standing = await api(`${API}/strikes/`); renderStanding(); }
    document.getElementById("edit-profile").addEventListener("click", () => {
        ["username", "first_name", "middle_name", "last_name"].forEach((name) => { profileForm.elements[name].value = profile[name] || ""; });
        profileForm.hidden = false; document.getElementById("profile-details").hidden = true; document.getElementById("edit-profile").hidden = true;
    });
    function closeProfileForm() { profileForm.hidden = true; document.getElementById("profile-details").hidden = false; document.getElementById("edit-profile").hidden = false; }
    document.getElementById("cancel-profile").addEventListener("click", closeProfileForm);
    profileForm.addEventListener("submit", async (event) => {
        event.preventDefault(); if (!profileForm.reportValidity()) return;
        const payload = Object.fromEntries(["username", "first_name", "middle_name", "last_name"].map((name) => [name, profileForm.elements[name].value.trim()]));
        try {
            profile = await api(`${API}/me/`, {method: "PATCH", body: JSON.stringify(payload)});
            renderProfile(); closeProfileForm();
        } catch (error) { profileForm.querySelector("[data-result]").textContent = error.message; }
    });
    ["signout", "signout-mobile"].forEach((id) => {
        document.getElementById(id).addEventListener("click", async () => {
            try { await portal.logout(); } catch (error) { showError(error); }
            location.href = "/users/frontend_access/businesses/login/";
        });
    });
    window.addEventListener("hashchange", () => {
        // The Buyer opening or leaving an Order only moves the selection; a
        // switch the page makes itself (after proposing) loads the list again.
        if (!keepBanner && shownView === "orders" && route().view === "orders") { orderList.select(route().orderId); return; }
        if (!keepBanner) banner.hidden = true;
        keepBanner = false;
        showView();
    });
    async function init() {
        if (!portal.hasSession()) { location.href = "/users/frontend_access/businesses/login/"; return; }
        profile = await api(`${API}/me/`);
        renderProfile(); paymentReturn(); showView();
        await loadStanding();
    }
    init().catch(showError);
})();
