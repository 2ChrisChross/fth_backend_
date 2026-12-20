// The rating screen (capstone ticket 40): when a Buyer, Farmer or Mover
// Manager opens their portal with Ratings Due, it comes first.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("./fake_page.js");

const ORDER = {
    order_id: 12, crop_name: "Tomato", quantity_kg: "10.00", completed_at: "2026-12-20T01:00:00Z",
    rate_by: "2026-12-27", due_since: "2026-12-23", open: true,
    people: [
        {rated: "farmer", name: "Ana Dela Cruz of Dela Cruz Farm", rating: null, can_answer: true},
        {rated: "mover", name: "Haul Co", rating: null, can_answer: true},
    ],
};
const OLDER = {...ORDER, order_id: 9, people: [{rated: "farmer", name: "Ben Farm", rating: null, can_answer: true}]};
// Capstone ticket 47: plain words that say a skip is final, no guilt.
const FINAL_ONE = "A skip is final. You can't rate Order #12 later.";
const FINAL_ALL = "A skip is final. You can't rate these 2 Orders later.";

function screen({due = [ORDER, OLDER], onPost, onPut, storage} = {}) {
    let current = due;
    const page = loadPage({
        scripts: ["shared/static/shared/format.js", "shared/static/shared/ratings_due.js"],
        elements: {"[data-ratings-due]": {dataset: {api: "/api/businesses"}}},
        api: async (url, options) => {
            if (options.method === "PUT") return onPut(url, JSON.parse(options.body));
            if (options.method === "POST") {
                const answer = onPost(url);
                current = answer.data.due.orders;
                return answer;
            }
            return {data: {count: current.length, orders: current}};
        },
    });
    if (storage) Object.entries(storage).forEach(([key, value]) => page.storage.set(key, value));
    return {page, dialog: page.query("[data-ratings-due]")};
}

test("with Ratings Due the screen opens first and lists each Order and person", async () => {
    const {page, dialog} = screen();
    await page.settle();
    assert.equal(dialog.open, true);
    const list = dialog.querySelector("[data-due-list]");
    assert.equal(leaves(page, list, /^Order #12: 10 kg of Tomato\. Rate by /).length, 1);
    assert.equal(leaves(page, list, /^Order #9: /).length, 1);
    assert.equal(leaves(page, list, /^Mover: Haul Co$/).length, 1);
    assert.equal(leaves(page, list, /^Skip this Order$/).length, 2);
    assert.equal(leaves(page, dialog.querySelector("[data-skip-all]"), /^Skip all 2 Orders$/).length, 1);
});

test("with nothing due the screen stays closed", async () => {
    const {page, dialog} = screen({due: []});
    await page.settle();
    assert.equal(dialog.open, false);
});

test("saving an Order sends each chosen answer", async () => {
    const sent = [];
    const {page, dialog} = screen({onPut: (url, body) => { sent.push({url, body}); return {status: 201, data: {}}; }});
    await page.settle();
    const list = dialog.querySelector("[data-due-list]");
    radio(list, "due-12-farmer", "5").checked = true;
    radio(list, "due-12-mover", "none").checked = true;
    leaves(page, list, /^Save Ratings$/)[0].click();
    await page.settle();
    assert.deepEqual(sent, [
        {url: "/api/businesses/ratings/orders/12/farmer/", body: {stars: 5, comment: ""}},
        {url: "/api/businesses/ratings/orders/12/mover/", body: {no_opinion: true}},
    ]);
});

test("Skip this Order asks first in neutral words, and Rate now keeps the Order", async () => {
    const posted = [];
    const {page, dialog} = screen({onPost: (url) => { posted.push(url); return {data: {skipped: [12], due: {count: 1, orders: [OLDER]}}}; }});
    await page.settle();
    leaves(page, dialog.querySelector("[data-due-list]"), /^Skip this Order$/)[0].click();
    await page.settle();
    assert.equal(leaves(page, page.body, /^Skip Order #12\?$/).length, 1);
    assert.equal(leaves(page, page.body, new RegExp(`^${escape(FINAL_ONE)}$`)).length, 1);
    assert.equal(leaves(page, page.body, /appreciate|really|anyway/i).length, 0);
    // Both answers carry the same weight (FTC "false hierarchy").
    const [rateNow] = leaves(page, page.body, /^Rate now$/);
    const skip = leaves(page, page.body, /^Skip$/).at(-1);
    assert.equal(rateNow.className, skip.className);
    assert.doesNotMatch(rateNow.className, /is-primary|is-danger/);
    rateNow.click();
    await page.settle();
    assert.deepEqual(posted, []);

    leaves(page, dialog.querySelector("[data-due-list]"), /^Skip this Order$/)[0].click();
    await page.settle();
    leaves(page, page.body, /^Skip$/).at(-1).click();
    await page.settle();
    assert.deepEqual(posted, ["/api/businesses/ratings/due/orders/12/skip/"]);
    assert.equal(leaves(page, dialog.querySelector("[data-due-list]"), /^Order #12: /).length, 0);
    assert.equal(dialog.open, true);
});

test("Skip all says how many Orders it skips, then the screen closes", async () => {
    const posted = [];
    const {page, dialog} = screen({onPost: (url) => { posted.push(url); return {data: {skipped: [12, 9], due: {count: 0, orders: []}}}; }});
    await page.settle();
    dialog.querySelector("[data-skip-all]").click();
    await page.settle();
    assert.equal(leaves(page, page.body, /^Skip all 2 Orders\?$/).length, 1);
    assert.equal(leaves(page, page.body, new RegExp(`^${escape(FINAL_ALL)}$`)).length, 1);
    leaves(page, page.body, /^Skip$/).at(-1).click();
    await page.settle();
    assert.deepEqual(posted, ["/api/businesses/ratings/due/skip-all/"]);
    assert.equal(dialog.open, false);
});

test("Later closes the screen, and it stays closed for the same Orders", async () => {
    const first = screen();
    await first.page.settle();
    first.dialog.querySelector("[data-later]").click();
    assert.equal(first.dialog.open, false);
    const saved = Object.fromEntries(first.page.storage);
    const again = screen({storage: saved});
    await again.page.settle();
    assert.equal(again.dialog.open, false);
    // A newly due Order opens it again.
    const more = screen({storage: saved, due: [{...ORDER, order_id: 15}, ORDER, OLDER]});
    await more.page.settle();
    assert.equal(more.dialog.open, true);
});

function escape(text) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Elements under `root` whose own text (not a child element's) matches.
function leaves(page, root, pattern) {
    return page.within(root, pattern).filter((el) => el.children.every((child) => typeof child === "string"));
}

function radio(root, name, value) {
    return descendantsOf(root).find((el) => el.name === name && el.value === value);
}

function descendantsOf(root) {
    if (typeof root !== "object" || !root.children) return [];
    return [root, ...root.children.flatMap(descendantsOf)];
}
