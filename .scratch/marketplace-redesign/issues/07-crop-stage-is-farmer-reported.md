# 07: Crop Stage is what the Farmer reports

**What to build:** A Crop's Crop Stage is always the stage the Farmer planned or reported: Land Preparation, Planting, Growing, Harvesting, Packing, Ready for Delivery or Delivered. Nothing works out "Delivered" from a date passing anymore, and the extra "Scheduled" and "Awaiting planting" stages go.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The dashboard and the Farmer API show only the seven Crop Stages.
- [x] A Crop whose dates have passed keeps the stage the Farmer reported.
- [x] Ready for Delivery and Delivered can be set by the Farmer.
- [x] Tests cover a Crop with past dates and a Crop with no reported stage.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 07" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
