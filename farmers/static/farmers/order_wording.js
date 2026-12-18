(() => {
    "use strict";
    // What the Farmer is told when accepting an Order. The Buyer pays on
    // receipt (ADR 0005): once the Order has arrived, or once they collect it.
    // Dates read through the shared format helper (format.js loads first).
    const PAYS = "pays once they have the produce";
    // The Buyer by their Business where the Order carries it (ticket 18).
    const buyer = (order) => order.buyer_name || "the Buyer";

    function acceptHint(order, calendar) {
        if (!order.is_preorder) return `Stock is held for ${buyer(order)}, who ${PAYS}.`;
        let hint = "This is a Preorder: no stock is held now. The Pickup Date must fall within your harvesting window.";
        if (calendar && calendar.harvesting_start && calendar.harvesting_end) {
            const date = window.fthFormat.date;
            hint += ` Harvest: ${date(calendar.harvesting_start)} to ${date(calendar.harvesting_end)}.`;
        }
        return hint;
    }

    const accepted = (order) => `Order #${order.order_id} accepted. ${order.buyer_name || "The Buyer"} ${PAYS}.`;

    window.farmerOrderWording = {acceptHint, accepted};
})();
