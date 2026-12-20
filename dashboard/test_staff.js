// The Staff base script (UI refresh ticket 13): on a phone every table shows
// its rows as cards, each cell labelled with its column heading; a button
// with data-confirm asks in the shared dialog before its form is sent.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function load() {
    const window = {};
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "static/dashboard/staff.js"), "utf8"), {window});
    return window.fthStaff;
}

function cell(text, {tag = "td", colSpan = 1, attrs = {}} = {}) {
    const attributes = {...attrs};
    return {
        tagName: tag.toUpperCase(),
        colSpan,
        textContent: text,
        hasAttribute: (name) => name in attributes,
        getAttribute: (name) => (name in attributes ? attributes[name] : null),
        setAttribute(name, value) { attributes[name] = String(value); },
        attributes,
    };
}

function table(headings, rows) {
    return {
        tHead: headings && {rows: [{cells: headings.map((text) => cell(text, {tag: "th"}))}]},
        tBodies: [{rows: rows.map((cells) => ({cells}))}],
    };
}

const label = (c) => c.attributes["data-label"];

test("each cell is labelled with the heading of its column", () => {
    const staff = load();
    const row = [cell("#12"), cell("Juan"), cell("₱1,000.00")];
    staff.labelCells(table(["Order", "Buyer", "Amount"], [row]));
    assert.deepEqual(row.map(label), ["Order", "Buyer", "Amount"]);
});

test("a cell that spans columns takes the heading of the first one", () => {
    const staff = load();
    const row = [cell("#12", {colSpan: 2}), cell("Paid")];
    staff.labelCells(table(["Order", "Buyer", "Status"], [row]));
    assert.deepEqual(row.map(label), ["Order", "Status"]);
});

test("an empty-list row across the whole table and a heading cell get no label", () => {
    const staff = load();
    const empty = [cell("None.", {colSpan: 3})];
    const keyed = [cell("Status", {tag: "th"}), cell("Accepted")];
    staff.labelCells(table(["Order", "Buyer", "Status"], [empty]));
    staff.labelCells(table(null, [keyed]));
    assert.equal(label(empty[0]), undefined);
    assert.deepEqual(keyed.map(label), [undefined, undefined]);
});

test("a label the page set itself is kept, and an icon-only heading gives none", () => {
    const staff = load();
    const row = [cell("x", {attrs: {"data-label": "Mine"}}), cell("Save")];
    staff.labelCells(table(["Order", "  "], [row]));
    assert.deepEqual(row.map(label), ["Mine", ""]);
});

function form() {
    const listeners = {};
    return {
        listeners,
        sent: [],
        addEventListener(type, listener) { listeners[type] = listener; },
        requestSubmit(submitter) { this.sent.push(submitter); },
    };
}

function button(data) {
    return {dataset: data, textContent: " Cancel order "};
}

async function submit(target, submitter) {
    let prevented = false;
    await target.listeners.submit({submitter, preventDefault() { prevented = true; }});
    return prevented;
}

test("a data-confirm button asks first and sends the form only on yes", async () => {
    const staff = load();
    const asked = [];
    let answer = false;
    const look = {confirm: async (options) => { asked.push({...options}); return answer; }};
    const target = form();
    staff.wireConfirm(target, look);
    const cancel = button({confirm: "Cancel Order #12?", confirmMessage: "No money moves."});

    assert.equal(await submit(target, cancel), true);
    assert.deepEqual(asked, [{title: "Cancel Order #12?", message: "No money moves.", confirmLabel: "Cancel order", cancelLabel: "Go back", tone: "danger"}]);
    assert.deepEqual(target.sent, []);

    answer = true;
    await submit(target, cancel);
    assert.deepEqual(target.sent, [cancel]);
    // The form is then sent for real, without asking again.
    assert.equal(await submit(target, cancel), false);
    assert.equal(asked.length, 2);
});

test("a primary confirm uses its own label and tone; other buttons are not asked", async () => {
    const staff = load();
    const asked = [];
    const target = form();
    staff.wireConfirm(target, {confirm: async (options) => { asked.push(options); return true; }});
    assert.equal(await submit(target, button({})), false);
    await submit(target, button({confirm: "Approve the new number?", confirmLabel: "Approve", confirmTone: "primary"}));
    assert.equal(asked.length, 1);
    assert.equal(asked[0].confirmLabel, "Approve");
    assert.equal(asked[0].tone, "primary");
});

// The "Mail this Verification Code" message holds the letter's download
// button. In a row beside the text it squeezed the text to one word a line
// on a 360px phone; the button has its own line (capstone ticket 49).
test("the issued code's letter button sits on its own line under the message", () => {
    const css = fs.readFileSync(path.join(__dirname, "static/dashboard/accounts.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    const rule = (selector) => {
        const found = [];
        for (const match of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
            if (match[1].split(",").map((s) => s.trim()).includes(selector)) found.push(...match[2].split(";").map((d) => d.trim()).filter(Boolean));
        }
        return found;
    };
    assert.ok(rule(".fth-staff .staff-code").includes("grid-template-columns: auto minmax(0, 1fr)"), "an icon column and a text column");
    const letter = rule(".fth-staff .staff-code .staff-issued-letter");
    assert.ok(letter.includes("grid-column: 2"), "the letter goes under the text, not beside it");
    assert.ok(letter.includes("justify-self: start"), "at its own width");
});
