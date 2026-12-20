// The shared Ratings panel (capstone ticket 37), as a Buyer, Farmer or Mover
// Manager sees it on their Profile.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("./fake_page.js");

const ORDER = {
    order_id: 12, crop_name: "Tomato", quantity_kg: "10.00", completed_at: "2026-12-20T01:00:00Z",
    rate_by: "2026-12-27", open: true,
    people: [
        {rated: "farmer", name: "Ana Dela Cruz of Dela Cruz Farm", rating: null, can_answer: true},
        {rated: "mover", name: "Haul Co", rating: {stars: 4, no_opinion: false, comment: "On time", comment_state: "pending", revealed: false}, can_answer: true},
    ],
};

function panel({role = "buyer", toGive = [ORDER], summary, received = [], given = [], onPut, onPost} = {}) {
    const page = loadPage({
        scripts: ["shared/static/shared/format.js", "shared/static/shared/ratings.js"],
        elements: {"[data-ratings]": {dataset: {api: "/api/businesses", role}}},
        api: async (url, options) => {
            if (options.method === "PUT") return onPut(url, JSON.parse(options.body));
            if (options.method === "POST") return onPost(url, JSON.parse(options.body));
            if (url.endsWith("/to-give/")) return {data: toGive};
            if (url.includes("/given/")) return {data: {count: given.length, results: given}};
            if (url.endsWith("/summary/")) return {data: summary || {average: null, count: 1, shown_from: 3, comments: []}};
            return {data: {count: received.length, results: received}};
        },
    });
    return {page, box: page.query("[data-ratings]")};
}

test("each Order to rate lists its people, with what was already answered", async () => {
    const {page, box} = panel();
    await page.settle();
    const toGive = box.querySelector("[data-to-give]");
    assert.equal(leaves(page, toGive, /^Order #12: 10 kg of Tomato\. Rate by /).length, 1);
    assert.equal(leaves(page, toGive, /^Farmer: Ana Dela Cruz of Dela Cruz Farm$/).length, 1);
    assert.equal(leaves(page, toGive, /^Not rated yet$/).length, 1);
    assert.equal(leaves(page, toGive, /^You gave 4 stars · comment waiting for Staff · hidden until they rate you or /).length, 1);
    assert.equal(leaves(page, toGive, /^Change Rating$/).length, 1);
});

test("saving sends the stars and comment, and says the Rating stays hidden", async () => {
    let sent = null;
    const {page, box} = panel({onPut: (url, body) => { sent = {url, body}; return {status: 201, data: {revealed: false}}; }});
    await page.settle();
    const toGive = box.querySelector("[data-to-give]");
    const radio = descendantsOf(toGive).find((el) => el.name === "rating-12-farmer" && el.value === "4");
    radio.checked = true;
    leaves(page, toGive, /^Save Rating$/)[0].click();
    await page.settle();
    assert.equal(sent.url, "/api/businesses/ratings/orders/12/farmer/");
    assert.deepEqual(sent.body, {stars: 4, comment: ""});
    assert.match(box.querySelector("[data-result]").textContent, /stays hidden until they rate you/);
});

test("No opinion sends no stars, and nothing is sent until something is chosen", async () => {
    const sent = [];
    const {page, box} = panel({onPut: (url, body) => { sent.push(body); return {status: 201, data: {revealed: true}}; }});
    await page.settle();
    const toGive = box.querySelector("[data-to-give]");
    leaves(page, toGive, /^Save Rating$/)[0].click();
    await page.settle();
    assert.equal(sent.length, 0);
    assert.equal(leaves(page, toGive, /^Choose 1 to 5 stars, or No opinion\.$/).length, 1);
    descendantsOf(toGive).find((el) => el.name === "rating-12-farmer" && el.value === "none").checked = true;
    leaves(page, toGive, /^Save Rating$/)[0].click();
    await page.settle();
    assert.deepEqual(sent, [{no_opinion: true}]);
    assert.match(box.querySelector("[data-result]").textContent, /now shown/);
});

test("with nothing to rate the panel says so, and the average waits for 3 Ratings", async () => {
    const {page, box} = panel({toGive: []});
    await page.settle();
    assert.equal(box.querySelector("[data-to-give]").textContent, "Nothing to rate right now.");
    assert.equal(box.querySelector("[data-summary]").textContent, "Your average shows once you have 3 Ratings with stars (1 so far).");
});

test("a Mover sees the average and, on each Rating, the Driver and Vehicle", async () => {
    const {page, box} = panel({
        role: "mover",
        summary: {average: "4.3", count: 3, shown_from: 3, comments: []},
        received: [{rating_id: 1, order_id: 12, from: "a Buyer", stars: 2, no_opinion: false, comment: null, about: {driver: "Dan", vehicle: {name: "Isuzu Elf", plate: "TRK 321"}}}],
    });
    await page.settle();
    assert.equal(box.querySelector("[data-summary]").textContent, "Average 4.3 from 3 Ratings.");
    const list = box.querySelector("[data-received]");
    assert.equal(leaves(page, list, /^2 stars from a Buyer · Order #12$/).length, 1);
    assert.equal(leaves(page, list, /^Driver: Dan · Vehicle: Isuzu Elf TRK 321$/).length, 1);
});

// Capstone ticket 39: comment approval, "Not shown" and Rating Reviews.
const REJECTED = {
    rating_id: 7, order_id: 12, rated: "farmer", stars: 2, no_opinion: false, comment: "You idiot",
    comment_state: "rejected", comment_not_shown_reason: "abusive", comment_not_shown_reason_text: "Abusive or insulting",
    comment_not_shown_note: null, can_rewrite_comment: true, revealed: true,
};

test("a comment Staff did not show says why, and can be rewritten", async () => {
    let sent = null;
    const {page, box} = panel({toGive: [], given: [REJECTED], onPut: (url, body) => { sent = {url, body}; return {status: 200, data: {}}; }});
    await page.settle();
    const notShown = box.querySelector("[data-not-shown]");
    assert.equal(leaves(page, notShown, /^Order #12, your comment on the Farmer: Not shown\. Abusive or insulting\.$/).length, 1);
    descendantsOf(notShown).find((el) => el.tagName === "TEXTAREA").value = "Came two hours late";
    leaves(page, notShown, /^Rewrite comment$/)[0].click();
    await page.settle();
    assert.equal(sent.url, "/api/businesses/ratings/given/7/comment/");
    assert.deepEqual(sent.body, {comment: "Came two hours late"});
    assert.match(box.querySelector("[data-result]").textContent, /waits for Staff/);
});

test("an answer shows whether its comment is waiting, shown or not shown", async () => {
    const order = {...ORDER, people: [{...ORDER.people[1], rating: {...REJECTED, revealed: false}}]};
    const {page, box} = panel({toGive: [order]});
    await page.settle();
    assert.equal(leaves(page, box.querySelector("[data-to-give]"), /^You gave 2 stars · comment not shown: Abusive or insulting · hidden until/).length, 1);
});

test("the person rated asks for a Rating Review with a reason, and sees its outcome", async () => {
    let sent = null;
    const received = [
        {rating_id: 3, order_id: 12, from: "a Buyer", stars: 1, no_opinion: false, comment: null, about: null, can_ask_review: true, review: null},
        {rating_id: 4, order_id: 13, from: "a Buyer", stars: null, no_opinion: false, stars_removed: true, comment: null, about: null, can_ask_review: false,
            review: {state: "removed_stars", state_text: "Stars removed", note: "", reason: "Unfair"}},
        {rating_id: 5, order_id: 14, from: "a Mover", stars: 2, no_opinion: false, comment: null, about: null, can_ask_review: false,
            review: {state: "kept", state_text: "Kept", note: "The photos show it.", reason: "Unfair"}},
    ];
    const {page, box} = panel({toGive: [], received, onPost: (url, body) => { sent = {url, body}; return {status: 201, data: {}}; }});
    await page.settle();
    const list = box.querySelector("[data-received]");
    assert.equal(leaves(page, list, /^Stars removed after a Rating Review from a Buyer · Order #13$/).length, 1);
    assert.equal(leaves(page, list, /^Rating Review: Stars removed\.$/).length, 1);
    assert.equal(leaves(page, list, /^Rating Review: Kept\. Staff wrote: The photos show it\.$/).length, 1);
    leaves(page, list, /^Ask for a review$/)[0].click();
    await page.settle();
    assert.equal(sent, null);
    assert.equal(leaves(page, list, /^Tell Staff why this Rating is unfair\.$/).length, 1);
    descendantsOf(list).find((el) => el.tagName === "TEXTAREA").value = "I was never late";
    leaves(page, list, /^Ask for a review$/)[0].click();
    await page.settle();
    assert.equal(sent.url, "/api/businesses/ratings/received/3/review/");
    assert.deepEqual(sent.body, {reason: "I was never late"});
});

// Elements under `root` whose own text (not a child element's) matches.
function leaves(page, root, pattern) {
    return page.within(root, pattern).filter((el) => el.children.every((child) => typeof child === "string"));
}

function descendantsOf(root) {
    if (typeof root !== "object" || !root.children) return [];
    return [root, ...root.children.flatMap(descendantsOf)];
}
