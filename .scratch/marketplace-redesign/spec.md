# Marketplace redesign

Status: ready-for-agent

Turns the design settled in the domain interview of 2026-12-15 into working code. The language is defined in [GLOSSARY.md](../../GLOSSARY.md). The decisions that are hard to reverse are in [docs/adr/](../../docs/adr/):

- 0001: Verification Codes are mailed on paper.
- 0002: Farm to Home collects each Payment and splits it into Payouts.
- 0003: road distance comes from OpenRouteService.
- 0004: Delivery Fees come from a Staff-maintained Rate Card.
- 0005: Buyers pay on receipt, and Payouts come only from what they pay (ticket 25).

## Goals

- **Accounts:** an Account is Verified as a whole and has its own phone number. Logistics is renamed **Mover** everywhere.
- **Orders:** a Buyer proposes an Order at an Agreed Price, and the Farmer accepts or declines it. Preorders are allowed on Crops that aren't harvested yet.
- **Money:** the Buyer pays one Payment covering the produce and the Delivery Fee. Farm to Home sends Payouts to the Farmer, and to the Mover (or the Farmer) who carried the Order.
- **Delivery:** whoever carries an Order is decided by Buyer Pickup, by the Farmer delivering, or by a Mover choosing an Open Delivery.

## Constraints

- The new Order flow ships as **v3 endpoints**. The current `orders/` and `v2/orders/` endpoints keep working until the mobile apps move to v3, and are retired in a later piece of work.
- Real Payments stay switched off until the legal opinion (ticket 16) is in. Until then, everything runs against the Xendit sandbox behind Farm to Home's own payment layer.
- Every change also updates `docs/ARCHITECTURE.md`, `docs/CHANGELOG.md` and `API_GUIDE.md`.

## Out of scope

- How Farm to Home earns money (service fees, commission). Deferred until the system is built.
- Retiring the v1/v2 order endpoints.

## Tickets

See `issues/`. They are numbered in dependency order, and each one lists its blockers.
