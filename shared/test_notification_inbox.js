// The shared Notifications screen (UI refresh ticket 07), as a portal user sees it.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("./fake_page.js");

const HOUR = 3600 * 1000;
const ago = (hours) => new Date(Date.now() - hours * HOUR).toISOString();
// Noon in the Philippines, `days` from today there (minus `minutes`): its day
// is certain whatever time the test runs.
function manilaNoon(days = 0, minutes = 0) {
    const today = new Date().toLocaleDateString("en-CA", {timeZone: "Asia/Manila"});
    return new Date(Date.parse(`${today}T12:00:00+08:00`) + days * 24 * HOUR - minutes * 60000).toISOString();
}
const ROUTES = {order: "orders/{order_id}", delivery: "orders/{order_id}", message: "messages", payout_number: "profile"};

const note = (id, fields = {}) => ({notification_id: id, kind: "order.accepted", title: `Order #${id} accepted`, body: "", data: {order_id: id, version: 3}, created_at: ago(1), read_at: null, ...fields});

function inbox(items, {routes = ROUTES, look} = {}) {
    const page = loadPage({
        look,
        scripts: ["shared/static/shared/format.js", "shared/static/shared/notifications.js"],
        hash: "notifications",
        elements: {"[data-notifications-root]": {dataset: {api: "/api/farmers", routes: JSON.stringify(routes)}}},
        api: async (url) => {
            if (url.startsWith("/api/farmers/notifications/?")) {
                const shown = /unread=1/.test(url) ? items.filter((item) => !item.read_at) : items;
                return {data: {count: shown.length, next: null, results: shown}};
            }
            if (url.endsWith("unread-count/")) return {data: {unread: items.filter((item) => !item.read_at).length}};
            return {data: {}};
        },
    });
    const root = page.query("[data-notifications-root]");
    const list = root.querySelector("[data-notification-list]");
    const entries = () => page.within(list, /./).filter((node) => node.tagName === "LI");
    const buttonOf = (entry) => entry.children.find((node) => node.tagName === "BUTTON");
    return {page, root, list, entries, buttonOf};
}

test("tapping an Order notification opens that Order and marks it read", async () => {
    const {page, entries, buttonOf} = inbox([note(12)]);
    await page.settle();

    await buttonOf(entries()[0]).click();
    await page.settle();
    assert.equal(page.hash(), "#orders/12");
    assert.ok(page.requests.some((request) => request.method === "POST" && request.url === "/api/farmers/notifications/12/read/"));
});

test("a portal that can't open one Order yet still lands on its Orders view", async () => {
    const {page, entries, buttonOf} = inbox([note(12)], {routes: {order: "orders"}});
    await page.settle();
    buttonOf(entries()[0]).click();
    await page.settle();
    assert.equal(page.hash(), "#orders");
});

test("an Order notification without an Order number lands on the Orders view", async () => {
    const {page, entries, buttonOf} = inbox([note(3, {kind: "order.placed", data: {}})]);
    await page.settle();
    buttonOf(entries()[0]).click();
    await page.settle();
    assert.equal(page.hash(), "#orders");
});

test("unread notifications are marked New; read ones are not, and tapping one clears it", async () => {
    const {page, entries, buttonOf} = inbox([note(1), note(2, {read_at: ago(1)})]);
    await page.settle();
    const [unread, read] = entries();
    assert.ok(unread.classList.contains("is-unread"));
    assert.equal(page.within(unread, /^New$/).length, 1);
    assert.ok(!read.classList.contains("is-unread"));
    assert.equal(page.within(read, /^New$/).length, 0);

    buttonOf(unread).click();
    await page.settle();
    assert.ok(!unread.classList.contains("is-unread"));
    assert.equal(page.within(unread, /^New$/).length, 0);
});

test("notifications are grouped by day, newest first, each showing its time", async () => {
    const {page, list} = inbox([note(1, {created_at: manilaNoon(0)}), note(2, {created_at: manilaNoon(0, 10)}), note(3, {created_at: manilaNoon(-1)})]);
    await page.settle();
    const headings = page.within(list, /./).filter((node) => node.tagName === "H3").map((node) => node.textContent);
    assert.deepEqual(headings, ["Today", "Yesterday"]);
    const [today] = list.children;
    assert.equal(page.within(today, /./).filter((node) => node.tagName === "LI").length, 2);
    assert.match(page.text(today), /12:00 PM/);
});

test("amounts, weights and dates in a notification read the same as everywhere else", async () => {
    const tomorrow = new Date(Date.now() + 24 * HOUR).toLocaleDateString("en-CA", {timeZone: "Asia/Manila"});
    const {page, list} = inbox([note(1, {
        title: "New order proposal: 20.00 kg of Tomato",
        body: `The Farmer accepted your order of 1200.50 kg of Tomato; pickup on ${tomorrow}. You pay ₱16554.20 once it has arrived. Pickup Date: 2027-03-04.`,
    })]);
    await page.settle();
    const shown = page.text(list);
    assert.match(shown, /New order proposal: 20 kg of Tomato/);
    assert.match(shown, /1,200.5 kg of Tomato; pickup tomorrow\. You pay ₱16,554\.20 once/);
    assert.match(shown, /Pickup Date: Mar 4, 2027\./);
});

test("Unread shows only what hasn't been seen, and All brings the rest back", async () => {
    const {page, root, entries} = inbox([note(1), note(2, {read_at: ago(1)})]);
    await page.settle();
    assert.equal(entries().length, 2);

    const unreadOnly = root.querySelector('[data-show="unread"]');
    const all = root.querySelector('[data-show="all"]');
    unreadOnly.click();
    await page.settle();
    assert.equal(entries().length, 1);
    assert.equal(unreadOnly.getAttribute("aria-pressed"), "true");
    assert.equal(all.getAttribute("aria-pressed"), "false");
    assert.ok(page.requests.some((request) => /notifications\/\?unread=1&/.test(request.url)));

    all.click();
    await page.settle();
    assert.equal(entries().length, 2);
});

test("with nothing unread, the Unread view says so", async () => {
    const {page, root} = inbox([note(2, {read_at: ago(1)})]);
    await page.settle();
    root.querySelector('[data-show="unread"]').click();
    await page.settle();
    assert.match(root.querySelector("[data-notification-status]").textContent, /You're all caught up/);
});

// UI refresh ticket 19: an Order notification shows what the Order is about
// now, from the Order the server attaches for the reader.
test("an Order notification shows the Order's stage now, its money, Pickup Date, Farm, place and travel", async () => {
    const today = new Date().toLocaleDateString("en-CA", {timeZone: "Asia/Manila"});
    const order = {
        order_id: 12, status: "arrived", fulfilment: "mover", crop_name: "Tomato", quantity_kg: "20.00",
        agreed_price_per_kg: "49.00", produce_total: "980.00", delivery_fee: "229.00", total: "1209.00",
        pickup_date: today, payment_requested_at: ago(2), pay_by: ago(-22), has_arrival_photo: true, history: [],
        farm_name: "Dela Cruz Farm", farm_area: {municipality_city: "Arayat", province: "Pampanga"},
        farmer_name: "Ana Dela Cruz", farmer_first_name: "Ana", mover: {name: "Bautista Hauling", user_id: 30}, farmer_id: 9,
        // What the Buyer may do, as the server sends it (architecture ticket 01).
        actions: require("./test_data/fixtures.js").actions("arrived", "buyer"),
    };
    const items = [
        note(1, {title: "Ana Dela Cruz of Dela Cruz Farm accepted your order of 20.00 kg of Tomato", order}),
        note(2, {kind: "account.verified", title: "Your account is verified", data: {}, order: null}),
    ];
    const page = loadPage({
        scripts: ["shared/static/shared/format.js", "shared/static/shared/orders_v3.js", "shared/static/shared/notifications.js"],
        hash: "notifications",
        elements: {"[data-notifications-root]": {dataset: {api: "/api/businesses", portal: "buyer", routes: JSON.stringify(ROUTES)}}},
        api: async (url) => {
            if (url.startsWith("/api/businesses/notifications/?")) return {data: {count: items.length, next: null, results: items}};
            if (url.endsWith("unread-count/")) return {data: {unread: 2}};
            return {data: {}};
        },
    });
    await page.settle();
    const list = page.query("[data-notifications-root]").querySelector("[data-notification-list]");
    const entries = page.within(list, /./).filter((node) => node.tagName === "LI");
    const [accepted, verified] = entries;
    // The stage is the Order's now (it has since arrived), not "accepted".
    assert.equal(page.within(accepted, /^Ready to pay$/).length, 1);
    const lines = page.within(accepted, /./).filter((node) => node.className === "fth-note-text").map((node) => node.textContent);
    assert.deepEqual(lines, ["Total ₱1,209.00 · Pickup today · ₱49.00/kg", "Dela Cruz Farm · Arayat, Pampanga · Bautista Hauling delivers"]);
    assert.equal(page.within(verified, /Pickup|Total/).length, 0);
    // Ticket 18: on a phone an Order notification's text is cut to two lines,
    // since its details say the rest; any other keeps its whole text.
    assert.ok(accepted.classList.contains("has-order"));
    assert.ok(!verified.classList.contains("has-order"));
});

// Ticket 18: a Strike Review's outcome has its own icon, not the default bell.
test("each kind of notification has a fitting icon; a Strike Review's outcome shows a flag", async () => {
    const named = {icon: (name) => `icon:${name}`};
    const {page, entries, buttonOf} = inbox([
        note(1, {kind: "strike.reviewed", title: "Your Strike was removed", data: {}}),
        note(2, {kind: "order.accepted"}),
        note(3, {kind: "something.new", data: {}}),
    ], {look: named});
    await page.settle();
    const icons = entries().map((entry) => buttonOf(entry).children[0].textContent);
    assert.deepEqual(icons, ["icon:flag", "icon:package", "icon:bell"]);
});
