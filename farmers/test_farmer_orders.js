const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// The wording prints dates through the shared format helper (code review P10).
const context = {window: {}};
for (const file of [path.join(__dirname, "..", "shared", "static", "shared", "format.js"), path.join(__dirname, "static", "farmers", "order_wording.js")]) {
    vm.runInNewContext(fs.readFileSync(file, "utf8"), context);
}
const wording = context.window.farmerOrderWording;
const order = (fields) => ({order_id: 9, status: "proposed", fulfilment: "mover", is_preorder: false, ...fields});

test("accepting an Order tells the Farmer the Buyer pays on receipt (ADR 0005)", () => {
    for (const fulfilment of ["mover", "farmer_delivers", "buyer_pickup"]) {
        const proposed = order({fulfilment});
        assert.equal(wording.acceptHint(proposed), "Stock is held for the Buyer, who pays once they have the produce.");
        assert.equal(wording.accepted(proposed), "Order #9 accepted. The Buyer pays once they have the produce.");
    }
});

test("no acceptance wording gives the Buyer 24 hours to pay", () => {
    const preorder = order({is_preorder: true});
    const calendar = {harvesting_start: "2027-01-10", harvesting_end: "2027-01-20"};
    const texts = [
        wording.acceptHint(order()), wording.accepted(order()),
        wording.acceptHint(preorder), wording.acceptHint(preorder, calendar), wording.accepted(preorder),
    ];
    texts.forEach((text) => assert.doesNotMatch(text, /24 hours/));
});

test("a Preorder's acceptance hint names the harvesting window when it is known", () => {
    const preorder = order({is_preorder: true});
    assert.equal(
        wording.acceptHint(preorder),
        "This is a Preorder: no stock is held now. The Pickup Date must fall within your harvesting window.",
    );
    assert.equal(
        wording.acceptHint(preorder, {harvesting_start: "2030-01-10", harvesting_end: "2030-01-20"}),
        "This is a Preorder: no stock is held now. The Pickup Date must fall within your harvesting window. Harvest: Jan 10, 2030 to Jan 20, 2030.",
    );
});

// Ticket 18: the Buyer by name where the Order carries it (ticket 19).
test("accepting names the Buyer by their Business", () => {
    const proposed = order({buyer_name: "Reyes Grocery"});
    assert.equal(wording.acceptHint(proposed), "Stock is held for Reyes Grocery, who pays once they have the produce.");
    assert.equal(wording.accepted(proposed), "Order #9 accepted. Reyes Grocery pays once they have the produce.");
});
