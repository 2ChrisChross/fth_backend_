// Number fields are text fields (capstone ticket 47; GOV.UK: never
// type="number"). look.js checks them as the browser checked number inputs:
// a number, at least data-min, at most data-max, with data-step's decimals.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function lookWith(document = {}) {
    const listeners = {};
    const context = {
        document: {readyState: "complete", querySelector: () => null, addEventListener: (type, fn) => { (listeners[type] ||= []).push(fn); }, ...document},
        window: {},
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, "static", "shared", "look.js"), "utf8"), context);
    return {look: context.window.fthLook, listeners};
}
const {look} = lookWith();

test("a plain number is fine, and an empty field is left to required", () => {
    for (const value of ["120", "45.50", "0.5", " 12 ", ""]) assert.equal(look.numberProblem(value), "", value);
});

test("words, commas and signs are refused with an example", () => {
    assert.equal(look.numberProblem("ten"), "Enter a number, like 12 or 12.5.");
    assert.equal(look.numberProblem("1,200"), "Enter the number without commas, like 1200.");
    assert.equal(look.numberProblem("12kg"), "Enter a number, like 12 or 12.5.");
});

test("the limits and decimals of the old number input still hold", () => {
    assert.equal(look.numberProblem("0", {min: "0.01", step: "0.01"}), "Enter 0.01 or more.");
    assert.equal(look.numberProblem("-3", {min: "0"}), "Enter 0 or more.");
    assert.equal(look.numberProblem("366", {min: "1", max: "365", step: "1"}), "Enter 365 or less.");
    assert.equal(look.numberProblem("12000000000", {max: "9999999999.99"}), "Enter 9,999,999,999.99 or less.");
    assert.equal(look.numberProblem("2.5", {step: "1"}), "Enter a whole number, like 3.");
    assert.equal(look.numberProblem("2.555", {step: "0.01"}), "Use no more than 2 decimal places.");
    assert.equal(look.numberProblem("2.555", {step: "any"}), "");
    assert.equal(look.numberProblem("40", {min: "0.01", max: "50", step: "0.01"}), "");
});

test("typing in a data-number field sets its validity message", () => {
    const {listeners} = lookWith();
    const messages = [];
    const input = {
        value: "abc",
        dataset: {number: "", min: "0"},
        matches: (selector) => selector === "input[data-number]",
        setCustomValidity: (message) => messages.push(message),
    };
    (listeners.input || []).forEach((listener) => listener({target: input}));
    input.value = "12";
    (listeners.input || []).forEach((listener) => listener({target: input}));
    assert.deepEqual(messages, ["Enter a number, like 12 or 12.5.", ""]);
});
