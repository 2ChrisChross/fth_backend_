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

test("logistics pages use their own API and session keys", async () => {
    const {portal, storage, calls} = load({api: "/api/logistics", storage: "fth_logistics"});
    portal.saveTokens({access: "old", refresh: "refresh"});
    assert.deepEqual([...storage.keys()], ["fth_logistics_access", "fth_logistics_refresh"]);
    await portal.api("/api/logistics/vehicles/");
    assert.ok(calls.includes("/api/logistics/token/refresh/"));
});

test("buyer pages keep the original defaults", () => {
    const {portal, storage} = load({});
    portal.saveTokens({access: "a", refresh: "r"});
    assert.equal(portal.API, "/api/businesses");
    assert.ok(storage.has("fth_buyer_access"));
});
