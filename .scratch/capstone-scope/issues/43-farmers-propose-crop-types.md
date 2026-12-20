# 43: Farmers propose new Crop Types, Staff decide

**Source:** Owner, 2026-12-20: "allowing the farmers to add more crop types to their own app that would have to be verified by the staff". Decisions taken the same day: farm use only while waiting; Staff can approve, reject, or match to an existing Crop Type.

**What to build:**

**Farmer (app API):**
- A Farmer can propose a Crop Type: a name and a Produce Category from the active categories. It is a **Proposed Crop Type** until Staff decide.
- If the name already matches a Crop Type or a Crop Alias (case and outer spaces ignored), the proposal is refused and the existing Crop Type is returned, so the app can offer it instead.
- At most 5 proposals waiting per Farmer.
- While it waits, only the Farmer who proposed it sees it. They can use it on their own Farm: add a Crop, crop calendar entries, expenses and photos. **They can't list it on the marketplace** until Staff approve it. The listing endpoints refuse with a clear message.
- The Farmer can see their proposals and each one's state: waiting, approved, rejected with the reason, or matched to an existing Crop Type.
- The Farmer is told about the decision by in-app notification, and by SMS if the Farmer is SMS-only, through the existing notification kinds.

**Staff (dashboard):**
- A queue of Proposed Crop Types on (or next to) the Crop types page, for whoever may manage Crop Types today. It shows the name, category, proposer and how many Crops use it.
- **Approve:** Staff confirm or change the name and category, and set the shelf life (the suggested shelf life from ticket 24 is shown). It becomes an ordinary Crop Type that every Farmer and Buyer sees.
- **Reject:** with a reason the Farmer sees. The Farmer's Crops keep it, but it can never be listed; the Farmer can change the Crop to another Crop Type.
- **Match** to an existing Crop Type, e.g. "Kamatis" = Tomato. The Farmer's Crops move to that Crop Type, the proposed name becomes a **Crop Alias** of it (unless that would clash), and the proposal is closed.
- Each decision is recorded (who, when) in the audit log as other Staff decisions are.

**Hidden everywhere else while waiting or rejected:** the crop-types endpoints for other Farmers, Buyer browse and filters, marketplace listings, reference prices, regional calendar, analytics, SMS crop-name lookup (except the proposer's own), Mover screens and the Staff pages that list Crop Types for Staff to manage. **Audit every `CropType` query** (see `farmers/`, `businesses/`, `dashboard/`, `movers/`, `shared/`) so none shows a waiting or rejected one by mistake. A Crop Type with no Produce Category already cannot be listed (GLOSSARY "Crop Type"): reuse that gate where it fits.

**Not in this ticket:** proposing by SMS.

**Blocked by:** none

**Status:** resolved (branch cap-43-crop-type-proposals)

- [x] Model: proposal state on Crop Type (or an equivalent), the proposer, the reason, the decider and time; existing Crop Types are approved; migration
- [x] Farmer API: propose (with duplicate and alias check, and the 5-waiting limit), list own proposals, use a waiting one on own Farm; listing refused until approved
- [x] Staff: queue, approve (with shelf life), reject (with reason), match (moves Crops, adds a Crop Alias); permission as for managing Crop Types; audit log
- [x] Notifications for each decision (app, and SMS for SMS-only Farmers), catalogue texts of 160 characters or fewer
- [x] Hidden from everyone but the proposer while waiting or rejected, proved by tests at the crop-types, browse, listing and SMS seams
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md ("Proposed Crop Type")

## Comments

2026-12-20, agent: built test-first on `cap-43-crop-type-proposals` (migration `farmers.0025_crop_type_proposals`). Decisions taken where the ticket left room:

- **Model:** the state lives on `CROP_TYPES` (`proposal_status` `approved` / `waiting` / `rejected` / `matched`, `proposed_by`, `proposed_name`, `proposed_at`, `decided_by`, `decided_at`, `rejection_reason`, `matched_to`), not a separate table, because Crops point at Crop Types. Every existing row is `approved` (column default). A matched proposal's row is kept, with no Crops, so the Farmer still sees it in their list.
- **Visibility:** `CropType.objects.approved()` and `.visible_to(farmer)`; every `CropType` query in farmers/, businesses/, dashboard/, movers/ and shared/ now uses one of them (movers/ had none of its own; it reads crop types only through Orders, which a proposal can never have). The Farmers filter on the Staff Farmers page also lists approved ones only. The Produce Category "crop types" count and its delete check still count proposals, since a proposal holds its category.
- **Duplicate check:** against the crop types the Farmer sees (approved, and their own waiting or rejected) and the Crop Aliases of those, answered `409` with the crop type. Another Farmer's proposal is neither returned nor a clash (two Farmers may propose the same name; Staff approve one and match the other). Proposing a name again that the Farmer already proposed, even rejected, returns their own proposal.
- **Name length:** 1 to 60 characters, the Crop Alias length, so a match can keep the name as an alias.
- **Rejected:** not in `GET crop-types/` and not usable for new Crops; existing Crops keep it.
- **Farm use:** the API had no way to add a Crop without a Listing, so I added `POST crops/` (farm, crop type, batch; no stock or price), `PATCH crops/{id}/` (crop type only, and only while the Crop has never had a Listing) and `GET`/`PATCH crops/{id}/calendar/` (the Crop's latest calendar, the one a later Listing copies; copied first when a Listing or Order item uses it). Photos already worked on any own Crop. These three are not gated by Ratings Due (they start no business).
- **Expenses not added:** expenses belong to a Listing (they feed break-even pricing), so a Crop of a waiting crop type has none until it is listed. Left as ARCHITECTURE §20 gap 40 for the owner to decide.
- **Staff:** only a waiting proposal is decided, and a decision is final. Approve needs an active category and a name no approved crop type or Crop Alias has (else "match it instead"); shelf life 1-365 or blank as on the page. Reject needs a reason, at most 500 characters. Match is to an approved crop type; the alias is the proposed name in lower case, skipped if a crop type or alias already has it. Audit entries `CROP_TYPE_APPROVED` / `_REJECTED` / `_MATCHED` name the Farmer as the account. The queue is a card on the Crop types page only (not in Needs attention).
- **Freshness:** approving or matching doesn't recompute a harvest already recorded, as for any shelf-life change.
- **Notifications:** three kinds, `crop_type.approved`, `crop_type.rejected`, `crop_type.matched`, in-app with no email. As SMS kinds they are Farmer-only and off by default, so SMS-only Farmers get them (every kind on) and app Farmers only if they turn them on. Texts fit 160 characters with the longest values.

