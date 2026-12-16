# 26: Preorders take their stock at harvest

**What to build:** When a Farmer enters harvested stock for a Crop with accepted Preorders, those Preorders are taken from that stock first, so ordinary Orders can only buy what is left.

Today, accepting a Preorder holds no stock. Once the Farmer enters stock, the Listing stops being a Preorder Listing, and nothing subtracts the accepted Preorders. For example: 100 kg expected and 80 kg preordered. The Farmer then enters 100 kg, and ordinary Orders can still buy all 100 kg, so 180 kg is sold against 100 kg. (Found in the 2026-12-16 review of ticket 11.)

If the harvest is smaller than the accepted Preorders, the stock goes to zero, and the Farmer and Staff are alerted to settle the shortfall by hand. This is a default chosen when writing the ticket; change it here if you want a different rule.

**Blocked by:** None (can start immediately). This holds whether or not ticket 25 changes when Preorders are paid.

**Status:** ready-for-agent

- [ ] Entering or editing stock on a Crop with accepted Preorders takes their quantity from it exactly once, even when stock is edited again or two edits happen at once.
- [ ] Ordinary Orders can only take the stock left after the Preorders.
- [ ] A Preorder cancelled or declined after its stock was taken returns that quantity to the Crop.
- [ ] A harvest smaller than the accepted Preorders never makes stock negative, and alerts the Farmer and Staff.
- [ ] A test reproduces the 100 kg / 80 kg / 100 kg case and shows that it can no longer oversell.

## Comments
