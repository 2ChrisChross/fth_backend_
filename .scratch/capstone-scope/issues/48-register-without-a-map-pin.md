# 48: Register without a map pin when the map won't load

**Source:** Owner, 2026-12-20: "Allow registration without a map pin when the map won't load", after the UI/UX research (`.scratch/capstone-scope/ui-ux-research.md`, "Changes worth making…" item 15: a Farmer on weak data whose map won't load is left typing latitude and longitude). Owner's decisions the same day:
- **When:** the skip appears by itself when the map has not loaded within about 10 seconds or errors, and a small "Can't use the map?" link is always there (a map that loads but is too hard to use).
- **Who pins later:** the person, reminded in the app to add it when their signal is better, **or Staff** from the dashboard (e.g. after a phone call). Staff may approve an Account without a pin.
- **Until pinned, only what needs a distance is held back:** a Farm without a pin cannot be listed yet; a Business without one gets no delivery quote but can use Buyer Pickup; a Mover without one is not sorted or filtered by distance. Everything else works, with an "Add your map pin" reminder.

**What to build:**
- Every registration path that asks for a pin (Farmer owner address and Farm, Buyer Business, Mover Manager address; v3/shared registration, the web portals, Staff "Register a Farmer"; the older v1/v2 Farmer paths if they require one) accepts a missing pin when the request says so (e.g. `"pin": null` / an explicit "no pin" flag; choose one, consistent across paths). Province, town and barangay stay required and checked against Region III.
- A pin can be added later: by the Account holder (an endpoint or the existing address edit, through the portal and the API) and by Staff on the Account and Farm pages (audited, with a reason).
- The holds above, enforced by the server with clear messages that say how to fix it ("Add a map pin to this Farm before listing it."). Find every place that needs a distance: Delivery Fee quotes, Orders, Open Delivery distance filters and sorting, Consolidation Groups, Shared pickup, routing and Suggested Stop Order, Ready Loads. Nothing may guess a straight line or a default point.
- "Add your map pin" reminders: an in-app notification (and SMS only for SMS-only Farmers, if a Farm needs it), a banner in the portals, and a Staff dashboard marker ("No map pin") in the queues and Account pages.
- API_GUIDE and MOBILE_API_CHANGELOG: the apps must offer the skip and the later "Add map pin" screen.

**Blocked by:** 46 (house number and street optional) touches the same registration forms; build on top of it.

**Status:** ready-for-agent (after 46 merges)

- [ ] Registration accepts no pin on every path; Region III place still required
- [ ] Portal: skip after ~10 s or on error, plus "Can't use the map?"
- [ ] Add a pin later: Account holder (portal + API) and Staff (audited)
- [ ] Holds: Farm listing, Business delivery quote (Buyer Pickup allowed), Mover distance; clear messages
- [ ] Reminders: notification, portal banner, Staff "No map pin" marker
- [ ] Tests at the agreed seams; docs (API_GUIDE, MOBILE_API_CHANGELOG, ADMIN_GUIDE, ARCHITECTURE, CHANGELOG, GLOSSARY if needed)

## Comments
