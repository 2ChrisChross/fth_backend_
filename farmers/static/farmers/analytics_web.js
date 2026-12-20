(() => {
    "use strict";
    // The Farmer's Analytics on Home (capstone tickets 04, 26): GET
    // /api/farmers/analytics/ for the range in #analytics-form (empty: the
    // last 90 days), drawn as totals, a column per month for revenue and a
    // table per Crop. Every number also has a text form: the column's label,
    // and the months table under "Each month as a table".
    const API = "/api/farmers/analytics/";
    const format = window.fthFormat;
    const form = document.getElementById("analytics-form");
    const STATUS_WORDS = {
        proposed: "Proposed", accepted: "Accepted", picked_up: "Picked Up", arrived: "Arrived", completed: "Completed",
        declined: "Declined", withdrawn: "Withdrawn", lapsed: "Lapsed", cancelled: "Cancelled", unpaid: "Unpaid",
    };

    const node = (tag, text, className) => {
        const element = document.createElement(tag);
        if (text !== undefined && text !== null) element.textContent = text;
        if (className) element.className = className;
        return element;
    };
    const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
    // "2026-11" as "Nov 2026".
    function monthName(month) {
        const [year, number] = month.split("-").map(Number);
        return new Intl.DateTimeFormat("en-US", {timeZone: "UTC", month: "short", year: "numeric"}).format(new Date(Date.UTC(year, number - 1, 1)));
    }
    // "2 Completed, 1 Cancelled": the statuses that have Orders, in flow order.
    function statusLine(byStatus) {
        const parts = Object.keys(STATUS_WORDS).filter((status) => byStatus[status]).map((status) => `${byStatus[status]} ${STATUS_WORDS[status]}`);
        return parts.join(", ");
    }

    function tile(value, label) {
        const box = node("div", undefined, "farmer-home-total");
        box.append(node("strong", value), node("span", label));
        return box;
    }
    function renderTotals(data) {
        const totals = data.totals;
        const box = document.getElementById("analytics-totals");
        box.replaceChildren(
            tile(format.money(totals.revenue), "Revenue from Completed Orders"),
            tile(format.weight(totals.kg_sold), "Sold"),
            tile(format.money(totals.estimated_revenue), "Estimated, from Orders under way"),
            tile(String(data.active_listings), data.active_listings === 1 ? "Active Listing" : "Active Listings"),
        );
        const lines = [`${format.date(data.from)} to ${format.date(data.to)}: ${plural(totals.orders, "Order")}${totals.orders ? ` (${statusLine(totals.orders_by_status)})` : ""}.`];
        const pre = totals.preorders;
        if (pre.orders) lines.push(`Includes ${plural(pre.orders, "Preorder")}: ${format.money(pre.revenue)} revenue, ${format.money(pre.estimated_revenue)} estimated.`);
        document.getElementById("analytics-summary").textContent = lines.join(" ");
    }

    // One column per month, from a single baseline; the tallest is labelled,
    // every column says its month and amount on hover and to a screen reader.
    function renderMonths(months) {
        const chart = document.getElementById("analytics-months");
        const table = document.getElementById("analytics-months-table");
        chart.replaceChildren();
        table.replaceChildren();
        const top = Math.max(0, ...months.map((month) => Number(month.revenue)));
        months.forEach((month) => {
            const amount = Number(month.revenue);
            const name = monthName(month.month);
            const said = `${name}: ${format.money(month.revenue)} revenue`;
            const column = node("li", undefined, "farmer-analytics-month");
            column.setAttribute("aria-label", said);
            column.setAttribute("title", `${said}, ${format.weight(month.kg_sold)} sold, ${format.money(month.estimated_revenue)} estimated`);
            const bar = node("span", undefined, "farmer-analytics-bar");
            bar.style.height = top > 0 ? `${Math.max(amount > 0 ? 2 : 0, Math.round((amount / top) * 100))}%` : "0%";
            const value = node("span", top > 0 && amount === top ? format.money(month.revenue) : "", "farmer-analytics-value");
            const plot = node("span", undefined, "farmer-analytics-plot");
            plot.append(value, bar);
            // "Nov" over "2026", so narrow columns never run into each other.
            const label = node("span", undefined, "farmer-analytics-label");
            const [short, year] = name.split(" ");
            label.append(node("span", short), node("span", year, "farmer-analytics-year"));
            column.append(plot, label);
            chart.append(column);

            const row = node("tr");
            row.append(node("th", name), node("td", String(month.orders)), node("td", format.weight(month.kg_sold)), node("td", format.money(month.revenue)), node("td", format.money(month.estimated_revenue)));
            table.append(row);
        });
        // With nothing Completed there is nothing to draw: say so instead.
        chart.hidden = top === 0;
        document.getElementById("analytics-months-none").hidden = top > 0;
    }

    function renderCrops(crops) {
        const body = document.getElementById("analytics-crops");
        body.replaceChildren();
        if (!crops.length) {
            const row = node("tr");
            const cell = node("td", "No Listings or Orders in this range.", "farmer-home-none");
            cell.setAttribute("colspan", "6");
            row.append(cell);
            body.append(row);
            return;
        }
        crops.forEach((crop) => {
            const row = node("tr");
            const name = node("th");
            name.setAttribute("scope", "row");
            const names = node("span", undefined, "farmer-analytics-crop");
            names.append(node("span", crop.crop_name, "farmer-home-title"));
            if (crop.farm_name) names.append(node("span", crop.farm_name, "farmer-home-sub"));
            name.append(names);
            const orders = crop.preorders.orders ? `${crop.orders} (${plural(crop.preorders.orders, "Preorder")})` : String(crop.orders);
            row.append(name, node("td", String(crop.active_listings)), node("td", orders), node("td", format.weight(crop.kg_sold)), node("td", format.money(crop.revenue)), node("td", format.money(crop.estimated_revenue)));
            body.append(row);
        });
    }

    function render(data) {
        renderTotals(data);
        renderMonths(data.by_month);
        renderCrops(data.by_crop);
    }

    async function load() {
        const params = new URLSearchParams();
        ["from", "to"].forEach((name) => { const value = form.elements[name].value; if (value) params.set(name, value); });
        const query = params.toString();
        const result = await portal.api(query ? `${API}?${query}` : API);
        const problem = document.getElementById("analytics-error");
        if (!result.ok) {
            problem.textContent = portal.flatten(result.data || {}) || "Your analytics could not be loaded.";
            return;
        }
        problem.textContent = "";
        render(result.data);
    }

    form.addEventListener("submit", (event) => { event.preventDefault(); load(); });
    function onView() {
        const view = location.hash.slice(1).split("/")[0] || "home";
        if (view === "home" && portal.hasSession()) load();
    }
    window.addEventListener("hashchange", onView);
    onView();
    window.farmerAnalytics = {render, monthName};
})();
