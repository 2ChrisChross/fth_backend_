# 04: Farm name on every Order (server)

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The Buyer and the Farmer see which Farm each Order comes from: every v3 Order the server sends includes its Farm's name. Look D needs it on every row and in the detail.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The v3 Order data for Buyers and Farmers includes the Farm's name
- [ ] Existing fields are unchanged (the field is additive)
- [ ] The mobile API changelog records the new field
- [ ] Django tests cover the field for a delivered Order and a Buyer Pickup
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
