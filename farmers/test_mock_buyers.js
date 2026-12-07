const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

test("mock replies are requested after a random 10–20 second delay", async () => {
    for (const random of [0, 0.999999]) {
        const listeners = {};
        const calls = [];
        const scheduled = [];
        const elements = {
            "mock-buyer-form": {addEventListener() {}},
            "mock-buyer-list": {replaceChildren() {}},
            "mock-buyer-status": {textContent: ""},
        };
        const math = Object.create(Math);
        math.random = () => random;
        const window = {
            addEventListener(name, callback) { listeners[name] = callback; },
            messaging: {async refreshConversation(id) { calls.push(["refresh", id]); }},
        };
        const portal = {
            async api(url, options) {
                calls.push([url, options]);
                return {ok: true, data: url.endsWith("mock-buyers/") ? [] : {}};
            },
        };
        vm.runInNewContext(
            fs.readFileSync(path.join(__dirname, "static", "farmers", "mock_buyers.js"), "utf8"),
            {
                document: {getElementById: (id) => elements[id]}, window, portal, Math: math,
                setTimeout(callback, delay) { scheduled.push({callback, delay}); return 1; },
                clearTimeout() {},
            },
        );
        await Promise.resolve();
        listeners["mock-message-sent"]({detail: {mockId: 7, conversationId: 8, messageId: 9}});
        assert.equal(scheduled.length, 1);
        assert.equal(scheduled[0].delay, random === 0 ? 10000 : 20000);
        assert.equal(calls.filter(([url]) => url.includes("/replies/")).length, 0);
        await scheduled[0].callback();
        assert.equal(calls.filter(([url]) => url === "/api/farmers/mock-buyers/7/replies/9/").length, 1);
        assert.ok(calls.some(([type, id]) => type === "refresh" && id === 8));
    }
});
