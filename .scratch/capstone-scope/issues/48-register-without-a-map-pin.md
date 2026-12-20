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

**Status:** resolved (branch cap-48-no-map-pin)

- [x] Registration accepts no pin on every path; Region III place still required
- [x] Portal: skip after ~10 s or on error, plus "Can't use the map?"
- [x] Add a pin later: Account holder (portal + API) and Staff (audited)
- [x] Holds: Farm listing, Business delivery quote (Buyer Pickup allowed), Mover distance; clear messages
- [x] Reminders: notification, portal banner, Staff "No map pin" marker
- [x] Tests at the agreed seams; docs (API_GUIDE, MOBILE_API_CHANGELOG, ADMIN_GUIDE, ARCHITECTURE, CHANGELOG, GLOSSARY if needed)

## Comments

**2026-12-20, agent:** built on branch `cap-48-no-map-pin`. Decisions:
- **One way to say "no pin":** an explicit boolean next to the pin field.
  Address objects (Buyer, Mover, web `address-check/`) take `"no_pin": true`
  inside the address; the Farmer's flat fields take `personal_no_pin` /
  `farm_no_pin`. A missing pin without the flag is refused as before, and a
  pin with it is refused ("Send a map pin or no_pin, not both."), so an app
  can't skip by accident. The skipped pin is stored as `""`. No migration.
- **"No pin"** is anything `shared.routing.parse_gps` can't read, so older
  rows holding region text ("Region III", from V1 and Register a Farmer) are
  treated the same, and their Farms can't be listed until pinned. Staff
  "Register a Farmer" has no map, so it has no skip to add; Staff add the
  pin afterwards on the Farmer page.
- **Adding later:** `GET/POST {role}/map-pins/` for the holder (adds only to
  an address with no pin; the pin must fall in the address's own barangay,
  town and province), and `/dashboard/map-pins/<address_id>/` for Staff with
  `manage_dashboard_records` or `register_farmers`, reason required, audited
  `MAP_PIN_ADDED`. Adding a Farm later (`v2/farms/`) still needs a pin.
- **Holds:** listing (active Listing created or turned on; a hidden one may
  be created; SMS `LIST` refused before any code), Delivery Fee (`route_for`
  checks Farm then Business; Buyer Pickup untouched), Mover distance filters
  (Open Deliveries still list). Routing already refuses an address without a
  pin; the Suggested Stop Order, Ready Loads and road matrix only see
  Deliveries, which always have both pins; Consolidation Groups and Shared
  pickup use town and province. Nothing guesses a point.
- **Reminder:** one `map_pin.missing` per Account, from
  `mark_contacts_verified` (every verification path). Texted only to
  SMS-only Farmers and only when a Farm needs the pin.
- **Portal:** "Can't use the map?" is always under the pin; the panel opens
  by itself after 10 s without a map or on a map error. The picker now fills
  its lists even when the map can't be drawn, so the place can still be
  chosen.
- **Existing tests changed** (they listed a Farm with no pin, or proposed a
  Delivery for a Buyer with no Business, which the old fake router let
  through): the Farm fixtures in `farmers/test_crop_types.py`
  (`farmer_client`), `farmers/test_marketplace.py` and
  `farmers/test_sms_listings.py` now have pins; `businesses/test_buyer_record.py`
  and `payments/test_payment_window.py` give the second Buyer a pinned
  Business (`give_business` in `businesses/test_orders_v3.py`);
  `shared/test_sms_only_texts.py` `FARMER_KINDS` gains `map_pin.missing`.
- **Found, not changed:** the demo seed's Farm "Dela Cruz Farm" is stored in
  Sapangbato but its pin resolves to Sta. Teresita, so a pin added at that
  point would be refused as in another barangay.
