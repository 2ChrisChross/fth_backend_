// Registering without a map pin (capstone ticket 48): when the skip is
// offered, what an address sends, and the page's skip panel.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "static", "shared", "pin_skip.js"), "utf8");

// A picker with its skip panel, link and status, as _pin.html draws it.
function fakePicker(state) {
    const listeners = {};
    const made = {};
    const part = (name) => (made[name] ||= {
        hidden: name === "[data-pin-skip]",
        textContent: "",
        attributes: {},
        listeners: {},
        setAttribute(key, value) { this.attributes[key] = String(value); },
        addEventListener(type, listener) { (this.listeners[type] ||= []).push(listener); },
        click() { (this.listeners.click || []).forEach((listener) => listener({})); },
    });
    return {
        dataset: state ? {map: state} : {},
        made,
        addEventListener(type, listener) { (listeners[type] ||= []).push(listener); },
        fire(type) { (listeners[type] || []).forEach((listener) => listener({type})); },
        querySelector: part,
    };
}

function load(pickers = []) {
    const timers = [];
    const context = {
        window: {},
        document: {
            readyState: "complete",
            querySelectorAll: (selector) => (selector === ".region3-picker" ? pickers : []),
            addEventListener() {},
        },
        setTimeout: (callback, ms) => timers.push({callback, ms}),
    };
    vm.runInNewContext(source, context);
    return {skip: context.window.fthPinSkip, timers};
}

const plain = (value) => JSON.parse(JSON.stringify(value));

test("the skip is offered when the map fails, or has not loaded in 10 seconds", () => {
    const {skip} = load();
    assert.equal(skip.WAIT_MS, 10000);
    assert.equal(skip.shouldOffer("failed", 0), true);
    assert.equal(skip.shouldOffer("loading", 9999), false);
    assert.equal(skip.shouldOffer("loading", 10000), true);
    assert.equal(skip.shouldOffer("loaded", 60000), false);
});

test("an address sends its pin, or no_pin only when the box is ticked", () => {
    const {skip} = load();
    assert.deepEqual(plain(skip.pinFields("15.7599900, 121.5608700", false)), {gps_coordinates: "15.7599900, 121.5608700", no_pin: false});
    // A confirmed pin wins over a ticked box: it is never thrown away.
    assert.deepEqual(plain(skip.pinFields("15.7599900, 121.5608700", true)), {gps_coordinates: "15.7599900, 121.5608700", no_pin: false});
    assert.deepEqual(plain(skip.pinFields("", true)), {gps_coordinates: "", no_pin: true});
    assert.deepEqual(plain(skip.pinFields("  ", false)), {gps_coordinates: "", no_pin: false});
});

test("skipped() reads the address's own box", () => {
    const {skip} = load();
    const form = {elements: {farm_no_pin: {checked: true}, personal_no_pin: {checked: false}}};
    assert.equal(skip.skipped(form, "farm_"), true);
    assert.equal(skip.skipped(form, "personal_"), false);
    assert.equal(skip.skipped(form, "business_"), false);
});

test("a map that errors shows the skip panel and says why", () => {
    const picker = fakePicker();
    load([picker]);
    assert.equal(picker.made["[data-pin-skip]"].hidden, true);
    picker.dataset.map = "failed";
    picker.fire("region3-map");
    assert.equal(picker.made["[data-pin-skip]"].hidden, false);
    assert.match(picker.made["[data-pin-skip-reason]"].textContent, /map could not load/);
});

test("a map still loading after 10 seconds shows the panel; a loaded one does not", () => {
    const slow = fakePicker();
    const fine = fakePicker();
    const {timers} = load([slow, fine]);
    assert.deepEqual(timers.map((timer) => timer.ms), [10000, 10000]);
    fine.dataset.map = "loaded";
    timers.forEach((timer) => timer.callback());
    assert.equal(slow.made["[data-pin-skip]"].hidden, false);
    assert.match(slow.made["[data-pin-skip-reason]"].textContent, /taking long/);
    assert.equal(fine.made["[data-pin-skip]"].hidden, true);
});

test("a map that failed before the script ran shows the panel at once", () => {
    const picker = fakePicker("failed");
    load([picker]);
    assert.equal(picker.made["[data-pin-skip]"].hidden, false);
});

test("\"Can't use the map?\" opens the panel at any time", () => {
    const picker = fakePicker("loaded");
    load([picker]);
    const link = picker.made["[data-pin-skip-open]"];
    link.click();
    assert.equal(picker.made["[data-pin-skip]"].hidden, false);
    assert.equal(link.attributes["aria-expanded"], "true");
    assert.equal(picker.made["[data-pin-skip-reason]"].textContent, "");
});
