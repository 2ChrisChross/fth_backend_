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

// Capstone ticket 47: one message per field saying what to do, never the
// browser's own words (GOV.UK error messages).
const field = (name, validity, extra = {}) => ({name, tagName: "INPUT", type: "text", dataset: {}, validationMessage: "Please fill out this field.", validity: {valid: false, ...validity}, ...extra});

test("a missing field says what to enter or choose", () => {
    assert.equal(register.fieldMessage(field("last_name", {valueMissing: true})), "Enter your last name.");
    assert.equal(register.fieldMessage(field("phone_number", {valueMissing: true})), "Enter your mobile number, like 0917 123 4567.");
    assert.equal(register.fieldMessage(field("personal_barangay", {valueMissing: true}, {tagName: "SELECT"})), "Choose the barangay.");
    assert.equal(register.fieldMessage(field("farm_municipality_city", {valueMissing: true}, {tagName: "SELECT"})), "Choose the town or city.");
    assert.equal(register.fieldMessage(field("company_postal_code", {valueMissing: true})), "Enter the 4-digit postal code.");
    assert.equal(register.fieldMessage(field("vehicle_plate_number", {valueMissing: true})), "Enter the plate number.");
});

test("a field the list doesn't know is named by its label", () => {
    assert.equal(register.fieldMessage(field("nickname", {valueMissing: true}), "Nickname"), "Enter nickname.");
    assert.equal(register.fieldMessage(field("colour", {valueMissing: true}, {tagName: "SELECT"}), "Colour"), "Choose colour.");
    assert.equal(register.fieldMessage(field("doc_x", {valueMissing: true}, {type: "file", dataset: {missing: "Choose a photo or scan of your ID."}})), "Choose a photo or scan of your ID.");
    assert.equal(register.fieldMessage(field("doc_y", {valueMissing: true}, {type: "file"}), "Business permit"), "Choose a file for Business permit.");
});

test("a wrong format says how to write it, never in the browser's words", () => {
    const hint = "Enter a phone number, for example 0917 123 4567.";
    assert.equal(register.fieldMessage(field("phone_number", {patternMismatch: true}, {dataset: {formatHint: hint}})), hint);
    assert.equal(register.fieldMessage(field("company_email", {typeMismatch: true}, {type: "email"})), "Enter an email address, like name@example.com.");
    assert.equal(register.fieldMessage(field("first_name", {tooLong: true}, {maxLength: 255}), "First name"), "Use 255 characters or fewer.");
    const odd = register.fieldMessage(field("first_name", {badInput: true}), "First name");
    assert.equal(odd, "Check first name.");
    assert.equal(register.fieldMessage(field("password", {customError: true}, {validationMessage: "At least 8 characters."})), "At least 8 characters.");
    assert.equal(register.fieldMessage(field("last_name", {}, {validity: {valid: true}})), "");
});

test("the error summary links each message to its field", () => {
    const summary = plain(register.errorSummary([
        {id: "first_name", message: "Enter your first name."},
        {id: "personal_pin", message: "Place the pin on the map, then tap “Confirm pin”."},
    ]));
    assert.deepEqual(summary, {
        title: "There is a problem",
        items: [
            {href: "#first_name", text: "Enter your first name."},
            {href: "#personal_pin", text: "Place the pin on the map, then tap “Confirm pin”."},
        ],
    });
});

test("the page title starts with Error while there are errors", () => {
    assert.equal(register.pageTitle("Buyer registration | Farm to Home", true), "Error: Buyer registration | Farm to Home");
    assert.equal(register.pageTitle("Error: Buyer registration | Farm to Home", true), "Error: Buyer registration | Farm to Home");
    assert.equal(register.pageTitle("Error: Buyer registration | Farm to Home", false), "Buyer registration | Farm to Home");
});

// Date of birth as Day, Month and Year (GOV.UK date input), sent as before.
const TODAY = "2026-12-20";
const born = (day, month, year) => plain(register.birthDate({day, month, year}, TODAY));

test("day, month and year make the ISO date the API takes", () => {
    assert.deepEqual(born("7", "5", "1990"), {value: "1990-05-07"});
    assert.deepEqual(born(" 07 ", "05", "1990"), {value: "1990-05-07"});
    assert.deepEqual(born("29", "2", "2000"), {value: "2000-02-29"});
});

test("the month can be written as a name", () => {
    assert.deepEqual(born("7", "May", "1990"), {value: "1990-05-07"});
    assert.deepEqual(born("1", "jan", "1990"), {value: "1990-01-01"});
    assert.deepEqual(born("1", "December", "1990"), {value: "1990-12-01"});
    assert.deepEqual(born("1", "Sept", "1990"), {value: "1990-09-01"});
});

test("impossible dates are refused with what to fix", () => {
    assert.deepEqual(born("", "", ""), {error: "Enter your date of birth.", part: "day"});
    assert.deepEqual(born("7", "", "1990"), {error: "Date of birth must include a month.", part: "month"});
    assert.deepEqual(born("", "5", "1990"), {error: "Date of birth must include a day.", part: "day"});
    assert.deepEqual(born("7", "5", ""), {error: "Date of birth must include a year.", part: "year"});
    assert.deepEqual(born("30", "2", "1990"), {error: "Date of birth must be a real date.", part: "day"});
    assert.deepEqual(born("29", "2", "1990"), {error: "Date of birth must be a real date.", part: "day"});
    assert.deepEqual(born("31", "4", "1990"), {error: "Date of birth must be a real date.", part: "day"});
    assert.deepEqual(born("1", "13", "1990"), {error: "Date of birth must be a real date.", part: "month"});
    assert.deepEqual(born("0", "5", "1990"), {error: "Date of birth must be a real date.", part: "day"});
    assert.deepEqual(born("x", "5", "1990"), {error: "Date of birth must be a real date.", part: "day"});
    assert.deepEqual(born("7", "5", "90"), {error: "Year must include 4 numbers.", part: "year"});
    assert.deepEqual(born("7", "5", "1850"), {error: "Enter a year after 1900.", part: "year"});
    assert.deepEqual(born("21", "12", "2026"), {error: "Date of birth must be in the past.", part: "day"});
});
