// The server's own Orders, for the portal JavaScript tests (architecture
// ticket 01): businesses/test_order_fixtures.py writes orders_v3.json from
// the real projections, and fails when the server's output changes, so the
// tests and the server can't drift.
//
//   const {NOW, fixture, actions} = require("../shared/test_data/fixtures.js");
//   fixture("arrived", "buyer")        // the Buyer's v3 Order, as the API sends it
//   fixture("accepted", "mover")       // an Open Delivery, as the Mover sees it
//   actions("paying", "buyer")         // just its Available Actions
//
// A test that needs a name or an amount of its own spreads the fixture:
// {...fixture("arrived", "buyer"), crop_name: "Rice"}.
const fs = require("node:fs");
const path = require("node:path");

const DATA = JSON.parse(fs.readFileSync(path.join(__dirname, "orders_v3.json"), "utf8"));
// Wednesday 16 December 2026, 6 PM in Manila: every fixture time is set
// from it.
const NOW = Date.parse(DATA.now);

function fixture(name, role) {
    const order = DATA.orders[name];
    if (!order || !order[role]) throw new Error(`No ${role} fixture "${name}"`);
    return JSON.parse(JSON.stringify(order[role]));
}
const actions = (name, role) => fixture(name, role).actions;

module.exports = {NOW, fixture, actions, names: Object.keys(DATA.orders)};
