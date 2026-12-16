# User flows

One Mermaid diagram per file (`.mmd`), so each can be pasted on its own into a
Mermaid viewer. Every file was checked with the Mermaid 11 parser.

| File | Module |
|---|---|
| [00-overview.mmd](00-overview.mmd) | All modules, and how an Order moves between them |
| [01-accounts-and-access.mmd](01-accounts-and-access.mmd) | Registration, Staff review, Verification Codes, sign-in, reapply, recovery, phone change |
| [02-farmer-farms-crops-listings.mmd](02-farmer-farms-crops-listings.mmd) | Farms, crops, calendars and Crop Stage, expenses and pricing, photos, who delivers, Preorders |
| [03-buyer-marketplace-and-orders.mmd](03-buyer-marketplace-and-orders.mmd) | Marketplace, proposing with a quote, delivery, paying on receipt or reporting a problem, unchosen choice |
| [04-farmer-orders.mmd](04-farmer-orders.mmd) | Accept or decline, carrying an Order yourself, Buyer Pickup, Farmer Payouts |
| [05-mover-deliveries-and-trips.mmd](05-mover-deliveries-and-trips.mmd) | Vehicles and Drivers, Open Deliveries, Trips, give back and Strikes, older v1 trips |
| [06-payments-payouts-refunds.mmd](06-payments-payouts-refunds.mmd) | GCash payments, Payouts, Payout numbers; no refunds (a Payment on a closed Order is flagged for Staff) |
| [07-staff-dashboard.mmd](07-staff-dashboard.mmd) | Every Staff dashboard page and its actions |
| [08-messages-and-notifications.mmd](08-messages-and-notifications.mmd) | Conversations, notifications and email, mock buyers |
| [09-legacy-v1-v2-reservations.mmd](09-legacy-v1-v2-reservations.mmd) | Older reservations still used by the mobile apps |
| [10-scheduled-jobs.mmd](10-scheduled-jobs.mmd) | `process_order_deadlines`, every 15 minutes |

Update the matching diagram when a flow changes; [ARCHITECTURE.md](../ARCHITECTURE.md)
remains the detailed reference.
