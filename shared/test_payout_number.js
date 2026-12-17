// The shared Payout number panel (UI refresh ticket 07), as a Farmer or Mover
// Manager sees it on their Profile.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("./fake_page.js");

function panel(answers) {
    const page = loadPage({
        scripts: ["shared/static/shared/format.js", "shared/static/shared/payout_number.js"],
        elements: {"[data-payout-number]": {dataset: {api: "/api/movers"}}},
        api: async (url, options) => answers(options.method || "GET", options.body ? JSON.parse(options.body) : null),
    });
    const box = page.query("[data-payout-number]");
    return {page, box, form: box.querySelector("[data-payout-form]"), change: box.querySelector("[data-change]")};
}

test("the current number shows formatted, and the change form stays closed until asked for", async () => {
    const {page, box, form, change} = panel(() => ({data: {gcash_number: "+639170000202", pending_change: null}}));
    await page.settle();

    assert.equal(box.querySelector("[data-current]").textContent, "0917 000 0202");
    assert.equal(form.hidden, true);
    assert.equal(page.text(change), "Change");

    change.click();
    assert.equal(form.hidden, false);
    assert.equal(change.hidden, true);
    box.querySelector("[data-cancel]").click();
    assert.equal(form.hidden, true);
    assert.equal(change.hidden, false);
});

test("with no number yet, the panel says so and offers to add one", async () => {
    const {page, box, change} = panel(() => ({data: {gcash_number: null, pending_change: null}}));
    await page.settle();
    assert.equal(box.querySelector("[data-current]").textContent, "Not set yet");
    assert.equal(page.text(change), "Add number");
});

test("a change waiting for Staff shows the new number", async () => {
    const {page, box} = panel(() => ({data: {gcash_number: "+639170000202", pending_change: {gcash_number: "+639181112222", requested_at: "2026-12-17T02:00:00Z"}}}));
    await page.settle();
    const pending = box.querySelector("[data-pending]");
    assert.equal(pending.hidden, false);
    assert.match(pending.textContent, /0918 111 2222 is waiting for Staff/);
});

test("saving a change closes the form and says what happens next", async () => {
    let saved = null;
    const {page, box, form, change} = panel((method, body) => {
        if (method === "PUT") {
            saved = body;
            return {data: {gcash_number: "+639170000202", pending_change: {gcash_number: "+639181112222"}, outcome: "requested", detail: "Staff will check the new number."}};
        }
        return {data: {gcash_number: "+639170000202", pending_change: null}};
    });
    await page.settle();
    change.click();
    form.elements.gcash_number.value = " 0918 111 2222 ";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();

    assert.deepEqual(saved, {gcash_number: "0918 111 2222"});
    assert.equal(form.hidden, true);
    assert.match(box.querySelector("[data-result]").textContent, /Staff will check the new number/);
});

test("a refused number keeps the form open with the reason next to it", async () => {
    const {page, box, form, change} = panel((method) => (method === "PUT"
        ? {status: 400, data: {detail: "Enter a GCash mobile number, such as 0917 123 4567."}}
        : {data: {gcash_number: null, pending_change: null}}));
    await page.settle();
    change.click();
    form.elements.gcash_number.value = "12";
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.equal(form.hidden, false);
    assert.match(form.querySelector("[data-error]").textContent, /Enter a GCash mobile number/);
});
