// The shared step-by-step registration (UI refresh ticket 16): the parts that
// decide where a server error is shown and which password rules are met.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "static", "shared", "registration.js"), "utf8");
const context = {window: {}};
vm.runInNewContext(source, context);
const register = context.window.fthRegister;
const plain = (value) => JSON.parse(JSON.stringify(value));

test("a Buyer's field error is shown next to the field it names", () => {
    const errors = register.fieldErrors({
        username: ["This username is already taken."],
        phone_number: ["This phone number is already used by another account."],
    });
    assert.deepEqual(plain(errors), {
        username: "This username is already taken.",
        phone_number: "This phone number is already used by another account.",
    });
});

test("an error inside an address goes to that address's field", () => {
    const errors = register.fieldErrors({
        personal_address: {street_address: ["This field may not be blank."]},
        company_address: {postal_code: ["Enter the 4-digit postal code."]},
        vehicle: {plate_number: ["This field is required."]},
    });
    assert.deepEqual(plain(errors), {
        personal_street_address: "This field may not be blank.",
        company_postal_code: "Enter the 4-digit postal code.",
        vehicle_plate_number: "This field is required.",
    });
});

test("an error about a whole address is shown at its map pin", () => {
    const errors = register.fieldErrors({
        business_address: ["This pin is outside Region III."],
    });
    assert.deepEqual(plain(errors), {business_gps_coordinates: "This pin is outside Region III."});
});

test("a Farmer's Region III address errors are shown at each map pin", () => {
    const errors = register.fieldErrors(
        {
            personal_address: ["The postal code for Baler is 3200."],
            farm_address: ["The pin does not match the selected province, city, and barangay."],
        },
        {phonenumber: "phone_number", farm_street: "farm_street_address"},
    );
    assert.deepEqual(plain(errors), {
        personal_gps_coordinates: "The postal code for Baler is 3200.",
        farm_gps_coordinates: "The pin does not match the selected province, city, and barangay.",
    });
});

test("a Farmer's API names are mapped to the form's fields", () => {
    const errors = register.fieldErrors(
        {phonenumber: ["Enter a valid phone number."], farm_street: ["Too long."], password: ["This password is too common.", "This password is entirely numeric."]},
        {phonenumber: "phone_number", farm_street: "farm_street_address"},
    );
    assert.deepEqual(plain(errors), {
        phone_number: "Enter a valid phone number.",
        farm_street_address: "Too long.",
        password: "This password is too common. This password is entirely numeric.",
    });
});

test("an error about no field in particular is kept for the form as a whole", () => {
    assert.deepEqual(plain(register.fieldErrors({detail: "Too many requests."})), {"": "Too many requests."});
    assert.deepEqual(plain(register.fieldErrors({non_field_errors: ["Something is off."]})), {"": "Something is off."});
    assert.deepEqual(plain(register.fieldErrors("Server error.")), {"": "Server error."});
    assert.deepEqual(plain(register.fieldErrors(null)), {});
});

test("the password rules say which ones are met", () => {
    const rules = (password) => plain(register.passwordRules(password)).map((rule) => [rule.key, rule.met]);
    assert.deepEqual(rules(""), [["length", false], ["letters", false]]);
    assert.deepEqual(rules("12345678"), [["length", true], ["letters", false]]);
    assert.deepEqual(rules("sunrise farm 7"), [["length", true], ["letters", true]]);
    assert.deepEqual(rules("abc"), [["length", false], ["letters", true]]);
});
