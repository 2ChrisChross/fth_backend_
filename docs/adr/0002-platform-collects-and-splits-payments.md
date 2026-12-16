# Farm to Home collects each Payment and splits it into Payouts

A Buyer makes one Payment per Order (the produce at the Agreed Price plus the Delivery Fee), and pays it to Farm to Home, not to the Farmer or the Mover. Farm to Home then sends each of them a Payout. Only the platform holding the money can refund a cancelled Order, confirm payment without relying on anyone's word, and stop the Mover depending on the Farmer to be paid.

## Considered Options

- **Buyer pays the Farmer's own GCash directly, and the system records the reference number once the Farmer confirms it.** Simple, with no gateway or licensing work, but the system can't refund. It also means either two transfers per Order, or the Mover waiting on the Farmer for their share. Chosen first, then dropped during design.

## Later changes

- ADR 0005 (2026-12-17): the Buyer now pays on receipt, so v3 has no refunds. The other reasons above still hold: confirming payment without relying on anyone's word, and the Mover not depending on the Farmer to be paid.
