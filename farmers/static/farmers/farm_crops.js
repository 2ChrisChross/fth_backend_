(() => {
    "use strict";
    // What the Farms page says about Farms, Crops and Listings (UI refresh
    // ticket 10). Pure: it turns API data into the words the page draws.
    // Loads after shared/format.js.

    const SQUARE_METERS = {hectare: 10000, square_meter: 1, square_yard: 0.83612736};
    const UNIT_NAMES = {hectare: "ha", square_meter: "m²", square_yard: "sq yd"};
    const CROP_STAGES = {
        land_preparation: "Land preparation",
        planting: "Planting",
        growing: "Growing",
        harvesting: "Harvesting",
        packing: "Packing",
        ready_for_delivery: "Ready for delivery",
        delivered: "Delivered",
    };
    const format = () => window.fthFormat;

    // The Listings grouped into their Crops, in the order the Crops first
    // appear. A Crop holds the stock; its Listings offer it at a price.
    function group(listings) {
        const crops = new Map();
        listings.forEach((listing) => {
            if (!crops.has(listing.crop_id)) {
                crops.set(listing.crop_id, {
                    crop_id: listing.crop_id,
                    farm_id: listing.farm_id,
                    name: listing.crop_name || listing.title || "Crop",
                    batch: listing.batch_number || "",
                    stock: listing.available_stock_kg,
                    image_url: listing.image_url || null,
                    freshness: listing.freshness || null,
                    listings: [],
                });
            }
            crops.get(listing.crop_id).listings.push(listing);
        });
        return [...crops.values()];
    }

    function stock(crop) {
        return Number(crop.stock) > 0 ? `${format().weight(crop.stock)} in stock` : "No stock yet";
    }

    // A Farm's size in the Farmer's unit, or "" when it isn't on file.
    function area(hectares, unit) {
        const chosen = SQUARE_METERS[unit] ? unit : "hectare";
        const value = (Number(hectares) * 10000) / SQUARE_METERS[chosen];
        if (!(value > 0)) return "";
        return `${format().number(value)} ${UNIT_NAMES[chosen]}`;
    }

    const place = (address) => format().place(address);

    function range(start, end) {
        const day = (value) => format().date(value);
        if (start && end && start !== end) return `${day(start)} – ${day(end)}`;
        return day(start || end);
    }

    // The crop calendar in a few rows; none when nothing is set.
    function calendarRows(calendar) {
        if (!calendar) return [];
        const rows = [];
        if (calendar.planting_start || calendar.planting_end) {
            rows.push(["Planting", range(calendar.planting_start, calendar.planting_end)]);
        }
        if (calendar.harvesting_start || calendar.harvesting_end) {
            rows.push(["Harvest", range(calendar.harvesting_start, calendar.harvesting_end)]);
        }
        if (Number(calendar.expected_quantity_kg) > 0) {
            rows.push(["Expected", format().weight(calendar.expected_quantity_kg)]);
        }
        if (calendar.crop_stage) rows.push(["Crop Stage", CROP_STAGES[calendar.crop_stage] || calendar.crop_stage]);
        return rows;
    }

    // A crop type's regional crop calendar as lines to show beside a
    // Listing's own calendar (capstone ticket 08), or [] when it has no
    // seasons. The disclaimer always comes last: never a guarantee.
    function regionalLines(calendar) {
        if (!calendar || !(calendar.seasons || []).length) return [];
        const lines = calendar.seasons.map((season) => [season.summary, season.availability, season.note].filter(Boolean).join(" "));
        return [...lines, calendar.disclaimer];
    }

    // The latest Reference Price in one line (capstone ticket 03), or ""
    // when Staff recorded none: a reference, never a set price.
    function reference(price) {
        if (!price) return "";
        const range = price.low === price.high ? format().money(price.low) : `${format().money(price.low)}–${format().money(price.high)}`;
        const day = format().date(price.observed_on);
        return `Reference price: ${range} per kg at ${price.market} on ${day} (${price.source}${price.is_old ? "; old" : ""}). A reference, not a set price.`;
    }

    // The suggested price in one line, and the price to apply (null when
    // there is none yet), with the Reference Price beside it. `pricing` is
    // the Listing's pricing, or null when it could not be loaded.
    function suggestion(pricing) {
        if (!pricing) return {line: "", price: null, reference: ""};
        const referenceLine = reference(pricing.reference_price);
        if (pricing.unavailable_reason === "no_expenses") {
            return {line: "No suggested price yet: add your operating expenses (under More).", price: null, reference: referenceLine};
        }
        if (pricing.unavailable_reason === "missing_quantity") {
            return {line: "No suggested price yet: set the expected harvest in the crop calendar.", price: null, reference: referenceLine};
        }
        const price = pricing.suggested_price_per_kg;
        return {
            line: `Suggested ${format().money(price)} per kg: your costs per expected kg, plus your ${format().money(pricing.markup_per_kg)} markup.`,
            price,
            reference: referenceLine,
        };
    }

    // The harvest's Freshness in one line (capstone ticket 01), or "" with
    // none; a harvest past its best-before day is no longer offered to Buyers.
    function freshness(crop) {
        if (!crop.freshness) return "";
        const line = format().freshness(crop.freshness);
        return crop.freshness.level === "past" ? `${line}. Buyers no longer see this stock.` : line;
    }

    // The crop types for the Add crop picker, grouped by Produce Category
    // (capstone tickets 05 and 25): Staff keep the categories, so each group
    // is named as crop-types/ names it, and the groups go by that name.
    function cropTypeGroups(types) {
        const groups = new Map();
        types.forEach((type) => {
            if (!groups.has(type.category)) groups.set(type.category, {label: type.category_name || type.category, types: []});
            groups.get(type.category).types.push(type);
        });
        return [...groups.values()].sort((a, b) => a.label.localeCompare(b.label));
    }

    window.farmCrops = {group, stock, area, place, calendarRows, suggestion, reference, regionalLines, freshness, cropTypeGroups, CROP_STAGES, SQUARE_METERS, UNIT_NAMES};
})();
