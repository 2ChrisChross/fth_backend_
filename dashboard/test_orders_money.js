// The Staff Orders and Money pages (UI refresh ticket 14): the Rate Card's
// forms say what an example Order would cost before Staff confirm a change,
// and dates read like every other portal's ("Today, 2:30 PM").
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function load(...files) {
    const window = {};
    const context = vm.createContext({window, Intl, Date, Number, Math});
    for (const file of files) vm.runInContext(fs.readFileSync(path.join(__dirname, file), "utf8"), context);
    return window;
}

const FORMAT = "../shared/static/shared/format.js";

function bandForm({weight = "", base = "", perKm = "", isNew = false}) {
    const fields = {"[data-weight]": {value: weight}, "[data-base]": {value: base}, "[data-per-km]": {value: perKm}};
    const note = {textContent: ""};
    const button = {dataset: {confirm: isNew ? "Add a band?" : "Save the band up to 20 kg?", confirmMessage: ""}};
    return {
        dataset: {exampleKm: "10"},
        hasAttribute: (name) => name === "data-new" && isNew,
        querySelector(selector) {
            if (selector === "[data-example]") return note;
            if (selector === "button[data-confirm]") return button;
            return fields[selector];
        },
        fields, note, button,
    };
}

test("editing a band shows what a 10 km Order would cost, in the confirmation too", () => {
    const window = load(FORMAT, "static/dashboard/rate_card.js");
    const form = bandForm({weight: "20", base: "55", perKm: "6"});
    window.fthRateCard.update(form, window.fthFormat);
    assert.equal(form.note.textContent, "A 10 km Order costs ₱115.00.");
    assert.match(form.button.dataset.confirmMessage, /^A 10 km Order would cost ₱115\.00\./);
    assert.equal(form.button.dataset.confirm, "Save the band up to 20 kg?");
});

test("a new band is named by its weight once Staff type it", () => {
    const window = load(FORMAT, "static/dashboard/rate_card.js");
    const form = bandForm({weight: "8000", base: "2500", perKm: "45", isNew: true});
    window.fthRateCard.update(form, window.fthFormat);
    assert.equal(form.button.dataset.confirm, "Add a band up to 8,000 kg?");
    assert.match(form.button.dataset.confirmMessage, /₱2,950\.00/);
});

test("an unfinished band asks for its fees instead of showing a fee", () => {
    const window = load(FORMAT, "static/dashboard/rate_card.js");
    const form = bandForm({weight: "8000", base: "2500", isNew: true});
    window.fthRateCard.update(form, window.fthFormat);
    assert.match(form.note.textContent, /^Fill in the band/);
    assert.doesNotMatch(form.button.dataset.confirmMessage, /₱/);
});

test("server dates are rewritten as Today, a weekday or a full date", () => {
    const window = load(FORMAT, "static/dashboard/when.js");
    const now = Date.parse("2026-12-18T04:00:00Z"); // Fri, Dec 18, 12:00 PM in Manila
    const element = (iso, kind) => ({
        dataset: {format: kind},
        textContent: "Dec 18, 2026, 2:30 PM",
        title: "",
        getAttribute: () => iso,
    });
    const today = element("2026-12-18T06:30:00+00:00", "dateTime");
    const day = element("2026-12-16", "date");
    window.fthStaffWhen.relabel({querySelectorAll: () => [today, day]}, window.fthFormat, now);
    assert.equal(today.textContent, "Today, 2:30 PM");
    assert.equal(today.title, "Dec 18, 2026, 2:30 PM");
    assert.equal(day.textContent, "Wed, Dec 16");
});
