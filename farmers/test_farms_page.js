// The Farmer's Farms page (UI refresh ticket 10): Crop cards with their stock
// and a "For sale" part for their Listings, run in shared/fake_page.js.
const assert = require("node:assert/strict");
const test = require("node:test");
const {loadPage} = require("../shared/fake_page.js");

const SCRIPTS = [
    "shared/static/shared/format.js", "farmers/static/farmers/farmer_page.js", "farmers/static/farmers/listing_sale.js",
    "farmers/static/farmers/farm_crops.js", "farmers/static/farmers/farms_web.js",
];
const FARM = {
    farm_id: 1, farm_name: "Dela Cruz Farm", farm_size_hectares: "2.50", photo_url: null,
    address: {street_address: "Sitio Malinis", barangay: "Sapangbato", municipality_city: "City of Angeles", province: "Pampanga", postal_code: "2009"},
};
const TOMATO = {
    listing_id: 4, farm_id: 1, crop_id: 10, crop_type_id: 3, crop_name: "Tomato", batch_number: "", title: "Fresh tomatoes",
    available_stock_kg: "300.00", price_per_kg: "40.00", is_active: true, farmer_delivers: false, calendar_id: 7, image_url: null,
};
const CALENDAR = {land_preparation_start: null, land_preparation_end: null, planting_start: null, planting_end: null, harvesting_start: null, harvesting_end: null, expected_quantity_kg: null, crop_stage: null};
const NO_PRICE = (id) => ({listing_id: id, markup_per_kg: "0.00", total_expenses: null, expected_quantity_kg: null, suggested_price_per_kg: null, unavailable_reason: "no_expenses"});

// A Farms page with these Farms and Listings. `answer` replies to the shared
// confirm dialog; `reply(url, options)` may answer a request before the
// default answers do.
async function farmsPage({farms = [FARM], listings = [TOMATO], calendars = {}, pricing = {}, answer = true, reply = () => null} = {}) {
    const asked = [];
    const page = loadPage({
        scripts: SCRIPTS,
        hash: "farms",
        body: {api: "/api/farmers"},
        look: {confirm: async (options) => { asked.push(options); return answer; }},
        api: async (url, options) => {
            const custom = reply(url, options);
            if (custom) return custom;
            if (url === "/api/farmers/farms/") return {data: farms};
            if (url === "/api/farmers/listings/") return {data: listings};
            const calendar = url.match(/^\/api\/farmers\/listings\/(\d+)\/calendar\/$/);
            if (calendar) return {data: calendars[calendar[1]] || CALENDAR};
            const price = url.match(/^\/api\/farmers\/listings\/(\d+)\/pricing\/$/);
            if (price) return {data: pricing[price[1]] || NO_PRICE(Number(price[1]))};
            return {data: {}};
        },
    });
    page.window.farmsPage.start({preferred_area_unit: "hectare"});
    await page.settle();
    return {page, asked, sent: (method, pattern) => page.requests.filter((request) => request.method === method && pattern.test(request.url))};
}
// The Crop card (class farms-crop) with this title.
const cropCard = (page, title) => page.find("farm-list", new RegExp(title))
    .find((node) => node.classList.contains("farms-crop") && page.within(node, new RegExp(`^${title}$`)).length);

test("a Crop card shows its stock, and each Listing its price per kg, Listed or Hidden, and who delivers", async () => {
    const {page} = await farmsPage();
    const card = cropCard(page, "Tomato");
    assert.ok(card, "the Crop has a card, named by its crop type");
    assert.equal(page.within(card, /^300 kg in stock$/).length, 1);
    assert.equal(page.within(card, /^For sale$/).length, 1);
    assert.equal(page.within(card, /^Fresh tomatoes$/).length, 1, "the Listing's name");
    assert.equal(page.within(card, /^₱40\.00 per kg$/).length, 1);
    assert.equal(page.within(card, /^Listed$/).length, 1);
    assert.equal(page.within(card, /^A Mover delivers$/).length, 1);
});

// Buttons under `root` (or the page element with that id) by their text.
const buttons = (page, root, pattern) => (typeof root === "string" ? page.find(root, pattern) : page.within(root, pattern))
    .filter((node) => node.tagName === "BUTTON");
// The inputs of the in-place "For sale" form under `root`, by name.
const inputsOf = (page, root) => Object.fromEntries(page.within(root, /^/)
    .filter((node) => node.tagName === "INPUT").map((node) => [node.name.startsWith("delivers-") ? `delivers-${node.value}` : node.name, node]));
const submit = async (page, root) => {
    const form = page.within(root, /^/).find((node) => node.tagName === "FORM");
    await form.listeners.submit[0]({preventDefault() {}});
    await page.settle();
};
const bodyOf = (request) => JSON.parse(request.body);

test("Listings of one Crop sit on one card, which shows the Crop's stock once", async () => {
    const wholesale = {...TOMATO, listing_id: 5, title: "Tomatoes by the crate", price_per_kg: "35.00", is_active: false, farmer_delivers: true};
    const {page} = await farmsPage({listings: [TOMATO, wholesale]});
    const card = cropCard(page, "Tomato");
    assert.equal(page.find("farm-list", /^Tomato$/).length, 1, "one Crop card");
    assert.equal(page.within(card, /^[\d,.]+ kg in stock$/).length, 1);
    assert.equal(page.within(card, /^Tomatoes by the crate$/).length, 1);
    assert.equal(page.within(card, /^₱35\.00 per kg$/).length, 1);
    assert.equal(page.within(card, /^Hidden$/).length, 1);
    assert.equal(page.within(card, /^You deliver$/).length, 1);
});

test("a Listing is edited in place, and only what the Farmer changed is sent", async () => {
    const {page, sent} = await farmsPage();
    const card = cropCard(page, "Tomato");
    buttons(page, card, /^Edit/)[0].click();
    const inputs = inputsOf(page, card);
    assert.equal(inputs.price_per_kg.value, "40.00", "the form starts from the Listing");
    inputs.price_per_kg.value = "45";
    inputs["delivers-mover"].checked = false;
    inputs["delivers-farmer"].checked = true;
    await submit(page, card);
    const patches = sent("PATCH", /^\/api\/farmers\/listings\/4\/$/);
    assert.equal(patches.length, 1);
    assert.deepEqual(bodyOf(patches[0]), {price_per_kg: "45", farmer_delivers: true});
    assert.equal(page.find("farm-list", /^Saved\. Buyers see it on the Marketplace\.$/).length, 1);
});

test("a wrong price is refused next to its field, and nothing is sent", async () => {
    const {page, sent} = await farmsPage();
    const card = cropCard(page, "Tomato");
    buttons(page, card, /^Edit/)[0].click();
    inputsOf(page, card).price_per_kg.value = "-3";
    await submit(page, card);
    assert.equal(page.within(card, /^Price can't be negative\.$/).length, 1);
    assert.equal(sent("PATCH", /listings/).length, 0);
});

test("the suggested price is explained in one line and can be applied to the Listing", async () => {
    const pricing = {4: {listing_id: 4, markup_per_kg: "5.00", total_expenses: "4730.00", expected_quantity_kg: "100.00", suggested_price_per_kg: "52.30", unavailable_reason: null}};
    const {page, sent} = await farmsPage({pricing});
    const card = cropCard(page, "Tomato");
    assert.equal(page.within(card, /^Suggested ₱52\.30 per kg: your costs per expected kg, plus your ₱5\.00 markup\.$/).length >= 1, true);
    assert.equal(page.within(card, /Saved/).length, 0, "nothing says Saved before anything is saved");
    buttons(page, card, /^Use ₱52\.30$/)[0].click();
    assert.equal(inputsOf(page, card).price_per_kg.value, "52.30");
    assert.equal(sent("PATCH", /listings/).length, 0, "applying only fills the form");
    await submit(page, card);
    assert.deepEqual(bodyOf(sent("PATCH", /^\/api\/farmers\/listings\/4\/$/)[0]), {price_per_kg: "52.30"});
});

test("the latest Reference Price shows beside the suggestion, as a reference and not a set price, and marked when old (capstone ticket 03)", async () => {
    const reference = {low: "40.00", high: "55.00", market: "Balintawak Market", observed_on: "2027-03-01", source: "DA Bantay Presyo", is_old: false};
    const pricing = {4: {...NO_PRICE(4), reference_price: reference}};
    const {page} = await farmsPage({pricing});
    const card = cropCard(page, "Tomato");
    const line = /^Reference price: ₱40\.00–₱55\.00 per kg at Balintawak Market on Mar 1, 2027 \(DA Bantay Presyo\)\. A reference, not a set price\.$/;
    const form = page.within(card, /^/).find((node) => node.tagName === "FORM");
    assert.equal(page.within(card, line).length, 2, "on the Listing and in its edit form");
    assert.equal(page.within(form, line).length, 1, "in the edit form");
    const old = await farmsPage({pricing: {4: {...NO_PRICE(4), reference_price: {...reference, is_old: true}}}});
    assert.equal(old.page.within(cropCard(old.page, "Tomato"), /\(DA Bantay Presyo; old\)\. A reference, not a set price\.$/).length, 2, "old, on the Listing and in its form");
    const none = await farmsPage();
    assert.equal(none.page.within(cropCard(none.page, "Tomato"), /Reference price/).length, 0);
});

test("without expenses the Farmer is told how to get a suggested price", async () => {
    const {page} = await farmsPage();
    const card = cropCard(page, "Tomato");
    buttons(page, card, /^Edit/)[0].click();
    assert.equal(page.within(card, /^No suggested price yet: add your operating expenses \(under More\)\.$/).length, 1);
    assert.equal(buttons(page, card, /^Use /).length, 0);
});

test("rare actions are under More, so a Crop card has only a few buttons", async () => {
    const {page} = await farmsPage({calendars: {4: {...CALENDAR, harvesting_start: "2027-01-10", harvesting_end: "2027-01-20"}}});
    const card = cropCard(page, "Tomato");
    const more = page.within(card, /^/).find((node) => node.classList.contains("farms-more-panel"));
    assert.equal(more.hidden, true, "More starts closed");
    const inMore = new Set(page.within(more, /^/));
    const forms = page.within(card, /^/).filter((node) => node.tagName === "FORM").flatMap((form) => page.within(form, /^/));
    const outside = buttons(page, card, /./).filter((node) => !inMore.has(node) && !forms.includes(node));
    assert.deepEqual(outside.map((node) => node.textContent.replace(/ for .*| Fresh.*/, "")), ["More", "Edit"]);
    const labels = buttons(page, more, /./).map((node) => node.textContent);
    for (const label of ["Edit crop calendar", "Operating expenses", "Growth photos", "Add crop photo"]) {
        assert.ok(labels.includes(label), `${label} is under More`);
    }
    buttons(page, card, /^More/)[0].click();
    assert.equal(more.hidden, false);
});

test("a Crop card gives its harvest's Freshness with the estimate wording, and says when Buyers no longer see it (capstone ticket 01)", async () => {
    const freshness = {harvested_at: "2027-02-20T08:00:00+08:00", good_until: "2027-02-28", best_before: "2027-03-01", days_left: 9, level: "fresh"};
    const {page} = await farmsPage({listings: [{...TOMATO, freshness}]});
    const card = cropCard(page, "Tomato");
    assert.equal(page.within(card, /^Fresh · good until Feb 28, 2027$/).length, 1);
    assert.equal(page.within(card, /^An estimate from the harvest date and the crop's shelf life, not proof of quality\.$/).length, 1);
    const past = await farmsPage({listings: [{...TOMATO, freshness: {...freshness, level: "past", days_left: 0, good_until: "2025-12-31", best_before: "2026-01-01"}}]});
    assert.equal(past.page.within(cropCard(past.page, "Tomato"), /^Past · was good until Dec 31, 2025\. Buyers no longer see this stock\.$/).length, 1);
    const none = await farmsPage();
    assert.equal(none.page.within(cropCard(none.page, "Tomato"), /proof of quality/).length, 0);
});

test("Add crop asks for the stock, price and Listed straight away, and sends them", async () => {
    const created = {...TOMATO, listing_id: 9, crop_id: 11, crop_name: "Okra", title: "Okra", available_stock_kg: "50.00", price_per_kg: "30.00"};
    let listings = [TOMATO];
    const {page, sent} = await farmsPage({
        reply: (url, options) => {
            if (url === "/api/farmers/crop-types/") return {data: [{crop_type_id: 2, crop_name: "Okra", category: "vegetable"}]};
            if (url === "/api/farmers/listings/" && options.method === "POST") { listings = [TOMATO, created]; return {status: 201, data: created}; }
            if (url === "/api/farmers/listings/") return {data: listings};
            return null;
        },
    });
    buttons(page, "farm-list", /^Add crop$/)[0].click();
    await page.settle();
    assert.equal(page.byId("crop-dialog").open, true);
    const e = page.byId("crop-form").elements;
    e.crop_type_id.value = "2";
    e.title.value = "Okra";
    e.available_stock_kg.value = "50";
    e.price_per_kg.value = "30";
    e.is_active.checked = true;
    await page.byId("crop-form").listeners.submit[0]({preventDefault() {}});
    await page.settle();
    const posts = sent("POST", /^\/api\/farmers\/listings\/$/);
    assert.equal(posts.length, 1);
    assert.deepEqual(bodyOf(posts[0]), {farm_id: 1, crop_type_id: 2, title: "Okra", available_stock_kg: "50", price_per_kg: "30", is_active: true});
    assert.equal(page.byId("crop-dialog").open, false);
    const card = cropCard(page, "Okra");
    assert.equal(page.within(card, /^Saved\. Buyers see it on the Marketplace\.$/).length, 1);
});

test("Add crop groups the crop types by Produce Category, named and ordered as Staff keep them (capstone ticket 25)", async () => {
    const types = [
        {crop_type_id: 6, crop_name: "Basil", category: "herb", category_name: "Herbs"},
        {crop_type_id: 5, crop_name: "Rice", category: "grain", category_name: "Grain"},
        {crop_type_id: 2, crop_name: "Okra", category: "vegetable", category_name: "Vegetable"},
        {crop_type_id: 3, crop_name: "Mango", category: "fruit", category_name: "Fruit"},
        {crop_type_id: 4, crop_name: "Tomato", category: "vegetable", category_name: "Vegetable"},
    ];
    const {page} = await farmsPage({reply: (url) => (url === "/api/farmers/crop-types/" ? {data: types} : null)});
    buttons(page, "farm-list", /^Add crop$/)[0].click();
    await page.settle();
    const groups = page.byId("crop-form").elements.crop_type_id.children;
    assert.deepEqual(groups.map((group) => [group.label, group.children.map((option) => option.textContent)]), [
        ["Fruit", ["Mango"]],
        ["Grain", ["Rice"]],
        ["Herbs", ["Basil"]],
        ["Vegetable", ["Okra", "Tomato"]],
    ]);
});

test("Add crop shows the chosen crop type's Reference Price before a Listing exists, as a reference and not a set price (capstone ticket 33)", async () => {
    const reference = {low: "40.00", high: "55.00", market: "Balintawak Market", observed_on: "2027-03-01", source: "DA Bantay Presyo", is_old: true};
    const types = [
        {crop_type_id: 2, crop_name: "Okra", category: "vegetable", reference_price: reference},
        {crop_type_id: 5, crop_name: "Rice", category: "grain", reference_price: null},
    ];
    const {page} = await farmsPage({reply: (url) => (url === "/api/farmers/crop-types/" ? {data: types} : null)});
    buttons(page, "farm-list", /^Add crop$/)[0].click();
    await page.settle();
    const form = page.byId("crop-form");
    const select = form.elements.crop_type_id;
    const shown = form.querySelector("[data-crop-reference]");
    const choose = (id) => { select.value = id; select.listeners.change.forEach((listener) => listener({})); };
    choose("2");
    assert.equal(shown.textContent, "Reference price: ₱40.00–₱55.00 per kg at Balintawak Market on Mar 1, 2027 (DA Bantay Presyo; old). A reference, not a set price.");
    assert.equal(shown.hidden, false);
    choose("5");
    assert.equal(shown.textContent, "", "none recorded for Rice");
    assert.equal(shown.hidden, true);
});

test("Add crop refuses a missing price next to its field", async () => {
    const {page, sent} = await farmsPage({reply: (url) => (url === "/api/farmers/crop-types/" ? {data: [{crop_type_id: 2, crop_name: "Okra", category: "vegetable"}]} : null)});
    buttons(page, "farm-list", /^Add crop$/)[0].click();
    await page.settle();
    const e = page.byId("crop-form").elements;
    e.title.value = "Okra";
    e.available_stock_kg.value = "50";
    e.price_per_kg.value = "";
    await page.byId("crop-form").listeners.submit[0]({preventDefault() {}});
    await page.settle();
    assert.equal(page.byId("crop-form").querySelector('[data-error-for="price_per_kg"]').textContent, "Enter the price per kg.");
    assert.equal(sent("POST", /listings/).length, 0);
});

for (const [what, setup, open, pattern] of [
    ["the crop photo", {listings: [{...TOMATO, image_url: "/crop.jpg"}]}, (page, card) => buttons(page, card, /^Remove crop photo$/)[0], /Tomato/],
    ["the farm photo", {farms: [{...FARM, photo_url: "/farm.jpg"}]}, (page) => buttons(page, "farm-list", /^Remove farm photo$/)[0], /Dela Cruz Farm/],
]) {
    test(`removing ${what} asks first in a red dialog that names it, and removes nothing when kept`, async () => {
        const {page, asked, sent} = await farmsPage({...setup, answer: false});
        open(page, cropCard(page, "Tomato")).click();
        await page.settle();
        assert.equal(asked.length, 1);
        assert.match(asked[0].title, pattern);
        assert.equal(asked[0].tone, "danger");
        assert.equal(sent("DELETE", /photo/).length, 0);
        const yes = await farmsPage({...setup, answer: true});
        open(yes.page, cropCard(yes.page, "Tomato")).click();
        await yes.page.settle();
        assert.equal(yes.sent("DELETE", /photo\/$/).length, 1);
    });
}

test("deleting an expense or a growth photo asks first in a red dialog", async () => {
    const expense = {expense_id: 3, tag: "Fertiliser", amount: "250.00", expense_date: "2026-12-01"};
    const photo = {photo_id: 8, stage: "growing", stage_label: "Growing", taken_on: "2026-12-01", caption: "", photo_url: "/p.jpg"};
    const {page, asked, sent} = await farmsPage({
        answer: false,
        reply: (url) => {
            if (url.endsWith("/expenses/")) return {data: [expense]};
            if (url.endsWith("/stage-photos/")) return {data: [photo]};
            return null;
        },
    });
    const card = cropCard(page, "Tomato");
    buttons(page, card, /^Operating expenses$/)[0].click();
    await page.settle();
    buttons(page, "expenses-list", /^Delete$/)[0].click();
    await page.settle();
    buttons(page, card, /^Growth photos$/)[0].click();
    await page.settle();
    buttons(page, "photos-gallery", /^Delete$/)[0].click();
    await page.settle();
    assert.equal(asked.length, 2);
    assert.match(asked[0].title, /Fertiliser/);
    assert.match(asked[1].title, /Tomato/);
    assert.ok(asked.every((options) => options.tone === "danger"));
    assert.equal(sent("DELETE", /./).length, 0);
});

test("the crop calendar never sends a delivery date", async () => {
    const {page, sent} = await farmsPage();
    const card = cropCard(page, "Tomato");
    buttons(page, card, /^Add crop calendar$/)[0].click();
    const e = page.byId("calendar-form").elements;
    e.harvesting_start.value = "2027-01-10";
    e.harvesting_end.value = "2027-01-20";
    await page.byId("calendar-form").listeners.submit[0]({preventDefault() {}});
    await page.settle();
    const patch = sent("PATCH", /\/calendar\/$/);
    assert.equal(patch.length, 1);
    assert.equal("delivery_date" in bodyOf(patch[0]), false);
    assert.equal(bodyOf(patch[0]).harvesting_end, "2027-01-20");
});

test("the crop calendar shows the regional crop calendar of the crop type as a reference, never a guarantee (capstone ticket 08)", async () => {
    const seasons = {crop_type_id: 3, crop_name: "Tomato", disclaimer: "Typical seasons in Central Luzon, for planning only: not a guarantee of yield.", seasons: [
        {season_id: 1, area: "Pampanga", note: "Dry season", summary: "Tomato is usually harvested in Pampanga from January to April.", availability: "Usually available from January to May (Pampanga)."},
    ]};
    const {page, sent} = await farmsPage({reply: (url) => (url === "/api/farmers/crop-types/3/calendar/" ? {data: seasons} : null)});
    buttons(page, cropCard(page, "Tomato"), /^Add crop calendar$/)[0].click();
    await page.settle();
    assert.equal(sent("GET", /\/crop-types\/3\/calendar\/$/).length, 1);
    assert.equal(page.find("calendar-reference", /^Tomato is usually harvested in Pampanga from January to April\. Usually available from January to May \(Pampanga\)\. Dry season$/).length, 1);
    assert.equal(page.find("calendar-reference", /^Typical seasons in Central Luzon, for planning only: not a guarantee of yield\.$/).length, 1);
    assert.equal(page.byId("calendar-reference").hidden, false);
    const none = await farmsPage({reply: (url) => (url === "/api/farmers/crop-types/3/calendar/" ? {data: {...seasons, seasons: []}} : null)});
    buttons(none.page, cropCard(none.page, "Tomato"), /^Add crop calendar$/)[0].click();
    await none.page.settle();
    assert.equal(none.page.byId("calendar-reference").hidden, true, "nothing to show without seasons");
});

test("a Farm shows its size in the Farmer's unit, or says it isn't set", async () => {
    const {page} = await farmsPage({farms: [FARM, {...FARM, farm_id: 2, farm_name: null, farm_size_hectares: "0.00"}]});
    assert.equal(page.find("farm-list", /^2\.5 ha · Sitio Malinis, Sapangbato, City of Angeles, Pampanga$/).length, 1);
    assert.equal(page.find("farm-list", /^Size not set · /).length, 1);
    assert.equal(page.find("farm-list", /^Farm 2$/).length, 1);
});
