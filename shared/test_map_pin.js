// The portals' "Add your map pin" banner (capstone ticket 48): shown only
// while a Farm, Business or company address waits for its pin, and the form
// that adds it through map-pins/.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("./fake_page.js");

const NEEDED = {
    kind: "farm",
    address_id: 7,
    label: "Hilltop",
    farm_id: 3,
    needed_for: "listing this Farm",
};

function banner(answers) {
    const page = loadPage({
        scripts: ["shared/static/shared/map_pin.js"],
        elements: {"[data-map-pin]": {dataset: {api: "/api/farmers"}, hidden: true}},
        api: async (url, options) => answers(url, options.method || "GET", options.body ? JSON.parse(options.body) : null),
    });
    const box = page.query("[data-map-pin]");
    return {page, box, form: box.querySelector("[data-map-pin-form]")};
}

test("nothing shows while every needed pin is there", async () => {
    const {page, box} = banner(() => ({data: {addresses: [], needed: []}}));
    await page.settle();
    assert.equal(box.hidden, true);
    assert.deepEqual(page.requests.map((r) => r.url), ["/api/farmers/map-pins/"]);
});

test("a Farm without a pin shows the banner, saying what waits for it", async () => {
    const {page, box, form} = banner(() => ({data: {addresses: [], needed: [NEEDED]}}));
    await page.settle();
    assert.equal(box.hidden, false);
    assert.equal(
        box.querySelector("[data-map-pin-text]").textContent,
        "Hilltop has no map pin yet, so listing this Farm waits for it. Add it when your signal is better.",
    );
    const choices = box.querySelector("[data-map-pin-address]").children;
    assert.deepEqual(choices.map((option) => [option.value, option.textContent]), [["7", "Hilltop"]]);
    assert.equal(form.hidden, true);
    box.querySelector("[data-map-pin-open]").click();
    assert.equal(form.hidden, false);
});

test("saving sends the pin for the chosen address and hides the banner once none is left", async () => {
    let sent = null;
    const {page, box, form} = banner((url, method, body) => {
        if (method === "POST") {
            sent = body;
            return {data: {addresses: [], needed: []}};
        }
        return {data: {addresses: [], needed: [NEEDED]}};
    });
    await page.settle();
    box.querySelector("[data-map-pin-address]").value = "7";
    form.elements.gps_coordinates.value = " 15.75999, 121.56087 ";
    await form.listeners.submit[0]({preventDefault() {}});
    assert.deepEqual(sent, {address_id: 7, gps_coordinates: "15.75999, 121.56087"});
    assert.equal(box.hidden, true);
});

test("a refused pin shows the server's words under the field", async () => {
    const message = "The pin is in San Luis, Baler, Aurora, but this address is in Barangay I, Baler, Aurora.";
    const {page, box, form} = banner((url, method) => (method === "POST"
        ? {status: 400, data: {gps_coordinates: [message]}}
        : {data: {addresses: [], needed: [NEEDED]}}));
    await page.settle();
    box.querySelector("[data-map-pin-address]").value = "7";
    form.elements.gps_coordinates.value = "15.7, 121.5";
    await form.listeners.submit[0]({preventDefault() {}});
    assert.equal(form.querySelector("[data-error]").textContent, message);
    assert.equal(box.hidden, false);
});
