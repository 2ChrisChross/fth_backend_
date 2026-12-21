const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");
// What the Buyer may do with each Order is what the server sends (architecture
// ticket 01): `serverSent(case)` is the Available Actions the server gave the Buyer
// for that case (shared/test_data, written by businesses/test_order_fixtures.py).
const {actions: sentFor} = require("../shared/test_data/fixtures.js");
const serverSent = (name) => sentFor(name, "buyer");

const SCRIPTS = ["shared/static/shared/format.js", "shared/static/shared/orders_v3.js", "shared/static/shared/orders_list.js", "businesses/static/businesses/dashboard.js"];
const LISTING = {listing_id: 5, crop_name: "Tomato", farm_name: "Sunrise Farm", price_per_kg: "40.00", available_stock_kg: "100", farmer_id: 9};

async function buyerOnMarketplace({pendingProposal = false, listings = [LISTING]} = {}) {
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "marketplace",
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/listings/") return {data: listings};
            if (url === "/api/businesses/v3/orders/" && options.method === "POST") return {status: 201, data: {order_id: 42}};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    if (pendingProposal) page.storage.set("fth_buyer_pending_proposal_7", JSON.stringify({listing_id: 5}));
    await page.settle();
    return page;
}

test("a Listing card gives its Freshness, labelled an estimate, and none when there is no harvest date (capstone ticket 01)", async () => {
    const fresh = {...LISTING, freshness: {harvested_at: "2027-02-20T08:00:00+08:00", good_until: "2027-02-28", best_before: "2027-03-01", days_left: 9, level: "fresh"}};
    const page = await buyerOnMarketplace({listings: [fresh, {...LISTING, listing_id: 6, crop_name: "Okra", freshness: null}]});
    assert.equal(page.find("listings", /^Fresh · good until Feb 28, 2027$/).length, 1);
    assert.equal(page.find("listings", /^An estimate from the harvest date and the crop's shelf life, not proof of quality\.$/).length, 1);
});

test("a Preorder Listing card gives its typical season, for planning only (capstone ticket 08)", async () => {
    const season = {season_id: 1, area: "Pampanga", availability: "Usually available from January to May (Pampanga).", summary: "Tomato is usually harvested in Pampanga from January to April."};
    const page = await buyerOnMarketplace({listings: [{...LISTING, is_preorder: true, regional_season: season}, {...LISTING, listing_id: 6, crop_name: "Okra", regional_season: null}]});
    assert.equal(page.find("listings", /^Usually available from January to May \(Pampanga\)\. A typical season, not a guarantee of the harvest\.$/).length, 1);
});

const orderButton = (page) => page.find("listings", /^Order$/).find((node) => node.tagName === "BUTTON");
const ordersLoads = (page) => page.requests.filter((request) => request.url === "/api/businesses/v3/orders/" && request.method === "GET").length;

// A closable notice (code review P1): its text, and whether it has a close button.
const notices = (page, id, pattern) => page.find(id, pattern).filter((node) => node.className.split(" ").includes("fth-orders-notice"));
const closable = (page, box) => page.within(box, /^$/).some((node) => node.tagName === "BUTTON" && node.attributes && node.attributes["aria-label"] === "Close");

test("after proposing an Order the Buyer sees it was proposed, on the Orders page, next to the Orders", async () => {
    const page = await buyerOnMarketplace();
    orderButton(page).click();
    await page.settle();
    const form = page.byId("order-form");
    form.elements.quantity_kg.value = "10";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();

    const [said] = notices(page, "orders", /^Order #42 proposed\. The Farmer will accept or decline it\.$/);
    assert.ok(said, "the result shows on the Orders page");
    assert.ok(closable(page, said));
    assert.equal(page.byId("banner").textContent, "", "not in a page banner");
    assert.equal(ordersLoads(page), 1, "the Orders list is fetched once");
});

test("a pending proposal's warning shows beside its Retry button", async () => {
    const page = await buyerOnMarketplace({pendingProposal: true});
    orderButton(page).click();
    await page.settle();

    assert.equal(notices(page, "pending", /Retry the pending proposal/).length, 1);
    assert.equal(page.byId("banner").textContent, "");
    assert.equal(page.hash(), "#orders");
});

// Accepted, with the Pickup Date less than 24 hours away: withdrawing now brings a Strike.
const LATE_ORDER = {order_id: 12, status: "accepted", actions: serverSent("accepted"), fulfilment: "mover", crop_name: "Tomato", farm_name: "Sunrise Farm", quantity_kg: "20.00", total: "980.76", pickup_date: "2026-12-18", withdraw_free_until: "2026-01-01T00:00:00Z", history: [], farmer_id: 9};
const OTHER_ORDER = {order_id: 15, status: "proposed", actions: serverSent("proposed"), fulfilment: "buyer_pickup", crop_name: "Cabbage", farm_name: "Hilltop Farm", quantity_kg: "5.00", total: "250.00", history: [], farmer_id: 8};

// A Buyer whose link opens the Orders page at `hash` (a notification links
// to "orders/<order_id>").
async function buyerAt(hash, {answer = false} = {}) {
    const asked = [];
    const page = loadPage({
        scripts: SCRIPTS,
        hash,
        look: {confirm: async (options) => { asked.push(options); return answer; }},
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/orders/" && options.method !== "POST") return {data: [OTHER_ORDER, LATE_ORDER]};
            if (url.endsWith("/withdraw/")) return {data: {strike: true}};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    return {page, asked};
}
const button = (page, label) => page.find("orders", label).find((node) => node.tagName === "BUTTON");

test("a link to orders/<order_id> opens the Orders page with that Order open", async () => {
    const {page} = await buyerAt("orders/12");
    assert.equal(page.byId("orders").hidden, false);
    assert.equal(page.find("orders", /^Order #12 from Sunrise Farm$/).length, 1);
    assert.equal(page.find("orders", /^Order #15 from/).length, 0);
    // On a phone the list hides behind the open Order, with a way back.
    assert.ok(button(page, /^All orders$/));
});

test("each Order row names its Farm and its headline", async () => {
    const {page} = await buyerAt("orders");
    assert.equal(page.find("orders", /^#12 · Sunrise Farm$/).length, 1);
    assert.equal(page.find("orders", /^#15 · Hilltop Farm$/).length, 1);
    // A Farmer with no name on file is named by their Farm (ticket 19).
    assert.equal(page.find("orders", /^Waiting for Hilltop Farm$/).length, 1);
});

async function buyerWithdraws(answer) {
    const {page, asked} = await buyerAt("orders/12", {answer});
    button(page, /^Withdraw$/).click();
    await page.settle();
    return {page, asked, withdrawals: page.requests.filter((request) => request.url.endsWith("/withdraw/")).length};
}

test("Withdraw asks in a red dialog that names the Order and the Strike it brings", async () => {
    const {asked} = await buyerWithdraws(false);
    assert.equal(asked.length, 1);
    assert.match(asked[0].title, /Order #12/);
    assert.match(asked[0].message, /records a Strike against you/);
    assert.equal(asked[0].tone, "danger");
    assert.equal(asked[0].confirmLabel, "Withdraw");
});

test("the Order is withdrawn only when the Buyer confirms", async () => {
    assert.equal((await buyerWithdraws(false)).withdrawals, 0);
    assert.equal((await buyerWithdraws(true)).withdrawals, 1);
});

test("the result of withdrawing shows next to the Order's buttons, not in a page banner (code review P1)", async () => {
    const {page} = await buyerWithdraws(true);
    assert.equal(notices(page, "orders", /^Order #12 was withdrawn and a Strike was recorded\.$/).length, 1);
    assert.equal(page.byId("banner").textContent, "");
});

test("an Order action that fails says why next to the Order", async () => {
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "orders/12",
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/orders/" && options.method !== "POST") return {data: [LATE_ORDER]};
            if (url.endsWith("/withdraw/")) return {status: 400, data: {detail: "Too late to withdraw."}};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    button(page, /^Withdraw$/).click();
    await page.settle();
    assert.equal(notices(page, "orders", /^Too late to withdraw\.$/).length, 1);
    assert.equal(page.byId("banner").textContent, "");
});

test("Order buttons carry icons (code review P2)", async () => {
    const {page} = await buyerAt("orders/12");
    const withdraw = button(page, /^Withdraw$/);
    assert.ok(withdraw.children.some((node) => node.tagName === "SVG"));
});

test("Cancel or collect it is the main button when no Mover chose the delivery, and sends the Buyer's choice", async () => {
    const unchosen = {...LATE_ORDER, order_id: 20, unchosen_choice_open: true, actions: serverSent("unchosen")};
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "orders/20",
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/orders/" && options.method !== "POST") return {data: [unchosen]};
            if (url.endsWith("/unchosen-choice/")) return {data: {}};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    const main = button(page, /^Cancel or collect it$/);
    assert.ok(main.className.includes("is-primary"));
    main.click();
    await page.settle();
    assert.equal(page.byId("unchosen-dialog").open, true);
    const form = page.byId("unchosen-form");
    form.elements.choice.value = "buyer_pickup";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    const sent = page.requests.find((request) => request.url.endsWith("/orders/20/unchosen-choice/"));
    assert.deepEqual(JSON.parse(sent.body), {choice: "buyer_pickup"});
    assert.equal(notices(page, "orders", /^Order #20 is now a Buyer Pickup/).length, 1);
    assert.equal(page.byId("banner").textContent, "");
});

// Home (UI refresh ticket 08): what needs the Buyer now.
const ARRIVED = {order_id: 31, status: "arrived", actions: serverSent("arrived"), fulfilment: "mover", crop_name: "Rice", farm_name: "Valley Farm", quantity_kg: "50.00", total: "2500.00", payment_requested_at: "2026-12-17T08:00:00Z", history: [], farmer_id: 9};
const NO_MOVER = {order_id: 32, status: "accepted", actions: serverSent("unchosen"), fulfilment: "mover", crop_name: "Corn", farm_name: "Hilltop Farm", quantity_kg: "30.00", total: "900.00", pickup_date: "2026-12-18", unchosen_choice_open: true, history: [], farmer_id: 8};
const COLLECT = {order_id: 33, status: "accepted", actions: serverSent("pickup"), fulfilment: "buyer_pickup", crop_name: "Squash", farm_name: "Sunrise Farm", quantity_kg: "10.00", total: "300.00", pickup_date: "2026-12-18", history: [], farmer_id: 9};
const DONE = {order_id: 34, status: "completed", actions: serverSent("completed"), fulfilment: "mover", crop_name: "Onion", farm_name: "Sunrise Farm", quantity_kg: "5.00", total: "150.00", history: [], farmer_id: 9};

async function buyerHome(items, standing = {count: 0, strikes: [], unpaid_blocks: []}) {
    const page = loadPage({
        scripts: SCRIPTS,
        api: async (url) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7, first_name: "Ana"}};
            if (url === "/api/businesses/v3/orders/") return {data: items};
            if (url === "/api/businesses/strikes/") return {data: standing};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    return page;
}
const links = (page, id) => page.find(id, /./).filter((node) => node.tagName === "A");

test("the Buyer portal opens on Home, listing the Orders to pay, each linking to its Order", async () => {
    const page = await buyerHome([LATE_ORDER, ARRIVED, DONE]);
    const rows = links(page, "home-pay");
    assert.equal(rows.length, 1);
    assert.equal(rows[0].href, "#orders/31");
    assert.match(rows[0].textContent, /Rice · 50 kg/);
    assert.match(rows[0].textContent, /Valley Farm/);
    assert.match(rows[0].textContent, /₱2,500\.00/);
});

test("Home lists the Orders waiting on the Buyer: a choice to make, or produce to collect", async () => {
    const page = await buyerHome([NO_MOVER, COLLECT, OTHER_ORDER, DONE]);
    assert.deepEqual(links(page, "home-you").map((row) => row.href), ["#orders/32", "#orders/33"]);
    assert.equal(links(page, "home-pay").length, 0);
    assert.equal(page.byId("home-clear").hidden, true);
});

test("Home's Orders waiting on you are the ones the Orders page's \"Needs you\" filter shows (code review P9)", async () => {
    const page = await buyerHome([NO_MOVER, COLLECT, OTHER_ORDER, DONE]);
    const needsYou = [NO_MOVER, COLLECT, OTHER_ORDER, DONE].filter((order) => page.window.ordersV3.view(order, "buyer").bucket === "you").map((order) => `#orders/${order.order_id}`);
    assert.deepEqual(links(page, "home-you").map((row) => row.href), needsYou);
});

test("with nothing to do, Home says so and points to the Marketplace", async () => {
    const page = await buyerHome([OTHER_ORDER, DONE]);
    assert.equal(page.byId("home-clear").hidden, false);
    assert.equal(page.byId("home-pay-section").hidden, true);
    assert.equal(page.byId("home-you-section").hidden, true);
});

test("Message buttons on an Order name the Farmer and the Mover and start a conversation that names the Order", async () => {
    const carried = {...LATE_ORDER, farmer_name: "Ana Dela Cruz", farmer_first_name: "Ana", mover: {user_id: 55, name: "Bautista Hauling"}};
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "orders/12",
        api: async (url) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/orders/") return {data: [carried]};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    const started = [];
    page.window.messaging.start = (who, about) => { started.push([who, JSON.parse(JSON.stringify(about))]); };
    button(page, /^Message Ana$/).click();
    button(page, /^Message Bautista Hauling$/).click();
    await page.settle();
    assert.deepEqual(started, [
        [9, {order_id: 12, crop_name: "Tomato"}],
        [55, {order_id: 12, crop_name: "Tomato"}],
    ]);
});

// Marketplace (UI refresh ticket 08): cards lead with the crop and its price;
// search and filters by crop, Farm, and in stock vs Preorder.
const AREA = {barangay: "San Jose", municipality_city: "Angeles City", province: "Pampanga"};
const MARKET = [
    {...LISTING, crop_type_id: 1, title: "Fresh tomatoes", farm_area: AREA, image_url: "https://photos.example/tomato.jpg"},
    {listing_id: 6, crop_type_id: 2, crop_name: "Rice", title: "Rice", farm_name: "Valley Farm", farm_area: null, price_per_kg: "52.50", available_stock_kg: "300", farmer_id: 8},
    {listing_id: 7, crop_type_id: 1, crop_name: "Tomato", title: "Tomato (next harvest)", farm_name: "Valley Farm", farm_area: AREA, price_per_kg: "38", available_stock_kg: "0", is_preorder: true, preorder_available_kg: "80", harvesting_start: "2027-01-05", harvesting_end: "2027-01-20", farmer_id: 8},
];
// The browse filters go to the server (capstone ticket 06): this stand-in
// narrows by crop type and stock vs Preorder as the API does, and answers
// `refusals` (a query string to a 400 body) as refused filters.
async function buyerShopping({refusals = {}} = {}) {
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "marketplace",
        api: async (url) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            const [base, query = ""] = url.split("?");
            if (base === "/api/businesses/v3/produce-categories/") return {data: [{category: "fruit", category_name: "Fruit"}, {category: "herb", category_name: "Herbs"}]};
            if (base === "/api/businesses/v3/listings/") {
                if (refusals[query]) return {status: 400, data: refusals[query]};
                const params = new URLSearchParams(query);
                return {data: MARKET.filter((listing) => (!params.get("crop_type_id") || String(listing.crop_type_id) === params.get("crop_type_id"))
                    && (!params.get("kind") || (params.get("kind") === "preorder") === Boolean(listing.is_preorder)))};
            }
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    return page;
}
const cards = (page) => page.byId("listings").children.filter((node) => node.tagName === "ARTICLE");
const heading = (card) => page_text(card, "H2");
function page_text(root, tag) { const found = []; (function walk(node) { if (typeof node !== "object") return; if (node.tagName === tag) found.push(node.textContent); node.children.forEach(walk); })(root); return found; }
async function type(page, id, value, event = "input") {
    const field = page.byId(id);
    field.value = value;
    field.listeners[event].forEach((listener) => listener({}));
    await page.settle();
}

test("each Marketplace card leads with the crop, its price per kg and where the Farm is", async () => {
    const page = await buyerShopping();
    const [tomato, rice] = cards(page);
    assert.deepEqual(heading(tomato), ["Tomato"]);
    assert.equal(page.within(tomato, /^₱40\.00$/).length, 1);
    assert.equal(page.within(tomato, /^Sunrise Farm · Angeles City, Pampanga$/).length, 1);
    assert.equal(page_text(tomato, "IMG").length, 1);
    // No photo: a placeholder keeps the card's shape.
    assert.equal(page_text(rice, "IMG").length, 0);
    assert.equal(rice.children[0].className, "buyer-card-photo is-empty");
    assert.equal(page.within(rice, /^Valley Farm$/).length, 1);
});

test("a Preorder says so once, as a badge, with its harvest dates", async () => {
    const page = await buyerShopping();
    const preorder = cards(page)[2];
    const said = page.within(preorder, /Preorder/).filter((node) => !node.children.length);
    assert.deepEqual(said.map((node) => node.tagName), ["SPAN", "SPAN"], "the badge and its button's label, nowhere else");
    // The Order button carries an icon (code review P2).
    const preorderButton = page.within(preorder, /^Preorder$/).find((node) => node.tagName === "BUTTON");
    assert.ok(preorderButton.children.some((node) => node.tagName === "SVG"));
    assert.equal(page.within(preorder, /^Preorder$/).filter((node) => node.className.includes("fth-badge")).length, 1);
    assert.equal(page.within(preorder, /^Up to 80 kg · harvest Jan 5, 2027 – Jan 20, 2027$/).length, 1);
});

test("searching the Marketplace matches crop and Farm", async () => {
    const page = await buyerShopping();
    await type(page, "market-search", "valley");
    assert.deepEqual(cards(page).map((card) => heading(card)[0]), ["Rice", "Tomato"]);
    await type(page, "market-search", "TOMATO");
    assert.equal(cards(page).length, 2);
    assert.match(page.byId("market-count").textContent, /^2 of 3 Listings$/);
});

const marketAsked = (page) => page.requests.filter((request) => request.method === "GET" && request.url.split("?")[0] === "/api/businesses/v3/listings/")
    .map((request) => Object.fromEntries(new URLSearchParams(request.url.split("?")[1] || "")));
const marketForm = (page) => page.byId("market-filters");
async function changed(page, name) {
    const field = marketForm(page).elements[name];
    marketForm(page).listeners.change.forEach((listener) => listener({target: field}));
    await page.settle();
}
async function applied(page) {
    marketForm(page).listeners.submit.forEach((listener) => listener({preventDefault() {}}));
    await page.settle();
}

test("the crop, stock or Preorder and sort chosen are asked of the server at once (capstone ticket 06)", async () => {
    const page = await buyerShopping();
    assert.deepEqual(marketAsked(page), [{}]);
    const form = marketForm(page);
    assert.deepEqual(form.elements.crop_type_id.children.map((option) => [option.value, option.textContent]), [["", "All crops"], ["2", "Rice"], ["1", "Tomato"]]);
    form.elements.crop_type_id.value = "1";
    form.elements.crop_type_id.tagName = "SELECT";
    await changed(page, "crop_type_id");
    assert.deepEqual(marketAsked(page).at(-1), {crop_type_id: "1"});
    assert.deepEqual(cards(page).map((card) => heading(card)[0]), ["Tomato", "Tomato"]);
    // The other crops stay on offer while one is chosen.
    assert.deepEqual(form.elements.crop_type_id.children.map((option) => option.value), ["", "2", "1"]);
    assert.equal(form.elements.crop_type_id.value, "1");
    form.elements.kind.value = "preorder";
    form.elements.kind.tagName = "SELECT";
    form.elements.sort.value = "price";
    await changed(page, "kind");
    assert.deepEqual(marketAsked(page).at(-1), {crop_type_id: "1", kind: "preorder", sort: "price"});
    assert.equal(cards(page).length, 1);
    assert.match(page.byId("market-count").textContent, /^1 Listing matches$/);
});

test("the Category filter offers the Produce Categories Staff keep, by name (capstone ticket 25)", async () => {
    const page = await buyerShopping();
    const category = marketForm(page).elements.category;
    assert.deepEqual(category.children.map((option) => [option.value, option.textContent]), [["", "Any category"], ["fruit", "Fruit"], ["herb", "Herbs"]]);
    category.value = "herb";
    await applied(page);
    assert.deepEqual(marketAsked(page).at(-1), {category: "herb"});
});

test("the filters behind Filters apply on Apply, trimmed, and their count shows on Filters", async () => {
    const page = await buyerShopping();
    const form = marketForm(page);
    form.elements.min_kg.value = " 50 ";
    form.elements.max_price.value = "45";
    form.elements.province.value = "Pampanga";
    form.elements.freshness.checked = true;
    await applied(page);
    assert.deepEqual(marketAsked(page).at(-1), {province: "Pampanga", min_kg: "50", max_price: "45", freshness: "fresh"});
    assert.equal(page.byId("market-filters-count").textContent, "4");
    assert.equal(page.byId("market-filters-count").hidden, false);
});

test("a refused filter says which one and why, next to the filters", async () => {
    const page = await buyerShopping({refusals: {"harvest_from=2027-01-09&harvest_to=2027-01-05": {harvest_to: ["Must not be before harvest_from."]}}});
    const form = marketForm(page);
    form.elements.harvest_from.value = "2027-01-09";
    form.elements.harvest_to.value = "2027-01-05";
    await applied(page);
    assert.equal(page.byId("market-filters-result").textContent, "Harvest to: Must not be before harvest_from.");
    assert.equal(page.byId("banner").textContent, "", "not in a page banner");
});

test("Farm and search narrow the cards in the browser, and Show all Listings clears every filter", async () => {
    const page = await buyerShopping();
    assert.deepEqual(page.byId("market-farm").children.map((option) => option.value), ["", "Sunrise Farm", "Valley Farm"]);
    await type(page, "market-farm", "Sunrise Farm", "change");
    assert.equal(cards(page).length, 1);
    marketForm(page).elements.max_price.value = "10";
    await applied(page);
    await type(page, "market-search", "rice");
    assert.equal(cards(page).length, 0);
    assert.ok(page.find("listings", /^No Listings match$/).some((node) => node.tagName === "H2"));
    const clear = page.find("listings", /^Show all Listings$/).find((node) => node.tagName === "BUTTON");
    clear.click();
    await page.settle();
    assert.equal(cards(page).length, 3);
    assert.equal(page.byId("market-farm").value, "");
    assert.equal(page.byId("market-search").value, "");
    assert.equal(marketForm(page).elements.max_price.value, "");
    assert.deepEqual(marketAsked(page).at(-1), {});
    assert.equal(page.byId("market-filters-count").hidden, true);
});

// The Propose dialog's price, as a short receipt.
async function quoted(fulfilment) {
    const delivered = fulfilment !== "buyer_pickup";
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "marketplace",
        api: async (url) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/v3/listings/") return {data: [LISTING]};
            if (url.startsWith("/api/businesses/v3/listings/5/quote/")) return {data: {quantity_kg: "10.00", agreed_price_per_kg: "40.00", produce_total: "400.00", fulfilment, delivery_fee: delivered ? "1180.50" : "0.00", distance_km: delivered ? "30.00" : null, route_attribution: delivered ? "© OpenStreetMap contributors" : null, total: delivered ? "1580.50" : "400.00"}};
            return {data: url === "/api/businesses/strikes/" ? {strikes: [], unpaid_blocks: []} : []};
        },
    });
    await page.settle();
    orderButton(page).click();
    const form = page.byId("order-form");
    form.elements.quantity_kg.value = "10";
    form.elements.delivery_choice.value = fulfilment === "buyer_pickup" ? "buyer_pickup" : "delivery";
    form.listeners.input.forEach((listener) => listener({}));
    await new Promise((resolve) => setTimeout(resolve, 450));
    await page.settle();
    const rows = page.byId("order-quote").children.find((node) => node.tagName === "DL");
    return {page, rows: rows ? rows.children.map((row) => row.children.map((cell) => cell.textContent)) : []};
}

test("the Propose dialog shows produce, Delivery Fee and total as a receipt, with the map credit kept small", async () => {
    const {page, rows} = await quoted("mover");
    assert.deepEqual(rows, [
        ["Produce", "10 kg × ₱40.00", "₱400.00"],
        ["Delivery Fee", "30 km by road", "₱1,180.50"],
        ["Total", "Pay once it arrives", "₱1,580.50"],
    ]);
    assert.equal(page.find("order-quote", /^Road distance © OpenStreetMap contributors$/).filter((node) => node.tagName === "SMALL").length, 1);
});

test("a Buyer Pickup's receipt has no Delivery Fee", async () => {
    const {rows} = await quoted("buyer_pickup");
    assert.deepEqual(rows, [
        ["Produce", "10 kg × ₱40.00", "₱400.00"],
        ["Total", "Pay once you collect it", "₱400.00"],
    ]);
});

// Profile: the Buyer's standing.
test("Profile shows a clean record as no Strikes and no block", async () => {
    const page = await buyerHome([]);
    assert.equal(page.byId("strike-count").textContent, "No Strikes");
    assert.match(page.byId("strike-count").className, /tone-done/);
    assert.equal(page.byId("profile-block").hidden, true);
    assert.equal(page.byId("home-block").hidden, true);
});

test("Profile lists each Strike with its reason and Order", async () => {
    const page = await buyerHome([], {count: 2, unpaid_blocks: [], strikes: [
        {strike_id: 4, order_id: 140, reason: "late_payment", reason_label: "Did not pay within 24 hours of the Payment request", note: "", created_at: "2026-11-02T03:00:00Z"},
        {strike_id: 3, order_id: null, reason: "late_withdrawal", reason_label: "Withdrew within 24 hours of the Pickup Date", note: "", created_at: "2026-10-01T03:00:00Z"},
    ]});
    assert.equal(page.byId("strike-count").textContent, "2 Strikes");
    assert.match(page.byId("strike-count").className, /tone-danger/);
    const items = page.byId("strike-list").children;
    assert.equal(items.length, 2);
    assert.match(items[0].textContent, /Did not pay within 24 hours of the Payment request/);
    assert.match(items[0].textContent, /Nov 2, 2026/);
    const link = page.within(items[0], /^Order #140$/).find((node) => node.tagName === "A");
    assert.equal(link.href, "#orders/140");
    assert.equal(page.within(items[1], /Order #/).length, 0);
});

// UI refresh ticket 20: each Strike says what happened, what to do now, and
// offers a Strike Review once, within 30 days.
const LATE_PAY_STRIKE = {strike_id: 4, order_id: 140, reason: "late_payment", reason_label: "Did not pay within 24 hours of the Payment request", note: "Reminded twice", next_step: "Pay within 24 hours of the Payment request on your next Orders.", created_at: "2026-11-02T03:00:00Z", removed: false, review: null, can_ask_review: true, review_until: "2026-12-02T03:00:00Z"};

test("each Strike shows the Staff note and what to do now", async () => {
    const page = await buyerHome([], {count: 1, unpaid_blocks: [], strikes: [LATE_PAY_STRIKE]});
    const [item] = page.byId("strike-list").children;
    assert.match(item.textContent, /Staff note: Reminded twice/);
    assert.match(item.textContent, /What to do now: Pay within 24 hours of the Payment request on your next Orders\./);
    assert.equal(page.within(item, /^This was a mistake\? Ask for a review$/).filter((node) => node.tagName === "BUTTON").length, 1);
});

test("the Buyer asks for a review with a reason, then sees it was asked", async () => {
    let standing = {count: 1, unpaid_blocks: [], strikes: [LATE_PAY_STRIKE]};
    const page = loadPage({
        scripts: SCRIPTS,
        api: async (url, options) => {
            if (url === "/api/businesses/me/") return {data: {user_id: 7}};
            if (url === "/api/businesses/strikes/4/review/") {
                standing = {...standing, strikes: [{...LATE_PAY_STRIKE, can_ask_review: false, review: {state: "asked", reason: JSON.parse(options.body).reason, asked_at: "2026-11-03T03:00:00Z", reply: "", decided_at: null}}]};
                return {status: 201, data: standing.strikes[0]};
            }
            if (url === "/api/businesses/strikes/") return {data: standing};
            return {data: []};
        },
    });
    await page.settle();
    const [item] = page.byId("strike-list").children;
    const form = page.within(item, /./).find((node) => node.tagName === "FORM");
    assert.equal(form.hidden, true);
    page.within(item, /^This was a mistake\? Ask for a review$/).find((node) => node.tagName === "BUTTON").click();
    await page.settle();
    assert.equal(form.hidden, false);
    page.within(form, /^/).find((node) => node.tagName === "TEXTAREA").value = "  GCash was down.  ";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();

    const sent = page.requests.find((request) => request.url === "/api/businesses/strikes/4/review/");
    assert.deepEqual(JSON.parse(sent.body), {reason: "GCash was down."});
    const [after] = page.byId("strike-list").children;
    assert.match(after.textContent, /Review asked on Nov 3, 2026/);
    assert.equal(page.within(after, /Ask for a review/).length, 0);
});

test("a removed Strike no longer counts, and a kept one shows Staff's reply", async () => {
    const removed = {...LATE_PAY_STRIKE, strike_id: 5, removed: true, can_ask_review: false, review: {state: "removed", reason: "x", asked_at: "2026-11-03T03:00:00Z", reply: "", decided_at: "2026-11-04T03:00:00Z"}};
    const kept = {...LATE_PAY_STRIKE, can_ask_review: false, review: {state: "kept", reason: "x", asked_at: "2026-11-03T03:00:00Z", reply: "The request was sent on time.", decided_at: "2026-11-04T03:00:00Z"}};
    const page = await buyerHome([], {count: 1, unpaid_blocks: [], strikes: [removed, kept]});
    assert.equal(page.byId("strike-count").textContent, "1 Strike");
    const [first, second] = page.byId("strike-list").children;
    assert.match(first.textContent, /Removed after review/);
    assert.doesNotMatch(first.textContent, /What to do now/);
    assert.match(second.textContent, /Kept: The request was sent on time\./);
});

test("an Unpaid block says how to settle it", async () => {
    const page = await buyerHome([], {count: 0, strikes: [], unpaid_blocks: [{order_id: 140, crop_name: "Tomato", next_step: "Contact Farm to Home to settle it: call +63 900 000 0000."}]});
    assert.match(page.byId("profile-block").textContent, /Contact Farm to Home to settle it: call \+63 900 000 0000\./);
});

test("an Unpaid block shows on Profile and Home, naming the Order and what it stops", async () => {
    const page = await buyerHome([], {count: 1, strikes: [], unpaid_blocks: [{order_id: 140, crop_name: "Tomato"}]});
    for (const id of ["profile-block", "home-block"]) {
        const block = page.byId(id);
        assert.equal(block.hidden, false, id);
        assert.match(block.textContent, /You can't propose new Orders/);
        assert.match(block.textContent, /Order #140 \(Tomato\) was closed as Unpaid/);
        assert.match(block.textContent, /Contact Farm to Home/);
    }
});
