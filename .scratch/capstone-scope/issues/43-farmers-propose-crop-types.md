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

**Status:** ready-for-agent

- [ ] Model: proposal state on Crop Type (or an equivalent), the proposer, the reason, the decider and time; existing Crop Types are approved; migration
- [ ] Farmer API: propose (with duplicate and alias check, and the 5-waiting limit), list own proposals, use a waiting one on own Farm; listing refused until approved
- [ ] Staff: queue, approve (with shelf life), reject (with reason), match (moves Crops, adds a Crop Alias); permission as for managing Crop Types; audit log
- [ ] Notifications for each decision (app, and SMS for SMS-only Farmers), catalogue texts of 160 characters or fewer
- [ ] Hidden from everyone but the proposer while waiting or rejected, proved by tests at the crop-types, browse, listing and SMS seams
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, dashboard/ADMIN_GUIDE.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md ("Proposed Crop Type")

## Comments
