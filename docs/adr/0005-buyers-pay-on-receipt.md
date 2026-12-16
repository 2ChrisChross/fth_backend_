# Buyers pay on receipt, and Payouts come only from what they pay

A Buyer's Payment is requested only once the produce has reached them: when the Order is Arrived, or Picked Up for a Buyer Pickup. Paying is their confirmation of receipt, and a reported problem is settled by Staff before the Payment is requested. Farm to Home still collects each Payment and splits it into Payouts (ADR 0002), but it pays out only what the Buyer has paid. If a Buyer never pays, the Farmer and the Mover are not paid either; Buyer Strikes, a Buyer's visible record and Verified-only Buyers are what keep that risk low. We chose this because paying first meant refunding whenever an Order failed before arrival, and the refund for a Delivery no Mover chose ended up charged to a Farmer who had done nothing wrong. With nothing paid before receipt, an Order that fails early has nothing to refund and nobody to charge, and v3 has no refunds at all.

## Considered Options

- **Pay first (the original v3 design).** The Buyer pays on acceptance and Farm to Home holds the money. This guarantees the Farmer and the Mover are paid, but every failure before arrival needs a refund and a rule for who bears it. Rejected after review, because those rules kept landing on whoever had already been paid.
- **Pay on receipt, with Farm to Home guaranteeing every Payout.** Farmers and Movers carry no risk, but Farm to Home pays out money it may never collect. That would strain its cash flow, and it complicates the legal opinion on handling others' money (ticket 16).
- **Pay on receipt, guaranteeing only the Mover's Delivery Fee.** A middle ground, rejected for consistency: the Farmer chose to accept the Buyer and the Mover chose the Delivery, so both share the same risk.
