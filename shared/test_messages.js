// The shared Messages screen (UI refresh ticket 07), as a portal user sees it.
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

const BUYER = {user_id: 7, name: "Ben Santos", role: "Bulk_Buyer", verified: true, is_mock: false, mock_buyer_id: null};
const MOVER = {user_id: 8, name: "Juan Bautista", role: "Mover_Manager", verified: true, is_mock: false, mock_buyer_id: null};
const conversation = (id, participant, last_message, extra = {}) => ({conversation_id: id, participant, blocked: false, blocked_by_me: false, unread_count: 0, last_message, ...extra});

function messagesPage({conversations, messages = [], look = {}, api} = {}) {
    const page = loadPage({
        scripts: ["shared/static/shared/format.js", "shared/static/shared/messages.js"],
        elements: {"[data-messages-root]": {dataset: {api: "/api/farmers", view: "list"}}},
        look,
        api: async (url, options) => {
            if (api) { const answer = await api(url, options); if (answer) return answer; }
            if (url === "/api/farmers/conversations/" && (options.method || "GET") === "GET") return {data: conversations};
            if (/messages\/\?after=/.test(url)) return {data: messages};
            return {data: {}};
        },
    });
    const root = page.query("[data-messages-root]");
    const list = root.querySelector("[data-conversations]");
    const rows = () => list.children.filter((node) => node.tagName === "BUTTON");
    return {page, root, list, rows};
}

test("each conversation row shows who, a preview of the latest message, its time and the Order it mentions", async () => {
    const {page, rows} = messagesPage({conversations: [
        conversation(1, BUYER, {body: "Is Order #12 ready for pickup?", created_at: manilaNoon(-1), from_me: false, image_count: 0}),
        conversation(2, MOVER, {body: "On my way", created_at: manilaNoon(0), from_me: true, image_count: 0}, {unread_count: 0}),
    ]});
    await page.settle();

    const [juan, ben] = rows().map((row) => page.text(row));
    assert.equal(page.within(rows()[1], /^Order #12$/).length, 1, "the Order is named on its own, not only in the preview");
    assert.equal(page.within(rows()[0], /^Order #\d+$/).length, 0);
    assert.match(ben, /Ben Santos/);
    assert.match(ben, /Buyer/);
    assert.doesNotMatch(ben, /Bulk/);
    assert.match(ben, /Is Order #12 ready for pickup\?/);
    assert.match(ben, /Yesterday/);
    assert.match(juan, /Mover/);
    assert.match(juan, /You: On my way/);
    assert.match(juan, /12:00 PM/);
});

test("the most recently active conversation comes first; one with no messages yet says so", async () => {
    const {page, rows} = messagesPage({conversations: [
        conversation(3, MOVER, null),
        conversation(2, BUYER, {body: "Older", created_at: ago(30), from_me: false, image_count: 0}),
        conversation(1, {...BUYER, user_id: 9, name: "Ana Cruz"}, {body: "Newer", created_at: ago(1), from_me: false, image_count: 0}),
    ]});
    await page.settle();

    const texts = rows().map((row) => page.text(row));
    assert.match(texts[0], /Ana Cruz/);
    assert.match(texts[1], /Ben Santos/);
    assert.match(texts[2], /No messages yet/);
});

test("a photo-only message previews as a photo", async () => {
    const {page, rows} = messagesPage({conversations: [
        conversation(1, BUYER, {body: "", created_at: ago(2), from_me: false, image_count: 2}),
    ]});
    await page.settle();
    assert.match(page.text(rows()[0]), /2 photos/);
});

test("on a phone, opening a conversation shows it on its own screen, and Back returns to the list", async () => {
    const {page, root, rows} = messagesPage({
        conversations: [conversation(1, BUYER, {body: "Hello", created_at: manilaNoon(0), from_me: false, image_count: 0})],
        messages: [{message_id: 5, sender_id: 7, body: "Hello", created_at: manilaNoon(0), images: []}],
    });
    await page.settle();
    assert.equal(root.dataset.view, "list");

    rows()[0].click();
    await page.settle();
    assert.equal(root.dataset.view, "thread");
    assert.match(page.text(root.querySelector("[data-history]")), /Ben Santos · Today, 12:00 PM.*Hello/);

    root.querySelector("[data-back]").click();
    await page.settle();
    assert.equal(root.dataset.view, "list");
});

async function openedConversation(options = {}) {
    const setup = messagesPage({conversations: [conversation(1, BUYER, {body: "Hello", created_at: ago(1), from_me: false, image_count: 0})], ...options});
    await setup.page.settle();
    setup.rows()[0].click();
    await setup.page.settle();
    return setup;
}
const sentTo = (page, pattern) => page.requests.filter((request) => request.method !== "GET" && pattern.test(request.url));

test("Block asks first in the shared dialog, naming the person, and does nothing if the user keeps the conversation", async () => {
    const asked = [];
    const {page, root} = await openedConversation({look: {confirm: async (options) => { asked.push(options); return false; }}});
    root.querySelector("[data-block]").click();
    await page.settle();

    assert.equal(asked.length, 1);
    assert.match(asked[0].title, /Block Ben Santos\?/);
    assert.equal(asked[0].tone, "danger");
    assert.equal(sentTo(page, /block\/$/).length, 0);
});

test("Block goes ahead once confirmed", async () => {
    let blocked = false;
    const state = () => conversation(1, BUYER, null, {blocked, blocked_by_me: blocked});
    const {page, root} = await openedConversation({
        look: {confirm: async () => true},
        api: async (url, options) => {
            if (/block\/$/.test(url)) { blocked = true; return {data: state()}; }
            if (url === "/api/farmers/conversations/" && blocked) return {data: [state()]};
            return null;
        },
    });
    root.querySelector("[data-block]").click();
    await page.settle();
    assert.equal(sentTo(page, /block\/$/).length, 1);
    assert.equal(root.querySelector("[data-block-label]").textContent, "Unblock");
});

test("Report opens a dialog asking why, and sends the reason to Staff", async () => {
    const {page, root} = await openedConversation();
    root.querySelector("[data-report]").click();
    const dialog = root.querySelector("[data-report-dialog]");
    assert.equal(dialog.open, true);

    const form = root.querySelector("[data-report-form]");
    form.elements.reason.value = "  ";
    await form.listeners.submit[0]({preventDefault() {}});
    assert.equal(sentTo(page, /report\/$/).length, 0, "an empty reason is not sent");
    assert.equal(dialog.open, true);

    form.elements.reason.value = "Rude messages";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    const [report] = sentTo(page, /report\/$/);
    assert.deepEqual(JSON.parse(report.body), {reason: "Rude messages"});
    assert.equal(dialog.open, false);
    assert.match(root.querySelector("[data-message-status]").textContent, /Report sent to Staff/);
});

test("messaging from an Order names that Order and starts the draft with it", async () => {
    const {page, root} = messagesPage({
        conversations: [conversation(1, BUYER, null)],
        api: async (url, options) => (url === "/api/farmers/conversations/" && options.method === "POST" ? {data: conversation(1, BUYER, null)} : null),
    });
    await page.settle();
    await page.window.messaging.start(7, {order_id: 12, crop_name: "Tomato"});
    await page.settle();

    assert.equal(root.dataset.view, "thread");
    assert.match(root.querySelector("[data-thread-detail]").textContent, /Buyer · Order #12/);
    assert.equal(root.querySelector("[data-message-form]").elements.body.value, "Order #12 (Tomato): ");
});

// Unsending a message (capstone ticket 36).
const unsentMessage = {message_id: 6, sender_id: 7, body: "", created_at: ago(1), images: [], unsent: true, unsent_at: ago(0.9), unsend_until: null};

test("an unsent message shows as Message unsent, in the conversation and in the list", async () => {
    const {page, root, rows} = await openedConversation({
        conversations: [conversation(1, BUYER, {body: "", created_at: ago(1), from_me: true, image_count: 0, unsent: true})],
        messages: [unsentMessage],
    });
    assert.match(page.text(rows()[0]), /You: Message unsent/);
    assert.match(page.text(root.querySelector("[data-history]")), /Ben Santos · .*Message unsent/);
});

test("Unsend is offered on my own messages until the limit, asks first, then the message shows as unsent", async () => {
    const soon = new Date(Date.now() + 10 * 60000).toISOString();
    const mine = {message_id: 5, sender_id: 3, body: "Wrong price", created_at: ago(0.1), images: [], unsent: false, unsent_at: null, unsend_until: soon};
    const theirs = {message_id: 4, sender_id: 7, body: "Hello", created_at: ago(0.2), images: [], unsent: false, unsent_at: null, unsend_until: soon};
    const old = {message_id: 3, sender_id: 3, body: "Too old", created_at: ago(2), images: [], unsent: false, unsent_at: null, unsend_until: ago(1.75)};
    let messages = [old, theirs, mine];
    const asked = [];
    const {page, root} = await openedConversation({
        look: {confirm: async (options) => { asked.push(options); return true; }},
        api: async (url, options) => {
            if (/messages\/5\/$/.test(url) && options.method === "DELETE") {
                messages = [old, theirs, {...mine, body: "", unsent: true, unsent_at: new Date().toISOString(), unsend_until: null}];
                return {data: messages[2]};
            }
            if (/messages\/\?after=/.test(url)) return {data: messages};
            return null;
        },
    });
    const history = root.querySelector("[data-history]");
    const offers = page.within(history, /^Unsend$/);
    assert.equal(offers.length, 1, "only my own message still within the limit");

    offers[0].click();
    await page.settle();
    assert.equal(asked.length, 1);
    assert.match(asked[0].title, /Unsend this message\?/);
    const [sent] = sentTo(page, /messages\/5\/$/);
    assert.equal(sent.method, "DELETE");
    assert.doesNotMatch(page.text(history), /Wrong price/);
    assert.match(page.text(history), /You · .*Message unsent/);
    assert.equal(page.within(history, /^Unsend$/).length, 0);
});

test("Unsend does nothing if the user keeps the message", async () => {
    const soon = new Date(Date.now() + 10 * 60000).toISOString();
    const {page, root} = await openedConversation({
        look: {confirm: async () => false},
        messages: [{message_id: 5, sender_id: 3, body: "Wrong price", created_at: ago(0.1), images: [], unsent: false, unsent_at: null, unsend_until: soon}],
    });
    page.within(root.querySelector("[data-history]"), /^Unsend$/)[0].click();
    await page.settle();
    assert.equal(sentTo(page, /messages\/5\/$/).length, 0);
});
