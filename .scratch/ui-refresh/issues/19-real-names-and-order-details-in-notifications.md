# 19: Real names and Order details in Notifications and Orders

**What to build:** Notifications and the Orders pages talk about people by name instead of by role, and every Order notification shows what the Order is about right now. The owner wants it to "feel more human", especially on the Buyer side.

Names (owner's decisions, 2026-12-18):
- A **Farmer** is named "<first> <last> of <Farm name>", e.g. "Ana Dela Cruz of Dela Cruz Farm accepted your order of 20 kg of Tomato". Where a sentence names the Farm separately, the person's name alone may read better; use judgement and keep it short.
- A **Buyer** is named by their **Business** name, e.g. "Reyes Grocery".
- A **Mover** is named by the Mover's name, e.g. "Bautista Hauling".
- Each side sees the others' names: Buyers see the Farmer and Mover; Farmers see the Buyer and Mover; Movers see the Buyer and Farmer. Nobody is called by their own name ("you").
- Fallback when a name is missing: the next most specific name (e.g. Farm name for a Farmer without a first/last name), then the role word as today. Never a username.

Order details under each Order notification (today's page layout stays: the prototype on `prototype/notifications-look` settled that "Now · Today's page" is the look; A/B/C were not chosen):
- the Farm and its place ("Dela Cruz Farm · Arayat, Pampanga");
- price and total as that viewer sees it (₱ per kg, total; a Mover sees their Delivery Fee);
- Pickup Date and how it travels ("Bautista Hauling delivers" / "You collect it at the Farm");
- the Order's current stage as a small status label (e.g. "Ready to pay"), from the Order as it is now, so an old notification never misleads.
These come from the Order as it is now, so they also show on notifications written before this change.

Orders pages: replace role words with names where a person is meant: e.g. "Message Ana" instead of "Message Farmer", timeline "Accepted · Ana Dela Cruz", "Bautista Hauling will carry it".

**Blocked by:** None (can start immediately).

**Status:** resolved (merge 0accb00)

- [x] New notification titles/bodies (and their emails) name the other parties as above, in every portal
- [x] Missing names fall back as above; never a username
- [x] Each Order notification shows Farm + place, price and total for that viewer, Pickup Date + travel, and the current stage label
- [x] Orders pages (Buyer, Farmer, Mover) name people instead of roles in buttons, timeline and headlines
- [x] The Notifications page keeps today's look; phone stays short (details on one or two lines)
- [x] Tests at the highest seam (notification API output, view-model output); demo flows still 21/21
- [x] ARCHITECTURE and CHANGELOG updated
