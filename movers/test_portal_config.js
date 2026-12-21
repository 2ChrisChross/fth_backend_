const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "..", "businesses", "static", "businesses", "portal.js"), "utf8");

function load(dataset) {
    const storage = new Map();
    const calls = [];
    const context = {
        window: {},
        document: {body: {dataset}},
        sessionStorage: {
            getItem: (key) => storage.get(key) || null,
            setItem: (key, value) => storage.set(key, value),
            removeItem: (key) => storage.delete(key),
        },
        fetch: async (url) => {
            calls.push(url);
            return {ok: url.endsWith("/token/refresh/"), status: 401, text: async () => JSON.stringify({access: "a", refresh: "r"})};
        },
    };
    vm.runInNewContext(source, context);
    return {portal: context.window.portal, storage, calls};
}

test("movers pages use their own API and session keys", async () => {
    const {portal, storage, calls} = load({api: "/api/movers", storage: "fth_movers"});
    portal.saveTokens({access: "old", refresh: "refresh"});
    assert.deepEqual([...storage.keys()], ["fth_movers_access", "fth_movers_refresh"]);
    await portal.api("/api/movers/vehicles/");
    assert.ok(calls.includes("/api/movers/token/refresh/"));
});

test("buyer pages keep the original defaults", () => {
    const {portal, storage} = load({});
    portal.saveTokens({access: "a", refresh: "r"});
    assert.equal(portal.API, "/api/businesses");
    assert.ok(storage.has("fth_buyer_access"));
});

test("a refusal's code is for the app, not shown to the person (architecture ticket 04)", () => {
    const {portal} = load({api: "/api/movers", storage: "fth_movers"});
    assert.equal(
        portal.flatten({order_ids: ["These Deliveries exceed the vehicle's weight cap."], code: "over_weight"}),
        "These Deliveries exceed the vehicle's weight cap.",
    );
    assert.equal(portal.flatten({detail: "Driver has an active trip.", code: "carrier_busy"}), "Driver has an active trip.");
    // Field errors are still all shown, a field named "code" too.
    assert.equal(portal.flatten({driver_id: ["Required."], order_ids: ["Too many."]}), "Required. Too many.");
    assert.equal(portal.flatten({code: ["Enter the 6-digit code."]}), "Enter the 6-digit code.");
});
