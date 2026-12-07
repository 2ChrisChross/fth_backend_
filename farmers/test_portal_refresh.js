const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

test("simultaneous expired requests share a refresh, including a late 401", async () => {
    const storage = new Map([["fth_access", "old"], ["fth_refresh", "refresh"]]);
    let refreshes = 0;
    let releaseLate;
    const lateResponse = new Promise((resolve) => { releaseLate = resolve; });
    const response = (status, data) => ({ok: status === 200, status, json: async () => data});
    const context = {
        window: {},
        document: {querySelectorAll: () => []},
        sessionStorage: {
            getItem: (key) => storage.get(key) || null,
            setItem: (key, value) => storage.set(key, value),
            removeItem: (key) => storage.delete(key),
        },
        fetch: async (url, options) => {
            if (url.endsWith("/token/refresh/")) {
                refreshes += 1;
                await new Promise((resolve) => setTimeout(resolve, 10));
                setTimeout(releaseLate, 10);
                return response(200, {access: "new", refresh: "rotated"});
            }
            if (options.headers.Authorization === "Bearer old") {
                if (url === "/late/") await lateResponse;
                return response(401, {});
            }
            return response(200, {ok: true});
        },
    };
    vm.runInNewContext(
        fs.readFileSync(path.join(__dirname, "static", "farmers", "portal.js"), "utf8"),
        context,
    );
    const results = await Promise.all([
        context.window.portal.api("/one/"),
        context.window.portal.api("/two/"),
        context.window.portal.api("/late/"),
    ]);
    assert.ok(results.every((result) => result.ok));
    assert.equal(refreshes, 1);
    assert.equal(storage.get("fth_refresh"), "rotated");
});
