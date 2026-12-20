# Consolidation Groups are suggested from area and shelf life, worked out when asked, and chosen whole by Movers

The paper's Logistics 3 and Bulk Buyer 5 ask the system to consolidate small Deliveries into fuller loads. The owner decided (spec Decisions, 2026-12-20) that consolidation is suggested, never imposed: Pickup Dates, Strike rules and choosing a single Open Delivery stay as they are, and a Mover may take a whole group as one job (capstone ticket 10).

The rule lives in one pure module, `movers/consolidation.py`. Two Open Deliveries can share a **Consolidation Group** when:

- their **drop-off area** is the same: the same town and province of the Business address, or, when the address names no town and province, the same Business;
- their **pickups are in the same province**, or, when the pickup address names no province, at the same pickup place. A Delivery with no pickup address never groups;
- all the group's **Pickup Dates fall within its window**: the latest minus the earliest is less than the window's days. The window is 3 days, or the shortest shelf life (the Crop Type's `base_shelf_life_days`) among the group's Crops if that is shorter. An unknown or zero shelf life does not count. So a 3-day window takes Monday to Wednesday, and a Crop that keeps one day only groups with pickups on its own day.

Place names compare without case or extra spaces. Within one area the Deliveries are taken in Pickup Date order (then Order number): each joins the open group while every date still fits the window (a short shelf life joining narrows it), otherwise it starts the next group. A group needs at least two Deliveries; one that fits none stays a single Open Delivery. Groups are listed soonest first.

Groups are **worked out from the current Open Deliveries every time they are asked for**, never stored, so they cannot go stale when an Order is accepted, chosen, given back or withdrawn. A Mover chooses a group by sending its `order_ids`. The server locks those Orders in Order number order, checks that each is still an Open Delivery and that together they still make one group (`one_group`: any Deliveries that fit one area and window, even if the list cut them differently), then chooses each with the single-choice `choose()`, in one transaction: all or none. If another Mover chose one first, nothing is chosen and the 409 names the Orders no longer open. The Deliveries chosen together share a `chosen_group` key, so the Buyer can still see that their Order travels with others (a count only).

## Considered Options

- **Storing groups and updating them on every Order change.** Groups could carry ids and history, but every accept, choose, release, withdraw and lapse would have to keep them right, and a missed path leaves a wrong group on screen. Working them out is cheap at pilot volume.
- **Straight-line or road distance between Farms instead of the province.** Closer to how far a truck goes, but it needs a pin on every Farm and either a router call per pair (ADR 0003, ADR 0006) or a straight line that is a guess across rivers and mountains. The province is what Movers in Central Luzon already plan by; the Suggested Stop Order (ADR 0007) then orders the stops by road.
- **An optimal partition** (the fewest groups or the fullest loads). Better loads in odd cases, but it can change a whole area's groups when one Delivery arrives, which makes the suggestion hard to trust. The greedy cut in date order is predictable and the Mover still decides.
- **Imposing groups (only the whole group can be chosen).** Fuller trucks, but it changes the paper's rule that a Mover chooses what to carry and would strand Deliveries no Mover wants together. Rejected by the owner.

## Consequences

- The window is an estimate (Delimitation 6): it is labelled a suggestion on the Mover's page, and `window_days` is given with each group.
- Working out groups reads every Open Delivery and its Business address (one lookup per Delivery). Fine at pilot volume; a busy region would want the areas denormalised or cached.
- A group only forms from Open Deliveries. Once some are chosen one by one, the rest regroup without them.
- `GET open-deliveries/groups/` is not narrowed by the Mover's filters (capstone ticket 09); the filters apply to the single list.
