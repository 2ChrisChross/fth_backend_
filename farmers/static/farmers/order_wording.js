(() => {
    "use strict";
    // What the Farmer is told when accepting an Order. The Buyer pays on
    // receipt (ADR 0005): once the Order has arrived, or once they collect it.
    const PAYS = "pays once they have the produce";

    function acceptHint(order, calendar) {
        if (!order.is_preorder) return `Stock is held for the Buyer, who ${PAYS}.`;
        let hint = "This is a Preorder: no stock is held now. The Pickup Date must fall within your harvesting window.";
        if (calendar && calendar.harvesting_start && calendar.harvesting_end) {
            hint += ` Harvest: ${calendar.harvesting_start} to ${calendar.harvesting_end}.`;
        }
        return hint;
    }

    const accepted = (order) => `Order #${order.order_id} accepted. The Buyer ${PAYS}.`;

    window.farmerOrderWording = {acceptHint, accepted};
})();
