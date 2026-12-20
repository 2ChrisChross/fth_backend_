// The format helper is the only place display formats live (UI refresh ticket 05).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "static", "shared", "format.js"), "utf8");
const context = {window: {}};
vm.runInNewContext(source, context);
const format = context.window.fthFormat;

// Thursday, Dec 17, 2026, 10:00 in the Philippines.
const NOW = Date.parse("2026-12-17T10:00:00+08:00");

test("a Pickup Date today or tomorrow reads Today or Tomorrow", () => {
    assert.equal(format.date("2026-12-17", NOW), "Today");
    assert.equal(format.date("2026-12-18", NOW), "Tomorrow");
});

test("a date within a week reads as its weekday, otherwise in full with the year", () => {
    assert.equal(format.date("2026-12-16", NOW), "Yesterday");
    assert.equal(format.date("2026-12-19", NOW), "Sat, Dec 19");
    assert.equal(format.date("2026-12-23", NOW), "Wed, Dec 23");
    assert.equal(format.date("2026-12-14", NOW), "Mon, Dec 14");
    assert.equal(format.date("2026-12-24", NOW), "Dec 24, 2026");
    assert.equal(format.date("2026-12-10", NOW), "Dec 10, 2026");
    assert.equal(format.date("2027-01-19", NOW), "Jan 19, 2027");
});

test("a moment is placed on its Philippine calendar day", () => {
    // 17:30 UTC on Dec 17 is already 01:30 on Dec 18 in the Philippines.
    assert.equal(format.date("2026-12-17T17:30:00Z", NOW), "Tomorrow");
    assert.equal(format.date("2026-12-17T15:59:00Z", NOW), "Today");
    assert.equal(format.date("", NOW), "");
    assert.equal(format.date(null, NOW), "");
});

test("a time reads like 2:30 PM, in Philippine time and without seconds", () => {
    assert.equal(format.time("2026-12-17T06:30:45Z"), "2:30 PM");
    assert.equal(format.time("2026-12-17T16:05:00Z"), "12:05 AM");
    assert.equal(format.time(null), "");
});

test("a moment reads as its day and time", () => {
    assert.equal(format.dateTime("2026-12-17T06:30:45Z", NOW), "Today, 2:30 PM");
    assert.equal(format.dateTime("2026-12-18T12:43:28Z", NOW), "Tomorrow, 8:43 PM");
    assert.equal(format.dateTime("2026-12-01T01:00:00Z", NOW), "Dec 1, 2026, 9:00 AM");
    assert.equal(format.dateTime(undefined, NOW), "");
});

test("money reads in pesos with thousands separators and centavos", () => {
    assert.equal(format.money("16000"), "₱16,000.00");
    assert.equal(format.money("16554.2"), "₱16,554.20");
    assert.equal(format.money(980.756), "₱980.76");
    assert.equal(format.money("0.00"), "₱0.00");
    assert.equal(format.money("-50"), "-₱50.00");
    assert.equal(format.money(null), "");
});

test("a weight reads in kg, with decimals only for fractions", () => {
    assert.equal(format.weight("20.00"), "20 kg");
    assert.equal(format.weight(20), "20 kg");
    assert.equal(format.weight("20.5"), "20.5 kg");
    assert.equal(format.weight("12.25"), "12.25 kg");
    assert.equal(format.weight("1200"), "1,200 kg");
    assert.equal(format.weight(""), "");
});

test("a Philippine mobile number reads the way people write it (ticket 07)", () => {
    assert.equal(format.phone("+639170000202"), "0917 000 0202");
    assert.equal(format.phone("09171234567"), "0917 123 4567");
    // Anything else is shown as it was given.
    assert.equal(format.phone("+12025550123"), "+12025550123");
    assert.equal(format.phone(null), "");
});

test("a road distance reads in km with thousands separators (code review S4)", () => {
    assert.equal(format.distance("12.5"), "12.5 km");
    assert.equal(format.distance(12), "12 km");
    assert.equal(format.distance("1234.567"), "1,234.57 km");
    assert.equal(format.distance(null), "");
});

test("a plain number has thousands separators and at most two decimals", () => {
    assert.equal(format.number(2.5), "2.5");
    assert.equal(format.number("12000"), "12,000");
    assert.equal(format.number(0.33333), "0.33");
    assert.equal(format.number(""), "");
});

test("today is the Philippine calendar day, whatever the device's zone (code review S3)", () => {
    // 17:30 UTC on Dec 17 is already 01:30 on Dec 18 in the Philippines.
    assert.equal(format.today(Date.parse("2026-12-17T17:30:00Z")), "2026-12-18");
    assert.equal(format.today(Date.parse("2026-12-17T15:59:00Z")), "2026-12-17");
});

test("a long date names the weekday and month in full (code review S2)", () => {
    assert.equal(format.longDate(NOW), "Thursday, December 17");
    assert.equal(format.longDate(Date.parse("2026-12-17T17:30:00Z")), "Friday, December 18");
});

test("a place joins the parts of an address or area that are set (code review S7)", () => {
    const address = {street_address: "12 Rizal St", barangay: "San Jose", municipality_city: "Arayat", province: "Pampanga"};
    assert.equal(format.place(address), "12 Rizal St, San Jose, Arayat, Pampanga");
    assert.equal(format.place({barangay: "San Jose", municipality_city: "", province: "Pampanga"}), "San Jose, Pampanga");
    // Short: the town and province, or the barangay when neither is set.
    assert.equal(format.place(address, {short: true}), "Arayat, Pampanga");
    assert.equal(format.place({barangay: "San Jose"}, {short: true}), "San Jose");
    assert.equal(format.place(null), "");
});

test("the Staff template filters give the same text for the same samples (shared/format_samples.json, code review S8)", () => {
    const samples = JSON.parse(fs.readFileSync(path.join(__dirname, "format_samples.json"), "utf8"));
    const now = Date.parse(samples.now);
    for (const [value, text] of samples.money) assert.equal(format.money(value), text);
    for (const [value, text] of samples.weight) assert.equal(format.weight(value), text);
    for (const [value, text] of samples.phone) assert.equal(format.phone(value), text);
    for (const [value, text] of samples.date) assert.equal(format.date(value, now), text);
    for (const [value, text] of samples.dateTime) assert.equal(format.dateTime(value, now), text);
    for (const [value, text] of samples.place) assert.equal(format.place(value), text);
});

test("a travel time reads in hours and minutes (capstone ticket 02)", () => {
    assert.equal(format.duration(45), "45 min");
    assert.equal(format.duration(60), "1 h");
    assert.equal(format.duration(135), "2 h 15 min");
    assert.equal(format.duration(0), "0 min");
    assert.equal(format.duration(null), "");
});

test("Freshness reads as its level and last good day, labelled an estimate (capstone tickets 01, 23)", () => {
    const fresh = {harvested_at: "2026-12-15T07:00:00+08:00", good_until: "2026-12-21", best_before: "2026-12-22", days_left: 5, level: "fresh"};
    assert.equal(format.freshness(fresh, NOW), "Fresh · good until Mon, Dec 21");
    assert.equal(format.freshness({...fresh, level: "use_soon", good_until: "2026-12-17", best_before: "2026-12-18", days_left: 1}, NOW), "Use soon · good until Today");
    assert.equal(format.freshness({...fresh, level: "past", good_until: "2026-12-16", best_before: "2026-12-17", days_left: 0}, NOW), "Past · was good until Yesterday");
    // An answer without good_until (a server before ticket 23) still reads right.
    assert.equal(format.freshness({harvested_at: fresh.harvested_at, best_before: "2026-12-22", days_left: 5, level: "fresh"}, NOW), "Fresh · good until Mon, Dec 21");
    assert.equal(format.freshness(null, NOW), "");
    assert.equal(format.FRESHNESS_NOTE, "An estimate from the harvest date and the crop's shelf life, not proof of quality.");
});
