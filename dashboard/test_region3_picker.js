// The Region III picker when the map can't be drawn (capstone ticket 48):
// the province, town and barangay lists still fill, and the picker says the
// map failed so shared/pin_skip.js can offer registering without a pin.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "static", "dashboard", "region3_picker.js"), "utf8");
const PROVINCES = [{name: "Aurora", cities: [{name: "Baler", code: "037701", barangays: [{name: "Barangay I"}]}]}];

function node(extra = {}) {
    const listeners = {};
    return {
        dataset: {},
        textContent: "",
        value: "",
        options: [],
        classList: {names: new Set(), add(name) { this.names.add(name); }, remove(name) { this.names.delete(name); }, contains(name) { return this.names.has(name); }},
        addEventListener(type, listener) { (listeners[type] ||= []).push(listener); },
        dispatchEvent(event) { (listeners[event.type] || []).forEach((listener) => listener(event)); },
        replaceChildren(...items) { this.options = items; },
        add(item) { this.options.push(item); },
        ...extra,
    };
}

function page({tiles = true, renderer = false} = {}) {
    const fields = {
        province: node(), municipality_city: node(), barangay: node(), gps_coordinates: node(),
    };
    const parts = {"[data-map-status]": node(), "[data-pin-status]": node(), "[data-latitude]": node(), "[data-longitude]": node(), "[data-confirm-pin]": node(), ".region3-map": node()};
    const events = [];
    const picker = node({
        querySelector: (selector) => parts[selector] || null,
        closest: (selector) => (selector === "form" ? {elements: Object.fromEntries(Object.entries(fields).map(([k, v]) => [`farm_${k}`, v]))} : null),
    });
    picker.dataset.prefix = "farm_";
    picker.addEventListener("region3-map", (event) => events.push(event.detail.state));
    const root = node({querySelectorAll: () => [picker]});
    Object.assign(root.dataset, {tileUrl: "/map/0/0/0.pbf", glyphUrl: "/glyph/FONTSTACK/RANGE", locationsUrl: "/locations.json"});
    const context = {
        window: {addEventListener() {}},
        document: {getElementById: () => null, querySelector: () => root},
        location: {href: "http://test/"},
        URL, setTimeout, clearTimeout,
        Option: function Option(label, value) { this.label = label; this.value = value; },
        Event: function Event(type) { this.type = type; },
        CustomEvent: function CustomEvent(type, init = {}) { this.type = type; this.detail = init.detail; },
        fetch: async (url) => (url === "/locations.json" ? {ok: true, json: async () => ({provinces: PROVINCES})} : {ok: tiles}),
    };
    if (renderer) context.maplibregl = {};
    vm.runInNewContext(source, context);
    return {context, fields, parts, picker, events};
}

test("without a map renderer the lists still fill and the picker says the map failed", async () => {
    const {context, fields, parts, picker, events} = page();
    await context.window.region3Ready;
    assert.deepEqual(fields.province.options.map((option) => option.value), ["", "Aurora"]);
    fields.province.value = "Aurora";
    fields.province.dispatchEvent({type: "change"});
    assert.deepEqual(fields.municipality_city.options.map((option) => option.value), ["", "Baler"]);
    fields.municipality_city.value = "Baler";
    fields.municipality_city.dispatchEvent({type: "change"});
    assert.deepEqual(fields.barangay.options.map((option) => option.value), ["", "Barangay I"]);
    assert.equal(picker.dataset.map, "failed");
    assert.deepEqual(events, ["failed"]);
    assert.match(parts["[data-map-status]"].textContent, /Map renderer missing/);
    assert.ok(parts["[data-map-status]"].classList.contains("error"));
});

test("map tiles that don't answer leave the lists working too", async () => {
    const {context, fields, picker} = page({tiles: false, renderer: true});
    await context.window.region3Ready;
    assert.equal(picker.dataset.map, "failed");
    assert.deepEqual(fields.province.options.map((option) => option.value), ["", "Aurora"]);
});
