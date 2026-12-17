(() => {
    "use strict";
    // The Farms page's "For sale" form for one Listing: stock, price per kg
    // and Listed/Hidden, saved through the existing Listing update.

    // Checks what the Farmer typed against the Listing as it is. Returns
    // {errors, body}: errors keyed by the field they belong next to, and the
    // update to send (null when there are errors).
    // The server's limit for both fields (12 digits, 2 of them decimals).
    const MAX = 9999999999.99;

    // The problem with one typed amount, or "" when it is fine.
    function problem(value, missing, negative) {
        if (value === "") return missing;
        if (/^-\d*\.?\d+$/.test(value)) return negative;
        if (!/^(\d+\.?\d*|\.\d+)$/.test(value)) return "Enter a number, like 25 or 12.50.";
        if (/\.\d{3,}$/.test(value)) return "Use at most two decimal places.";
        if (Number(value) > MAX) return "That is too large.";
        return "";
    }

    // Only changed fields are sent: entering stock again would let accepted
    // Preorders take from it again (the server's Preorder stock rules).
    // `values.title` (the name Buyers see) and `values.delivers` (the Farmer
    // delivers) are optional; left out, they are not checked or sent.
    function check(values, listing) {
        const stock = values.stock.trim();
        const price = values.price.trim();
        const title = values.title === undefined ? undefined : values.title.trim();
        const errors = {};
        const stockProblem = problem(stock, "Enter the stock in kg.", "Stock can't be negative.");
        const priceProblem = problem(price, "Enter the price per kg.", "Price can't be negative.");
        if (title === "") errors.title = "Enter the name Buyers see.";
        if (stockProblem) errors.available_stock_kg = stockProblem;
        if (priceProblem) errors.price_per_kg = priceProblem;
        if (Object.keys(errors).length) return {errors, body: null};
        const body = {};
        if (title !== undefined && title !== listing.title) body.title = title;
        if (Number(stock) !== Number(listing.available_stock_kg)) body.available_stock_kg = stock;
        if (Number(price) !== Number(listing.price_per_kg)) body.price_per_kg = price;
        if (values.listed !== Boolean(listing.is_active)) body.is_active = values.listed;
        if (values.delivers !== undefined && values.delivers !== Boolean(listing.farmer_delivers)) {
            body.farmer_delivers = values.delivers;
        }
        return {errors, body};
    }

    // What the Farmer is told after saving. Mirrors which Listed Listings the
    // Marketplace shows: those with a crop calendar and either stock, or an
    // expected quantity and harvest dates (a Preorder).
    function savedNote(listing, calendar) {
        if (!listing.is_active) return "Saved. Buyers don't see it until you tick Listed.";
        if (!listing.calendar_id) return "Saved. Buyers see it once you add a crop calendar.";
        if (Number(listing.available_stock_kg) > 0) return "Saved. Buyers see it on the Marketplace.";
        const preorder = calendar && Number(calendar.expected_quantity_kg) > 0
            && calendar.harvesting_start && calendar.harvesting_end;
        return preorder
            ? "Saved. Buyers see it on the Marketplace as a Preorder."
            : "Saved. Buyers see it once it has stock, or an expected quantity and harvest dates for Preorders.";
    }

    window.listingSale = {check, savedNote};
})();
