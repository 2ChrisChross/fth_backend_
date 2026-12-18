// What the Farmer's Profile shows (UI refresh ticket 09).
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const context = {window: {}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "shared", "static", "shared", "format.js"), "utf8"), context);
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "static", "farmers", "profile_view.js"), "utf8"), context);
const profile = context.window.farmerProfile;
const ANA = {first_name: "Ana", last_name: "Dela Cruz", username: "demo_farmer", phone_number: "+639170000201", is_verified: 1, preferred_area_unit: "hectare"};

// The phone number has its own card with "Change" (ticket 18: it was shown twice).
test("the Profile shows the phone number once, formatted, in its own card", () => {
    assert.deepEqual(JSON.parse(JSON.stringify(profile.rows(ANA))), [
        ["Name", "Ana Dela Cruz"],
        ["Username", "demo_farmer"],
        ["Account", "Verified"],
        ["Area unit", "Hectares (ha)"],
    ]);
    assert.equal(profile.phone(ANA), "0917 000 0201");
});

// "Not set" in every portal's Profile (ticket 18).
test("a missing value says so in words, never a dash", () => {
    const bare = profile.rows({username: "x", is_verified: 0});
    assert.equal(profile.phone({}), "Not set");
    assert.deepEqual(JSON.parse(JSON.stringify(bare.find(([label]) => label === "Name"))), ["Name", "Not set"]);
    assert.deepEqual(JSON.parse(JSON.stringify(bare.find(([label]) => label === "Account"))), ["Account", "Not verified yet"]);
    bare.forEach(([, value]) => assert.notEqual(value, "-"));
});
