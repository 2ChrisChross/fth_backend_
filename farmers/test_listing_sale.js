const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "static", "farmers", "listing_sale.js"), "utf8");
const context = {window: {}};
vm.runInNewContext(source, context);
const sale = context.window.listingSale;
const plain = (value) => JSON.parse(JSON.stringify(value));
// A Listing as "Add crop" leaves it: no stock, no price, Hidden.
const fresh = {listing_id: 4, available_stock_kg: "0.00", price_per_kg: "0.00", is_active: false};

test("a Farmer puts a new Listing on sale with stock, price and Listed", () => {
    const result = sale.check({stock: "120", price: "45.50", listed: true}, fresh);
    assert.deepEqual(plain(result), {
        errors: {},
        body: {available_stock_kg: "120", price_per_kg: "45.50", is_active: true},
    });
});

test("only what the Farmer changed is sent, so unchanged stock is never entered again", () => {
    const listed = {listing_id: 4, available_stock_kg: "120.00", price_per_kg: "45.50", is_active: true};
    assert.deepEqual(plain(sale.check({stock: "120", price: "50", listed: true}, listed)), {errors: {}, body: {price_per_kg: "50"}});
    assert.deepEqual(plain(sale.check({stock: "120.00", price: "45.5", listed: false}, listed)), {errors: {}, body: {is_active: false}});
    assert.deepEqual(plain(sale.check({stock: " 120 ", price: "45.50", listed: true}, listed)), {errors: {}, body: {}});
});

test("invalid stock or price is refused with a message for that field", () => {
    const refused = (stock, price) => plain(sale.check({stock, price, listed: true}, fresh));
    assert.deepEqual(refused("-5", "40"), {errors: {available_stock_kg: "Stock can't be negative."}, body: null});
    assert.deepEqual(refused("10", "-1"), {errors: {price_per_kg: "Price can't be negative."}, body: null});
    assert.deepEqual(refused("ten", "40"), {errors: {available_stock_kg: "Enter a number, like 25 or 12.50."}, body: null});
    assert.deepEqual(refused("10", "1,000"), {errors: {price_per_kg: "Enter a number, like 25 or 12.50."}, body: null});
    assert.deepEqual(refused("", ""), {
        errors: {available_stock_kg: "Enter the stock in kg.", price_per_kg: "Enter the price per kg."},
        body: null,
    });
    assert.deepEqual(refused("10.125", "40"), {errors: {available_stock_kg: "Use at most two decimal places."}, body: null});
    assert.deepEqual(refused("10", "10000000000"), {errors: {price_per_kg: "That is too large."}, body: null});
    assert.deepEqual(refused("9999999999.99", "0.5"), {errors: {}, body: {available_stock_kg: "9999999999.99", price_per_kg: "0.5", is_active: true}});
});

test("after saving, the Farmer is told whether Buyers can now see the Listing", () => {
    const calendar = {harvesting_start: null, harvesting_end: null, expected_quantity_kg: null};
    const preorder = {harvesting_start: "2027-01-10", harvesting_end: "2027-01-20", expected_quantity_kg: "500.00"};
    const listing = (fields) => ({...fresh, calendar_id: 7, available_stock_kg: "120.00", price_per_kg: "45.00", is_active: true, ...fields});
    assert.equal(sale.savedNote(listing(), calendar), "Saved. Buyers see it on the Marketplace.");
    assert.equal(sale.savedNote(listing({is_active: false}), calendar), "Saved. Buyers don't see it until you tick Listed.");
    assert.equal(sale.savedNote(listing({calendar_id: null}), undefined), "Saved. Buyers see it once you add a crop calendar.");
    assert.equal(
        sale.savedNote(listing({available_stock_kg: "0.00"}), calendar),
        "Saved. Buyers see it once it has stock, or an expected quantity and harvest dates for Preorders.",
    );
    assert.equal(sale.savedNote(listing({available_stock_kg: "0.00"}), preorder), "Saved. Buyers see it on the Marketplace as a Preorder.");
});

test("the Listing's name and who delivers are sent only when the Farmer changed them", () => {
    const listed = {listing_id: 4, title: "Fresh tomatoes", available_stock_kg: "120.00", price_per_kg: "45.50", is_active: true, farmer_delivers: false};
    const same = {stock: "120", price: "45.50", listed: true, title: " Fresh tomatoes ", delivers: false};
    assert.deepEqual(plain(sale.check(same, listed)), {errors: {}, body: {}});
    assert.deepEqual(plain(sale.check({...same, title: "Red tomatoes", delivers: true}, listed)), {
        errors: {}, body: {title: "Red tomatoes", farmer_delivers: true},
    });
    assert.deepEqual(plain(sale.check({...same, title: "  "}, listed)), {errors: {title: "Enter the name Buyers see."}, body: null});
});
