# UI/UX guidance for Farm to Home: apps, portals, Staff dashboard and the code letter

Research for the mobile developers, the web portals (`*/templates/`, `*/static/`), the Staff dashboard and ticket 45 (the printed code letter). The users are Farmers in Central Luzon, many of them older and rural, on low-end Android phones with patchy data, some on SMS only. Buyers' Businesses, Movers and Staff are the other users.

Every web source was checked on 2026-12-20 with web search and fetch, by research helpers working for this note. Each source lists what was actually read. Where a page loads only with JavaScript, refused the fetch, or could be seen only as a search-result summary, this file says so. "Abstract only" means the paper itself was not read. "Not found" means no primary source was found. The repository findings come from reading the templates and CSS on branch `fth-web-v3` the same day. Colour contrast was computed with the WCAG 2.2 relative-luminance formula; the script is in the scratchpad. Two helpers warned that some quotes came through a summarising fetch tool. The GOV.UK, Carbon, MoJ and Notify quotes in particular should be checked against the live page before they go into the paper verbatim.

## Answer

**The web portals already meet most of the WCAG 2.2 AA baseline that matters here.**
- Every text colour pair in `shared/static/shared/look.css` passes 4.5:1. The lowest is the Farmer accent on its soft tint, at 4.66:1.
- Typed text is 16 px, buttons and links are at least 44 px tall, focus is a 3 px outline, and status messages use `role="status"`.
- Freshness and ETA are always labelled as estimates.

**The gaps are mostly in forms, in readiness for Filipino and Kapampangan, and in a few dashboard habits:**
1. **Field borders are nearly invisible.** Input, select and checkbox-group borders (`--fth-grey-line` `#d0d5dd`) have 1.47:1 against white, where WCAG 1.4.11 asks 3:1. Borders of `#7d8696` or darker fix it.
2. **Error messages are generic, and there is no error summary.** Registration says "Fill this in." or "Choose one.", or shows the browser's own message. GOV.UK says to name the field ("Enter your last name") and to show a linked error summary at the top.
3. **The Verification Code field cuts pasted codes.** It has `maxlength="9"`, while the server accepts up to 32 characters (`CODE_INPUT_MAX_LENGTH`). A pasted "AB CD EF GH" is silently cut short. It also gives no hint of the format. WCAG 3.3.8 requires that a code can be pasted, and that it is not split into one box per character.
4. **Some fields use the wrong input type.** Date of birth is a calendar picker (`type="date"`); GOV.UK wants three fields for memorable dates. Money, kilograms and farm sizes use `type="number"`, which GOV.UK advises against.
5. **Nothing is ready for translation.** No template uses `{% translate %}`, no Python string uses `gettext`, `<html lang="en">` is hard-coded, and `format.js` hard-codes `"en-US"` and the English words "Today", "Tomorrow", "kg", "h" and "min". Django ships no Filipino translation, and CLDR has no Kapampangan locale. Both will be our own work. Short English labels can grow 200–300% in translation.
6. **The rating screen is acceptable but should be tuned.** Regulators accept a blocking prompt when it offers a real, permanent "No". The screen has one: Skip, which is final. It becomes manipulative through repeated prompts after a choice, visual steering toward one answer, or guilt framing (FTC, OECD, EU DSA recital 67).
   - The web skip confirmation steers toward "Rate now": it is the filled main button, and the text says "we really appreciate them".
   - It never says that a skip can't be undone, which the API changelog asks for.
   - The mobile "Later" reopens the screen at every opening.
7. **Staff see too many confirmation dialogs.** 27 of the dashboard's 42 confirmation dialogs guard ordinary, non-destructive actions ("Add a crop type?"). Apple, MoJ and Carbon all say to confirm only actions that can't easily be undone. Deleting a Farmer, the one irreversible action, gets the same one-click dialog as adding a crop type.
8. **The code alphabet avoids the worst confusions.** `shared/verification_codes.py` uses `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`, which has no 0, O, 1 or I. It keeps L and U, which Crockford's Base32 drops, and the pairs S/5, Z/2 and B/8, which depend on the typeface.
   - The letter should print the code large, in a monospace face that keeps these shapes apart, as two groups of four ("ABCD-EFGH").
   - It should say that codes never use the letters O or I or the numbers 0 or 1.
   - Body text should be 12 pt at minimum, ideally 14 pt (UKAAF).

**For the mobile apps, the evidence on low-end phones and low-literacy users is consistent:**
- Flat menus, one task per screen, icons always with words, numbers instead of typed text, a person to call, large spaced targets, and tap rather than swipe (Medhi et al. 2011, with 30 participants in Bohol; JMIR review 2023).
- Read from local data when offline, queue writes, an app under about 40 MB, and cold start under 5 s (Android Go and vitals).
- Ask for notification permission when it makes sense, never at first launch (Android docs).
- Older users matter for literacy: functional literacy falls to 57.8% at age 60–64, against 70.8% nationally (PSA 2024 FLEMMS).

## 1. Accessibility baseline: WCAG 2.2 AA

WCAG 2.2 has been a W3C Recommendation since 12 December 2024 [1]. Its Group Note on applying it outside the web, WCAG2ICT, says 2.5.8 "applies directly as written" to software. It also says CSS pixels become platform units: "density-independent pixels (dp) for Android", "points (pt) for iOS" [6]. So the same numbers bind the mobile apps: 24 CSS px means 24 dp.

### The criteria that matter most here

| SC | Level | Requirement (key phrase) | Where it bites in Farm to Home |
|---|---|---|---|
| 1.3.5 Identify Input Purpose | AA | input purpose "can be programmatically determined" (`autocomplete`) [1][5] | Registration and sign-in fields. **Met:** `autocomplete` is set on name, username, phone, password and birthday (`shared/templates/shared/registration/_account.html`). |
| 1.4.1 Use of Color | A | colour not "the only visual means" [1] | Order tracker, badges. **Met:** tracker steps use fill, outline, bold text and hidden words for each state (`shared/static/shared/orders_list.js`, `STATE_WORDS`). |
| 1.4.3 Contrast (Minimum) | AA | "at least 4.5:1"; large text 3:1, large being "18 point or 14 point bold", about 24 px or 18.5 px bold [4] | **Met** for every token pair (table below). |
| 1.4.4 Resize Text | AA | resizable "up to 200 percent without loss of content or functionality" [1] | On Android, text must scale with the system font size up to 200% (Android 14, nonlinear) [12]. |
| 1.4.10 Reflow | AA | content at "320 CSS pixels" wide without two-way scrolling [5] | Staff tables. **Met on phones:** tables become stacked cards under 720 px (`dashboard/static/dashboard/staff.css`). |
| 1.4.11 Non-text Contrast | AA | "at least 3:1 against adjacent color(s)" for "Visual information required to identify user interface components and states" [1][5] | **Missed:** field borders are 1.47:1 (table below). |
| 1.4.12 Text Spacing | AA | still works at 1.5× line height, 0.12 em letter spacing and more [5] | Not tested. Fixed-height chips (`.fth-count` 22 px, `.fth-orders-menu-count` 24 px) could clip. **Not verified.** |
| 2.4.7 Focus Visible | AA | focus indicator visible [1] | **Met:** `.fth :focus-visible { outline: 3px solid var(--fth-accent) }`. The ring has at least 4.83:1 against every page tint. |
| 2.4.11 Focus Not Obscured (Minimum) | AA | focused item "not entirely hidden due to author-created content" [1] | The sticky top bar and fixed bottom tab bar (`look.css`) could cover a focused field on a phone. **Not tested.** |
| 2.5.3 Label in Name | A | the accessible name "contains the text that is presented visually" [1] | Icon-plus-word buttons. Keep the visible word inside the `aria-label`. The bell uses `aria-label="{{ frame.bell.label }}"`; check that it starts with the word shown, if any. |
| 2.5.8 Target Size (Minimum) | AA | "at least 24 by 24 CSS pixels", except for the spacing, equivalent, inline, user-agent and essential cases [2] | **Mostly met** (target list below). The Staff column-resize handle is 10 px wide. |
| 2.5.5 Target Size (Enhanced) | AAA | "at least 44 by 44 CSS pixels" [2] | The portals' own goal (`--fth-tap: 44px`, spec story 5). Android asks for 48 dp [9][11]. |
| 3.1.1 / 3.1.2 Language of Page / Parts | A / AA | language "can be programmatically determined" [1] | `lang="en"` is hard-coded in `shared/templates/shared/frame.html`, `registration/base.html` and `sign_in.html`. It must follow the chosen language, and each Kapampangan or Filipino passage on an English page needs its own `lang`. CLDR has no `pam` locale, but `lang="pam"` is still a valid ISO 639 tag. |
| 3.2.6 Consistent Help | A | help repeated across pages appears "in the same order relative to other page content" [1][5] | `shared/templates/shared/_contact.html` appears only on the sign-in page, so the criterion isn't yet triggered. COGA [8] and Medhi [77] both ask for help on every screen. Putting it in the frame, in one fixed place, satisfies both. |
| 3.3.1 Error Identification | A | the item in error is "identified and the error is described to the user in text" [1] | **Met in part:** registration errors sit next to their fields with `aria-invalid` and `aria-describedby` (`shared/static/shared/registration.js`). But the messages are generic (§3). |
| 3.3.2 Labels or Instructions | A | labels or instructions "when content requires user input" [1] | The Verification Code field has a label but no format instruction (§3). |
| 3.3.3 Error Suggestion | AA | suggestions "are provided to the user" [1] | "Fill this in." suggests nothing; the browser's `validationMessage` varies by browser and language. |
| 3.3.4 Error Prevention (Legal, Financial, Data) | AA | for "legal commitments or financial transactions": reversible, checked, or "reviewing, confirming, and correcting" [5] | Proposing and accepting Orders, Pay, and the Payout number change. The Propose dialog's receipt and the Payout number confirmation (spec stories 44 and 75) meet the "review and confirm" option. |
| 3.3.7 Redundant Entry | A | already-entered information "auto-populated, or available for the user to select" [5] | Registration's Farm address can be the same as the home address; offer "Same as where I live". **Not verified** whether the form does. |
| 3.3.8 Accessible Authentication (Minimum) | AA | no "cognitive function test" in authentication unless helped. Transcription counts: "it must be possible for a user to at least paste the code" [3] | Entering the mailed Verification Code (§3). |
| 4.1.3 Status Messages | AA | status messages announced "without receiving focus" [5] | **Met:** results use `role="status"` throughout (`[data-result]`, `[data-form-result]`, `[data-due-result]`). |

On 3.3.8, the Understanding doc [3] does not discuss codes sent **by letter**. Its definition of a cognitive function test includes "transcription, such as typing in characters". Its remedy is to allow pasting and autofill, and it says one box per digit fails ("trying to paste the entire code only fills in one digit"). It also says the criterion "does not cover creation of a username or initiation of an account". Whether a first-time Verification Code counts as initiating an account is our reading, not the doc's. A Farmer recovery code is clearly authentication of an existing user, so build to the stricter reading.

### Colour contrast of the CSS token pairs (measured)

Source: `shared/static/shared/look.css` tokens; the four portal accents; `dashboard/static/dashboard/staff.css`; `shared/static/shared/orders_list.css`.

| Pair | Ratio | Needs | Result |
|---|---|---|---|
| Ink `#1f2328` on white | 15.80:1 | 4.5 | Pass |
| Muted `#5b6370` on white / on the page tints | 6.06:1 / 5.62–5.69:1 | 4.5 | Pass |
| Red `#b42318` on white / on red-soft | 6.57 / 6.05:1 | 4.5 | Pass |
| Amber `#b54708` on white / on amber-soft | 5.43 / 5.20:1 | 4.5 | Pass |
| Green `#067647` on white / on green-soft | 5.69 / 5.40:1 | 4.5 | Pass |
| Grey `#5d6675` on grey-soft (ended badge) | 5.26:1 | 4.5 | Pass |
| White on Farmer `#287c39` / Buyer `#a84300` / Mover `#1d5fa8` / Staff `#1f3a68` (primary buttons) | 5.21 / 6.06 / 6.45 / 11.27:1 | 4.5 | Pass |
| Accent on accent-soft (current menu item): Farmer / Buyer / Mover / Staff | 4.66 / 5.43 / 5.60 / 9.67:1 | 4.5 | Pass (Farmer is closest to the line) |
| White on red (`is-danger-solid`) | 6.57:1 | 4.5 | Pass |
| Staff table header: muted on grey-soft (13 px bold) | 5.50:1 | 4.5 | Pass |
| Orders note `#7a2e0e` on amber-soft | 9.05:1 | 4.5 | Pass |
| **Field border `--fth-grey-line` `#d0d5dd` on white** (inputs, selects, tracker circles, the dashed empty state) | **1.47:1** | 3.0 | **Fail** where the border is the only edge of a field |
| Card line `#e3e6ea` on white | 1.25:1 | 3.0 | Decorative, so not required |
| Danger-button border `#fecdca` on white | 1.42:1 | 3.0 | Fine: the red text (6.57:1) identifies the button |

Darker borders that reach 3:1 against white and every page tint: `#7d8696` (3.67:1 on white, at least 3.40:1 on the tints) or `#667085` (4.97:1). `#8a94a3` reaches only 2.85:1 on the Farmer page tint. Fields sit on white cards, so their only edge is the border; that is why 1.4.11 applies. That last step is our reading of "required to identify user interface components"; the Understanding page's discussion of text-field borders was not opened.

### Touch targets in the portals (measured from the CSS)

| Element | Size | 2.5.8 (24 px) | Own goal (44 px) / Android 48 dp |
|---|---|---|---|
| `.fth-btn` (all buttons) | min-height 44 px | Pass | 44 met; under 48 dp |
| `.fth-close`, `.staff-message-close`, `.fth-bell` | 44 × 44 | Pass | 44 met |
| Bottom tabs `.fth-tab` | min-height 56 px, width one-fifth of the screen | Pass | Met |
| Menu items `.fth-nav-item` | 44 px; **40 px** in the Staff sidebar on a computer (`staff.css` line 37) | Pass | Staff sidebar is under the 44 goal (computer only) |
| "More" items | 48 px | Pass | Met |
| Links in Staff tables | 12 px padding top and bottom, taken back by margin | Pass | About 44 |
| Checkboxes and radios | 20–22 px (`staff.css`, `buyer_look.css`, `account.css`) | Pass only through the label: each sits inside a `<label>`, which makes the text tappable too | OK where wrapped; check each one |
| **Column-resize handle** `.column-resize` | **10 px wide** (`dashboard/static/dashboard/accounts.css`) | **Likely fail.** None of the exceptions clearly applies; the keyboard arrows are not a pointer alternative | Computer only (hidden under 720 px) |
| Pagination links | min-height 44 px | Pass | Met |

The column-resize handle is a drag. WCAG 2.2 also has 2.5.7 Dragging Movements (AA), which needs a single-pointer alternative. The Understanding page for 2.5.7 was **not opened**, so this is flagged, not confirmed. A "Width: narrow / normal / wide" choice in the Columns menu would satisfy both criteria.

### Text sizes

- **Body and fields:** 16 px. Small text is 14 px; tiny text is 12 px.
- **Where 12 px is used:** bottom-tab labels, menu group headings, counts, the portal name under the brand, the uppercase field labels on stacked Staff cards, and tracker days.
- **What the rules say:** WCAG sets no minimum size. Android says "Don't make the body size any smaller than 12 sp" [10]. Apple's iOS default is 17 pt, with a minimum of 11 pt [13]. Older readers prefer larger text, but "bigger may not always mean better" [81].
- **Recommendation:** raise the tab labels, and the uppercase labels on the phone cards, to 13–14 px. Those are what Farmers read most on a phone. This is our inference from [7][80][81], not a rule.

## 2. Older and low-literacy users on low-end phones

### Who the users are (statistics)

| Fact | Figure | Source |
|---|---|---|
| Basic literacy, age 5+, Philippines / Central Luzon | 90.0% / **92.8%** (highest region) | PSA 2024 FLEMMS [56] |
| Functional literacy, age 10–64, Philippines / Central Luzon | 70.8% / **73.0%** (read from the Figure 4 bar) | [56] |
| Functional literacy at 60–64 / 50–59 | **57.8%** / 63.7% (peak 78.3% at 20–24) | [56] |
| Basic literacy at 60+ | 76.2% | [56] |
| Internet users, 2019, Philippines; urban / rural | 47%; 57% / 36% | DICT NICTHS 2019 via PIDS [59] |
| Internet penetration, Central Luzon, 2019 | "over 60%" | [59] |
| Own a cellphone, 2019, all / 55+ / little or no schooling | 75% / 59% / 46% | [59] |
| Households with home internet, 2019, urban / rural | 18% overall; 24% / 11% | [59] |
| Top device and place for going online | "Cellphone", "In mobility" | DICT deck for ITU, 2020 [60] |
| Internet use, age 15–64, Jul–Sep 2024 | 78.2% | News report of PSA FLEMMS [57]; **PSA page not opened** |
| Farmers and fisherfolk aged 50+ | "Nearly three-fifths" | PIDS DP 2023-29 [85] (not peer-reviewed) |
| Farmers who get farm information by SMS / internet | 9.3% / under 5% (DA 2021 baseline) | [85] |
| Users of PhilRice apps | 55–62% aged 21–40; 69–75% college graduates; "Many older farmers are being assisted by younger household members" | [85] |
| Average farmer age | DA official: "went down to 49 to 50 years old" from 57 | Manila Bulletin, 2024 [61]; **not a PSA census figure; the PSA page returned 403** |

The DICT survey teaches one wording lesson: it "Used the term 'cellphone' rather than 'mobile telephone' since this is a more familiar term in the Philippines" [60]. Our forms say "Mobile number"; the Glossary should decide whether to keep it.

### What the research says

| Finding | Source (what was read) | Implication for Farm to Home |
|---|---|---|
| Of 90 low-literacy users (30 in Bohol), 56 couldn't navigate hierarchical menus and 48 didn't understand scrollbars. No one finished a task in a text UI without training. A graphical UI with voice reached 100% (slower). A live operator cut entry errors from about 4.5% to 0.45%. In the Philippines texting was preferred: "a one-minute call was 7 times more expensive than texting" | Medhi et al. 2011, full text [76] | Flat menus and one task per screen. Main actions above the fold. Numbers and pictures instead of typing. A "call or text a person" fallback. SMS receipts mostly in numbers |
| "Avoid text (but using numbers may be okay)". Semi-abstract pictures beat abstract icons; a "house" icon was misread. Voice on every element; help on every screen. "even a single icon missing voice annotation… causes confusion" | Medhi, Sagar, Toyama 2006, full text [77] | Photos of produce with a short label. Test icon meanings with local Farmers. If audio is added, add it everywhere. Help in the same place on every screen |
| Keypad input beat speech, 74% vs 61% task completion, most of all for less-educated users | Patel et al. 2009, full text [78] | For any phone or IVR channel, use "press 1" before speech. In the app, big numbered choices |
| Farmers wanted content by crop, not by time. 65% wanted answers from staff only. Traffic "dropped dramatically" when staff stopped answering | Patel et al. 2010, full text [79] | Organise by crop or category. Show Staff involvement (Verified badges, moderated Ratings) |
| Golden rules: simplify; enlarge controls and the space between them. A safe exit on every screen. "Favor control tapping over gesture interactions". "Show clear feedback after control tapping". Longer timeouts | Gomez-Hernandez et al. 2023 (JMIR), full text [80] | Large spaced targets with labels. No swipe-only actions (Unsend by long-press needs a menu alternative). A confirmation screen after each Listing or Order. Long session and code timeouts |
| Uptake of Rice Crop Manager in the Philippines was "far less than expected". Barriers: "lack of resources of farmers and poor internet connectivity" | Manalo et al. 2022, abstract only [83] | Offline-first, light data use |
| Technology anxiety shaped attitudes; available technical support reduced it | Contillo & Tiongco 2019, abstract only [84] | Forgiving flows (drafts, undo, confirmations) and a visible support contact |
| AgriDoc was "tedious… considerable demands on amount and accuracy of data entry… displays were typically in English". Rice Crop Manager is "relatively simple… with SMS advisories available in Filipino" | PIDS DP 2023-29, full text, not peer-reviewed [85] | Minimal typing (pick lists, defaults). Filipino UI and texts |
| A phone owned by the Nueva Ecija onion farmer (or spouse) went with 6–7% higher prices; a child's phone showed no effect. Phones were used to call and text traders | Lee & Bellemare 2013; working paper full text, journal abstract [82] | The Farmer's own number and SMS stay first-class. A child's smartphone is no substitute |
| SMS price information alone had no significant price effect in India; Esoko participants in Ghana got about 7–10% more | Fafchamps & Minten 2012 (abstract plus J-PAL summary) [86]; Courtois & Subervie 2015 (abstract only) [87] | Reference Prices help bargaining when tied to an actual sale, which Farm to Home does. Say plainly that texts are free if they are |
| Trust in government (OR 3.76) and in local institutions outweighed trust in peers; a nearby service point had the largest effect (OR 4.64) | Chen et al. 2021, full text (first part) [88]; China, cross-sectional | Show institutional backing (Staff verification, any LGU, DA or co-op partner). Support onboarding through co-op leaders |
| Older users: reduced contrast sensitivity, reduced dexterity ("difficult to… click small targets"), reduced short-term memory | W3C WAI Older Users [7] | Large targets, high contrast, nothing that relies on memory |
| COGA patterns: "Use Clear Words" (the most common 1,500 words); "Use Icons that Help the User", next to the words; "Provide Feedback" at each step; "Provide Human Help" on each page; "Notify Users of Fees and Charges at the Start of a Task" | W3C COGA Note [8] | Icons with words (already a spec story). The Delivery Fee shown before Propose (already in the Propose receipt). Help in the frame |

### Low-end phones, offline and data (Android docs)

| Target or rule | Figure | Source |
|---|---|---|
| Android Go minimum RAM | 512 MB (8.1–10), 1 GB (11–12), 2 GB (13) | [15] |
| On-device app size for Go devices | "smaller than 40MB" | Build for billions [16] (an older page, written for "≤1GB RAM"; it doesn't match the 2 GB figure above) |
| RAM use (PSS) | "should not exceed 90MB" | [16] |
| Startup | "under 5 seconds" [16]; vitals count a cold start of "5 seconds or longer" as excessive, warm 2 s, hot 1.5 s | [16][18] |
| ANR and crash "bad behavior" | ANR 0.47% of daily users overall, 8% on one device model; crash 1.09% / 8% | [18] |
| Why size matters | "Users often avoid downloading apps that seem too large, particularly in emerging markets… spotty 2G and 3G networks or… data limits" | [17] |
| Data cost | "Data plans in some countries can cost upwards of 10% of a typical user's monthly income"; "Apps that allow users to reduce data use are well received" | [16] |
| Offline | "At a minimum, an offline-first app must be able to perform reads without network access"; "Present users with local data immediately" | [19] |
| Writes | Queued writes "drain the queue with exponential backoff". "Don't retry HTTP requests that are not authorized". Online-only actions like a bank transfer can tell the user they are offline | [19] |
| Background work | WorkManager with network constraints; default backoff exponential, 30 s; expedited work for user-started sends (a chat message, a photo, a payment) | [20] |
| Images | "Your app should not fetch any image more than once". Request images "at the target rendering size". Fetch text before media. Always show a placeholder | [16] |
| Telling people they are offline | "apps shouldn't notify users that connectivity has been lost". Only when "connectivity is essential" for the action | [16] |
| Data Saver | On metered networks with Data Saver on, the system "blocks background data usage"; apps should "limit data usage… even if Data Saver is disabled" | [21] |
| Heavy graphics | "consider reducing or eliminating heavy graphics processing loads, such as animations"; avoid GIFs | [15][16] |
| Permissions on Go | "Don't add any excessive permissions". Use the photo picker (no runtime permission) and `ACTION_IMAGE_CAPTURE` instead of `CAMERA` | [15][23] |

**The web portals on poor connections (measured):**
- **The registration map is heavy and its pin is required.** It loads MapLibre GL (`maplibre-gl.js`, 958,666 bytes raw, about 252 KB gzipped) and vector tiles. `region3_locations.json` adds about 52 KB gzipped. WhiteNoise serves static files compressed.
  - A pin is required to move on (`registration.js`, "Place the pin on the map"). If the map can't load, the only fallback is typing latitude and longitude. That is not realistic for an older Farmer on weak data.
  - Inference: let the barangay choice stand in for the pin, with Staff or the Farmer placing it later. That is a product decision; no source covers it.
- **Network errors don't say what happened.** They mostly read "Could not reach the server." (`ratings.js`, `payout_number.js`, `sms_setting.js`, `ratings_due.js`). They don't say whether the action was saved. `messages.js` does this well: "Check the conversation before sending again." Do the same everywhere money or stock changes.

## 3. Forms and verification flows

### GOV.UK patterns that apply, and where the portals stand

| Topic | GOV.UK guidance [27][28] | Current state (file) | Change |
|---|---|---|---|
| Error wording | "Describe what has happened and tell them how to fix it". Avoid "please", "sorry", "valid/invalid", "oops". Not "This field is required" but "Enter your first name" | `registration.js` `fieldProblem()`: "Fill this in.", "Choose one.", "Choose a file.", else the browser's `validationMessage` | One message per field: "Enter your last name", "Choose your barangay", "Enter a mobile number, like 0917 123 4567". This also prepares for translation, because browser messages follow the browser's language, not ours |
| Error summary | "Always show an error summary… even if there's only one", at the top of `main`, headed "There is a problem", each linked to its field, worded the same | None; the first error field gets focus | Add a summary per registration step; keep the inline messages |
| Validate when | "Do not validate when the user moves away from a field"; always validate on the server too | Validates on Next | Met |
| Page title | Add "Error: " to the start of `<title>` on error | Not done | Add it on registration and sign-in errors |
| Placeholder | "Do not use placeholder text in place of a label, or for hints or examples… it vanishes when the user starts typing" | `placeholder="0917 123 4567"` on every phone field; also "e.g. 120", "e.g. 45.00" on the Farmer's Crop form (`farmers/templates/farmers/dashboard.html`) | Move the examples into `.fth-hint` text |
| Numbers | "Do not use `<input type="number">` unless your user research shows that there's a need for it". Use `inputmode="numeric"` (or decimal) | `type="number"`: farm size, expense amount, expected kg, packing days (`farmers/templates/farmers/dashboard.html`), lat/long (`registration/_pin.html`), Marketplace filters (`businesses/templates/businesses/dashboard.html`). Stock and price on the Crop form already use `type="text" inputmode="decimal"` | Use `type="text" inputmode="decimal"` everywhere, as the Crop form does |
| Prefix/suffix | "Do not rely on prefixes or suffixes alone, because screen readers will not read them out" | Check ₱ and kg next to price and stock fields | Put the unit in the label: "Price per kg (₱)" |
| Phone numbers | "Let users enter phone numbers in whatever format is familiar to them". Allow spaces, hyphens and brackets, and country codes. `autocomplete="tel"`. Say if you need a mobile number | `type="tel" inputmode="tel" autocomplete="tel"`; pattern `\+?[0-9\s().\-]{7,25}`; hint "One Account per number." | Met. The error should give an example: "Enter a mobile number, like 0917 123 4567 or +63 917 123 4567" |
| Dates you know | "Ask for memorable dates, like dates of birth, using the Date input component": 3 fields, day, month, year. Accept month names ("jan"). The year drop-down tested badly | Date of birth is `type="date"` (`registration/_account.html` line 13). On Android this opens a calendar that starts at today, so an older Farmer must page back decades | Three fields (Day, Month, Year) with `inputmode="numeric"`, accepting "Enero" or "Jan" once translated |
| Dates near today | A calendar control suits dates "in the near future or recent past" and where the weekday matters. "Never make a calendar control that depends on JavaScript as the only input option" | Pickup Date, harvest, expense date and calendar stages use native `type="date"` | Fine (native, no JavaScript). Also offer "Today" and "Tomorrow" buttons; GOV.UK suggests relative dates |
| Addresses | Multiple text inputs; only required fields that you truly need; "accept and ignore unwanted characters"; specific errors like "Enter town or city" | Province → Town or city → Barangay selects, plus house number, street and a 4-digit postal code filled from the town (`registration/_pin.html`, `_address.html`) | GOV.UK has **no guidance on hierarchical place pickers**; its address lookup is UK-only. The current cascade fits the PSA place list. Errors should name the level ("Choose your town or city") |
| Names | "A single name field can accommodate the broadest range of name types" | First, middle (optional), last | Filipino names usually have a middle name (often the mother's maiden name), so three fields may fit here. Not researched; leave as is |
| One thing per page | "Start by asking one question per page"; "low-confidence users find them easier to use"; works well on mobile | Registration is 4 steps, each with several fields | Fine for the web. For the Farmer app, go further (§2, Medhi) |
| Progress indicators | GOV.UK research: "Users rarely or never look at the progress indicators"; removing them "made no difference" to completion | "Step 1 of 4" bar | Harmless; don't invest more |
| Buttons | "labelled 'Continue', not 'Next'"; sentence case; prevent double clicks | "Next" (`registration/_nav.html`) | Optional rename to "Continue" |
| Check answers | A check page before the final submit, with a Change link per section | Not present in registration | Worth adding before "Send registration": the documents and pin are costly to redo |
| Plain language | "Plain English is mandatory"; split sentences over 25 words; at most 5 sentences a paragraph; active voice [29]. Reading age 9 is a 2016 GDS blog report, not a current rule [30] | Ratings Due text (`shared/templates/shared/ratings_due.html`) is 4 sentences, the longest 22 words | Mostly fine. Keep under 25 words, for translators too |

### Entering the mailed 8-character Verification Code

**What the server accepts:**
- `shared/verification_codes.py` upper-cases the input and strips spaces and dashes.
- It allows up to 32 characters (`CODE_INPUT_MAX_LENGTH`).
- Codes expire after 14 days (`dashboard/ADMIN_GUIDE.md`).

**What the two web forms have:**
- `farmers/templates/farmers/login.html` line 21 and `shared/templates/shared/_account_recovery.html` line 6 both use `type="text" maxlength="9" autocomplete="one-time-code" autocapitalize="characters" spellcheck="false"`.

| Guidance | Source | Current | Recommendation |
|---|---|---|---|
| Accept the code "in whatever format is familiar… Allow additional spaces, hyphens and dashes" | GOV.UK Confirm a phone number [28] | The server allows it, but `maxlength="9"` cuts "AB CD EF GH" (11) or a paste with trailing spaces | Set `maxlength="32"` to match `CODE_INPUT_MAX_LENGTH`, or drop it and let the server check |
| Paste must work; one box per character fails | WCAG 3.3.8 Understanding [3]; NIST SP 800-63B-4 "SHOULD permit… 'paste'" [43] | One field; paste works | Met on the web. Tell the mobile developers (below) |
| Errors: "Enter a correct security code"; "the code must be 5 numbers" when too short or long | GOV.UK [28] | Server messages only; not checked | "Enter the 8-character code from your letter"; "The code has 8 characters. You entered 7"; "This code has expired. Ask for a new one" |
| Fixed-width field with extra letter spacing (`govuk-input--width-…`, `--extra-letter-spacing`) | GOV.UK [28] | Full-width field | Make it about 12 characters wide, with letter spacing and a monospace font, so it looks like the letter |
| Hint text | GOV.UK text input: one short sentence [27] | None | "8 letters and numbers, as printed on your letter" |
| At least 10 attempts; "clear, meaningful, and actionable feedback"; "Fonts that clearly distinguish between characters that are easily confused" | NIST SP 800-63B-4 §8.1 [43] | Rate limits exist (farmer_page.js: "Too many attempts. Wait a while and try again.") | Keep at least 10 attempts before a lock-out, and say when to try again |
| `inputmode` | GOV.UK uses `inputmode="numeric"` for numeric codes [28] | Not set (defaults to text) | Keep the text keyboard: our codes contain letters |
| Glossary | "Verification Code"; avoid "OTP, one-time code" | The label says "Verification Code" | Met. `autocomplete="one-time-code"` is a machine token, not a word users see |

## 4. Localisation: Filipino now, Kapampangan later

| Fact | Source |
|---|---|
| Django has **no** `tl`, `fil` or `pam` locale in `django/conf/locale` (stable/5.2.x, stable/6.1.x, main). The project pins Django 6.1.1, so Django's own strings (form errors, admin) stay English unless we translate them | GitHub tree [65] |
| CLDR `fil` has "modern" coverage: decimal ".", group ","; currency `¤#,##0.00`; PHP symbol "₱" (U+20B1), name "Piso ng Pilipinas"; dates "MMM d, y" (medium), "EEEE, MMMM d, y" (full); time "h:mm a"; months Enero–Disyembre; days Linggo–Sabado | CLDR JSON [64] |
| CLDR `fil` plurals: two forms, "one" and "other", by a rule unlike English (integers ending in 4, 6 or 9 take "other") | [64] |
| **No CLDR `pam` (Kapampangan) locale**: `pam.xml` returns 404 | [64] |
| Text expansion by English source length: up to 10 characters 200–300%; 11–20 180–200%; 21–30 160–180%; 31–50 140–160%; over 70 about 130% (IBM figures for European languages, not Filipino) | W3C "Text size in translation" [66] |
| Django: "It's your responsibility to mark translatable strings". Use `# Translators:` comments, `pgettext` for context, named placeholders ("translations wouldn't be able to reorder placeholder text"). "Don't try to implement your own singular-or-plural logic". f-strings can't be used with `gettext` | Django docs [67] |
| Android: "don't hardcode any strings". Describe the context (e.g. a button that "can fit 30 chars"). Wrap untranslatable parts in `<xliff:g>`. The default `strings.xml` must hold every string | Android docs [68] |
| Android Go: keep only the languages the app supports (`resConfigs`) to save size | [15] |
| EO 335 (1988) tells government offices to "enhance the use of Filipino in all official communications". It doesn't bind a private app | lawphil [62] |
| KWF's *Bayung Ortograpiyang Kapampangan* (bilingual Kapampangan–Filipino, c2016) gives respelled loanwords ("Notbuk… para notebook", "titser", "bertdey") and rules for C/F versus K | KWF PDF [63] |
| KWF's Filipino orthography and style manual (*Ortograpiyang Pambansa*, *Manwal sa Masinop na Pagsulat*): **not read**, kwf.gov.ph returned 403 | Failed |
| Government website standard (GWTD v1.6, 2014): responsive down to 320 px; PWAG checkpoints such as "Make the language in your web site easy to understand" and avoid "Click Here". No rule on English versus Filipino. DICT adopted WCAG 2.0 as "the Philippine standard" | GWTD copy [69]; DICT circular text [70] |
| Taglish is "the preferred code" in Facebook posts, as "an equalizer, non-privileging" (200 status updates, Mindanao) | Caparas & Gustilo 2017, abstract only [71] |
| Learners and teachers in Caloocan are positive toward oral and written Taglish; teachers worry about overusing written Taglish | Escaño 2023, master's thesis, abstract only [73] |
| Grade 5 pupils in Bacolor, Pampanga: first language Kapampangan 122, Filipino 114 (47.9%). "a possible indication of language shift" | Oda & Vizconde 2021, full text [74] |
| Young Kapampangan speakers "are shifting their language to a mixture of Tagalog and English" | Gutierrez 2022, abstract only [75] |
| The household-language counts in the 2020 Census (Tagalog, Kapampangan by province) | **Not verified**: psa.gov.ph returned 403; only search snippets were seen |

**What this means:**
- **Mark strings now.** The spec keeps translation out of scope, but marking strings is cheap now and costly later. In the web portals, the user-facing strings live in the templates and in hand-written JavaScript. The JavaScript ones, such as `SURE` in `ratings_due.js` and the Order wording, need Django's `JavaScriptCatalog` or a per-language JSON file.
- **Make `format.js` the one place for the locale.** It already is the single place for display formats.
  - Pass the locale instead of `"en-US"`.
  - Get "Today" and "Tomorrow" from `Intl.RelativeTimeFormat` or the catalogue.
  - Keep `₱#,##0.00`: CLDR `fil` uses the same separators and currency pattern as our English output, so money and weights need no change.
  - Kapampangan has no CLDR data. Fall back to `fil` formats with our own month and day names (inference).
- **Leave room for longer text.** Short labels grow the most: tab labels ("Orders", "More"), badges and button text. The bottom tabs already wrap (`overflow-wrap: anywhere`). Test them at 200–300% length.
- **Taglish and vocabulary.** The evidence is that Taglish is normal and accepted, but it is thin (abstracts only). Inference: write the Filipino strings as natural Taglish, keeping the Glossary's English terms (Order, Listing, Strike, Payout) as terms, rather than coining deep-Tagalog words. Test with Farmers.
- **Order of languages.** The Pampanga pupils study suggests Filipino reaches most Kapampangan-region children. Filipino first and Kapampangan second fits the evidence (inference).

## 5. Trust and marketplace UX

### Showing estimates honestly

- **Guidance on estimates:**
  - Use the word "estimates" throughout and "try to convey a range of possible outcomes". "Phrases like 'care must be taken'… are not sufficient by themselves" (UK Government Analysis Function [55]).
  - Google PAIR: users should "calibrate their trust correctly". "Numeric confidence indicators are risky", while categorical buckets work better [54]. Freshness levels (Fresh, Use soon, Past) are categorical buckets.
- **The portals already meet this.**
  - Freshness carries `FRESHNESS_NOTE` ("An estimate from the harvest date and the crop's shelf life, not proof of quality.") in `shared/static/shared/format.js`.
  - ETA reads "… · estimate", and before pickup shows only the day (`shared/static/shared/orders_v3.js`).
  - The Mover Trip ETA is marked "· estimate" (`movers/static/movers/fleet.js`).
  - The Shared pickup panel is told not to promise speed (API changelog, ticket 28).
- **Remaining gaps:**
  - The Suggested shelf life on the Staff crop-type page should show its range, as `_shelf_life_suggestion.html` already does.
  - The Farmer analytics "Estimated" column should say what it is estimated from. The hint does, in `farmers/templates/farmers/dashboard.html`.

### Prices in pesos

- RA 7394 Art. 82: price tags must show "the price of the consumer product per unit in pesos and centavos". Art. 81 forbids selling above the stated price [53].
- The Act governs retail consumer products, so whether it covers bulk business-to-business sales was not researched.
- `format.money()` already prints "₱16,000.00", and the Propose receipt states the produce, the Delivery Fee and the total. COGA also asks for fees at the start of a task [8].
- Keep "per kg" next to every price.

### Strikes and Ratings

| Guidance | Source | Apply to |
|---|---|---|
| Not allowed: incentives "conditioned expressly or by implication on" a review "expressing a particular sentiment" | FTC 16 CFR §465.4 [47] | Never reward or unlock anything for a *high* rating. Ratings Due unlocks on any answer, including No opinion, so it is neutral |
| Review suppression: don't misrepresent displayed reviews as all reviews "when reviews are being suppressed… based upon their ratings or their negative sentiment". Withholding is allowed only on criteria "applied equally to all reviews… without regard to sentiment" (abuse, personal data, fake, unrelated) | FTC §465.7 [47] | Rating Reviews and comment approval (ticket 39). Staff must decide on content, never on stars. Say on profiles that comments are checked for abuse before they show |
| Misleading reviews include "only soliciting… positive reviews", "pre-filled positive review templates", and consolidated ratings "on the basis of undisclosed and/or opaque criteria" | EU UCPD guidance 2021, §4.2.4 [50] | Profiles: say how the star average is made (which Ratings count, the hidden-until-both-rate rule). Don't preselect stars |
| Show Strikes with why and what next | Glossary "Strike Review" (repo) | Already planned (spec story 45). Show each Strike's reason and the Strike Review deadline (30 days) |

### The "rate before you continue" screen

The sibling note `rating-gate-research.md` covers platform rules and the research on rating quality. This section adds what regulators say about blocking prompts.

| Regulator or standards body | What makes a prompt manipulative | Source |
|---|---|---|
| FTC (staff report, 2022) | Nagging: "Making a request that doesn't let the user permanently decline – and then repeatedly prompting them". It criticises "Yes / Not Now" instead of "Yes / No". "Confirm Shaming": framing the alternative "as a bad decision". "False Hierarchy": "contrasting visual prominence to steer users". It judges by "the net impression" | [46] |
| OECD (2022) | Forced action: forcing the consumer "to do something in order to access a specific functionality". Nagging "may thereby exploit the consumer's limited willpower or time". But nagging alone "is neither deceptive nor necessarily manipulative", and "bright patterns" that steer users toward their own interest are acceptable | [48] |
| EU DSA Art. 25 and recital 67 | Article 25(3) names, as matters for Commission guidelines, "giving more prominence to certain choices when asking… for a decision" and "repeatedly requesting… a choice where that choice has already been made, especially by presenting pop-ups". Recital 67 lists non-neutral presentation and repeated requests as prohibited designs | [49] |
| EU UCPD guidance | "Making repeated intrusions during normal interactions… (i.e. nagging) could amount to a persistent and unwanted solicitation"; confirmshaming "could amount to an aggressive practice" | [50] |
| EDPB (GDPR context) | "Continuous prompting": users "end up giving in, as they are wearied from having to refuse the request each time they use the platform" | [51] |
| NPC Philippines, Advisory 2023-01 (personal data only) | Interfaces that "repeatedly prompt" or "frame choices… to shame or steer" a data subject; they may "vitiate" consent | [52] |
| Android permissions | "persistent nagging to reconsider is not respectful of their choice" | [23] |

None of these binds Farm to Home directly. The DSA and UCPD are EU law; the NPC advisory covers consent to personal data; the FTC rule is US law. They are still the clearest published tests.

**Assessed against them:**

| Element | Today | Verdict | Change |
|---|---|---|---|
| A permanent "No" | Skip this Order and Skip all, final once confirmed (API changelog, "A skip is final") | Good: meets the FTC "permanently decline" test | Keep |
| Scope of the block | Only new business (new Listings, proposing, choosing Deliveries); Orders under way, payments, Payouts, messages and Problems all still work (ticket 40) | Narrower than "forced action" against existing use | Keep. Say it on the screen, as the web text does |
| Skip confirmation, web | "Ratings help you and everyone… and we really appreciate them. Skip anyway?", with **Rate now** filled as the main button and Skip plain; Escape means Rate now (`shared/static/shared/ratings_due.js`) | Leans toward false hierarchy (one choice visually favoured) and mild guilt ("we really appreciate them") | Give Skip and Rate now equal weight, and use neutral words: "Skip Order #12? You won't be able to rate this Order later." Escape still means "don't skip" (cancel is the safe default, as Apple's alert guidance says for destructive choices [14]) |
| "A skip can't be undone" | The API changelog asks every app to say it in the Skip confirmation; the web `SURE` text doesn't | **Missed** on the web | Add it (the wording above) |
| "Later" | Web: hides the screen until a new Order becomes due (`sessionStorage`, keyed by the due Orders). Mobile: "closes it until the next opening" (API changelog) | Web is fine. Mobile re-asks at every opening, which matches "repeatedly requesting… where that choice has already been made" if Later counts as a choice | Mobile: reopen after Later only once a day, or when a new Order becomes due, like the web. The SMS side already limits Ratings Due texts to one a day |
| The App Store or Play prompt | Never shown from the rating flow (ticket 40) | Good | Keep |

## 6. Notifications: push, SMS and in-app

| Rule | Source |
|---|---|
| On Android 13+, notifications are "off by default" for new installs. Apps targeting 13+ choose when the dialog appears. Apps targeting 12L or lower get it at first launch, and one "Don't allow" holds until reinstall | [22] |
| Timing: "Before you ask users to grant any permissions, let them familiarize themselves with your app". A good moment: "The user submits an order for food delivery". Or wait "until the third or fourth time the user launches your app" | [22] |
| "Ask for a permission in context". "Don't block the user". On denial, "gracefully degrade" and don't keep nagging | [23] |
| "Don't overburden the user by requesting every permission at app startup" | [23] |
| One channel per notification type. Importance can't be changed after creation. HIGH means sound and heads-up, for "Time-critical information… act on, immediately". DEFAULT is for "task reminders". MIN is for promotional content | [24] |
| "When an unimportant notification is disguised as urgent, it can produce unnecessary alarm". Don't use notifications "As the primary method of communication" or for syncing | [24] |
| Title "Doesn't exceed 30 characters"; body avoids "exceeding the 40-character limit". Tapping must open UI "that relates directly to that notification". Update or dismiss stale ones instead of stacking | [24] |
| Android 15 "notification cooldown" softens repeated notifications for up to two minutes; Android 16 groups them automatically | [24] |
| FCM high priority is "meant for time sensitive, user visible content". Messages that lead to no visible notification "may be deprioritized", based on "7 days of message behavior" | [25] |
| An offline device keeps FCM messages up to 28 days by default (TTL 0 to 2,419,200 s). A collapse key replaces an older pending message | [25] |

**How the three channels fit together for Farm to Home** (inference from the sources and the repo):

| Channel | Use it for | Notes |
|---|---|---|
| **In-app inbox** (all) | The record of everything | Already the source; push and SMS mirror it |
| **Push** (app users) | Orders that need action now (proposed, picked up, arrived, a Payout sent, a Delivery to choose) as HIGH. Ratings Due and Shared pickup as DEFAULT | Ask for permission after the first Listing is posted (Farmer), the first Order proposed (Buyer) or the first Delivery chosen (Mover), and explain why first. Set a collapse key per Order so a weak signal doesn't deliver a pile of stale updates. Keep titles under 30 characters, e.g. "Order #12 picked up" |
| **SMS** (SMS-only Farmers, and Farmers who choose it) | The same Order events, fewer of them | Already capped: at most one Ratings Due text a day. Medhi: receipts in numbers help low-literacy readers [76]. Fafchamps & Minten: fear of later charges and changed numbers lowered take-up [86]. Say in the SMS setting whether texts cost the Farmer anything |

## 7. The Staff dashboard

| Guidance | Source | Current (file) | Change |
|---|---|---|---|
| Confirm only actions that "cannot be undone (or not undone easily)"; "Not all actions need a 'confirm an action' pattern" | MoJ Confirm an action [34] | 42 `data-confirm` dialogs in `dashboard/templates/dashboard/*.html`, 27 of them `data-confirm-tone="primary"` (e.g. "Add a crop type?", "Save … crop type?", "Rename …?") | Drop confirmations from undoable edits (save, add, rename). Too many dialogs train Staff to click through the ones that matter |
| "Avoid displaying alerts for common, undoable actions, even when they're destructive"; show one for "an uncommon destructive action that they can't undo" | Apple HIG Alerts [14] | Same | Same |
| High impact: "have the user type the name of the resource they are deleting" | Carbon Common actions [35] | Delete Farmer: one dialog, "This can't be undone." (`farmer_detail.html`) | Ask Staff to type the Farmer's username to confirm. Possibly also Close as Unpaid and Cancel Order, which affect money |
| Danger modal: "the primary button is replaced by a danger button"; "Clearly describe the action… and explain any potential consequences"; avoid "Done" or "OK" | Carbon Modal [35] | The dialog helper has a red confirm, a consequence line and a named button ("Delete Farmer") | Met |
| Warning buttons only for "serious destructive consequences"; "Do not only rely on the red colour" | GOV.UK Button [27] | `is-danger` red outline; a "Delete this Farmer" heading in a danger zone; an icon | Met (heading, icon and words, not colour alone) |
| Show the important details when confirming; use a summary list | MoJ Confirm an action [34] | The dialogs name the person or Order | Met for most; Payout number Approve shows the number (spec story 75) |
| Filters: "When the user clicks 'Apply filters' the page refreshes"; show the chosen filters at the top, easy to remove | MoJ Filter [34] | Selects submit as soon as they change (`dashboard/static/dashboard/filters.js`, `requestSubmit()`); the ADMIN_GUIDE says so | A select that reloads the page on change may fail WCAG 3.2.2 On Input (A). The Understanding page for 3.2.2 was **not opened**, so this is flagged, not confirmed. An Apply button, or a visible note before the filters, is safe either way. Show the active filters as removable chips |
| Tables: "A caption helps users find, navigate and understand tables"; right-align numbers | GOV.UK Table [27] | 39 tables, 0 `<caption>` (an `h2` usually comes before them); money columns not checked for alignment | Add captions, or `aria-labelledby` to the heading. Right-align money and kg with `font-variant-numeric: tabular-nums`, which the queue counts already use |
| Timeline for "the history of a case or application"; most recent first; a byline "shows who or what made the update"; don't show a made-up time like 00:00 | MoJ Timeline [34] | Order detail has a History table: When, Status, By, Note (`marketplace_order_detail.html`). Account pages only say "The reason is kept in the audit log" (`farmer_detail.html`); the audit log is a separate list (`records.html`) | Add a Timeline to each Account and Code Request page, built from the audit log: verified by hand (by whom, the reason), code issued or mailed, documents asked for, Strikes and Strike Reviews, deletions |
| Batch actions: a bar appears once rows are selected; for destructive bulk actions "add an extra step… to confirm" | Carbon Data table [35]; MoJ Multi-select [34] | No bulk actions | Only if Staff ask for them (e.g. mark many codes as mailed) |
| Pagination instead of infinite scroll | MoJ Pagination [34] | `_pagination.html` | Met |
| Badges "should be used sparingly" | MoJ Badge [34] | Badge counts on the menu queues (spec story 68) | Keep to queues that need action |
| Dense row heights (24–64 px in Carbon) | Carbon [35] | Rows have 10 px padding and 15 px text | Fine. Don't go below the 24 px target size for links in rows |

Other dashboard points:
- **Column resize (§1).** The handle is 10 px wide and works by drag only; the arrow keys are no help to a pointer user.
- **Menu item height.** Sidebar items are 40 px on a computer. That passes 2.5.8 but is under the dashboard's own 44 px.
- **Help.** "Help" and "How this works" are already per page (spec story 71).

## 8. The printed code letter (ticket 45)

### The code alphabet (checked in the code)

`shared/verification_codes.py`:
- `CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"`: 32 symbols, 8 characters. `get_random_string` draws them in `shared/code_workflows.py` and `farmers/workflows.py`.
- `normalize_code()` strips spaces and dashes and upper-cases the input.

| Confusable pair | In our alphabet? | Crockford Base32 [41] | Verdict |
|---|---|---|---|
| 0 / O | Neither | Drops O; decodes O as 0 | **Avoided** |
| 1 / I | Neither | Drops I and L; decodes I and L as 1 | **Avoided** |
| 1 / L | L kept, 1 dropped | Drops L | Low risk in capitals; no 1 to confuse with |
| U / V | Both kept | Drops U ("Accidental obscenity") | Low risk in print; with 8 random characters, words can still appear (DfE design history [44]) |
| S / 5, Z / 2, B / 8, G / 6 | All kept | Kept in Crockford too | Depends on the typeface: pick a monospace face where these differ |
| Lower case | Never printed; lower-case input accepted | Same | Good |
| Hyphen | Ignored on input | "Hyphens are ignored during decoding"; they "partition a string into manageable pieces" | Good: print "ABCD-EFGH" |

**Two cheap improvements (inference; they need a decision):**
- **Explain the impossible characters.** Don't silently map them: a reader who types O may have misread D, Q or 0, so there is no safe single mapping. Instead, on a failed code that contains O, I, 0 or 1, say "Codes never use the letters O or I or the numbers 0 or 1. Check the letter again."
- **Optionally drop U, and perhaps V, from future codes.** That leaves 30 symbols. Codes last 14 days, so a change takes effect quickly. NIST asks for at least the equivalent of 6 decimal digits for a postal confirmation code [42]; 8 characters from 30 symbols is far more.

### The letter itself

| Guidance | Source | For the letter |
|---|---|---|
| Body text "Minimum… 12 point… ideally 14 point"; large print at least 16, ideally 18 | UKAAF MS03 [36] | Body 12 pt at least, 14 pt preferred. Older readers [7][56] make 14 pt the safer default |
| "consider using 14 point text if the audience includes people with sight loss" | GOV.UK accessible formats [37] | Same |
| "Legible typeface such as Arial"; "No italics, underlining or large blocks of capital letters"; left-aligned; don't split a piece of information over two lines; non-glossy paper | UKAAF [36]; Home Office letter pattern: Arial, at least 12, sentence case [40] | ReportLab's built-in Helvetica for text, left-aligned, no italics. Keep the code on one line |
| "Fonts that clearly distinguish between characters that are easily confused"; "High contrast (i.e., black on white)" | NIST SP 800-63B-4 §8.1 [43] | The code in black, in a monospace face. ReportLab's built-in Courier is monospace but thin. A bold monospace (Courier-Bold, or an embedded open font such as DejaVu Sans Mono) keeps S/5, Z/2 and B/8 apart better. Our suggestion; no source names a font |
| Code size and grouping | No primary source gives a group size (Crockford gives "manageable pieces"; a company design system says grouping "reduces cognitive load" [45]) | Print the code at about 24–28 pt bold, as "ABCD-EFGH". Our suggestion |
| "put the most important information at the top"; a headline summary; say "what happens next if the user does not do the action"; short letters | GOV.UK Service Manual, writing effective letters [31] | Order: title, then the code, then "Use it by Dec 31, 2026", then how to use it, then what to do if it expires (ask for a new code), then safety, then contact |
| "the full name of the recipient so they trust it is authentic"; "a reference number and details of when and how to use it"; page numbers or "end of letter"; "literacy levels may vary" | Home Office letter pattern [40] | Full name, Code Request number, role; "End of letter" footer |
| Address block position for a window envelope | GOV.UK Notify: A4 portrait, address block 24.6 mm from the left and 39.5 mm from the top, 95.4 × 26.8 mm [39] | Notify's positions are for **UK A4 and C5 window envelopes**. Ticket 45 uses US Letter ("short bond") and a #10 window envelope. **No Philippine or #10 window specification was found.** Measure the envelopes Staff actually buy and keep the position as a named constant, as the ticket says |
| Who may see the code | — | Older Farmers are often helped by younger family members [85]. "Never share it" may stop a Farmer getting help. Suggested wording: "Only give this code to someone you trust who is helping you set up the app. Farm to Home will never ask you for it by call, text or message." Product decision |
| Language | — | English now. Leave room for a Filipino line under each heading (§4) |

Ticket 45 currently says the plain code exists only on the page shown right after issuing. If that shown-once rule changes so that Staff can see a code again, the letter could be reprinted from that view. Nothing above depends on it.

## What to tell the mobile developers

1. **Targets:** at least 48 × 48 dp for everything tappable, and never under 24 dp, even for small icons (`minimumInteractiveComponentSize`). [9][11][2][6]
2. **Text:** sizes in `sp`. Test at the 200% system font size (Android 14), and use no body text under 12 sp. Prefer 16 sp or more for Farmers. [10][12][80][81]
3. **Contrast:** text at least 4.5:1, and 3:1 for field borders, icons and other non-text parts. Reuse the web tokens (§1), but darken the field border to `#7d8696` or more. [1][10]
4. **Words with every icon,** and photos for crops. One task per screen; keep main actions above the fold; avoid deep menus and scrolling choosers. [8][76][77]
5. **Tap, don't swipe:** every gesture (long-press to Unsend, swipe to dismiss) needs a visible button or menu too. [10][80]
6. **Offline-first:** show cached Orders, Listings and messages at once and mark when they were last updated. Queue writes with WorkManager and exponential backoff; use expedited work for user-started sends (messages, arrival photos). Tell the person they are offline only when the action needs it, such as Pay or Accept. Say whether a failed action was saved. [16][19][20]
7. **Data:** keep the app under about 40 MB on the device and start it in under 5 s. Use an App Bundle and R8 and shrink resources. Use WebP. Request images at display size and fetch each only once. Load text before photos, with placeholders. Respect Data Saver and metered networks. No GIFs or heavy animation. [15][16][17][18][21]
8. **Permissions:** no runtime permission at first launch. Use the photo picker and `ACTION_IMAGE_CAPTURE` instead of camera and storage permissions. Ask for location only where needed, with typed places as the fallback. [15][22][23]
9. **Notification permission (Android 13+):** target API 33+. Ask after a meaningful first action (the first Listing, Order or Delivery), with a one-line explanation first. If denied, carry on, keep the in-app inbox, and offer the switch in settings without nagging. [22][23][24]
10. **Channels:** one per kind group, for example "Orders that need you" (HIGH), "Order updates" (DEFAULT), "Ratings and tips" (LOW). Keep titles to 30 characters or fewer. Set a collapse key per Order. Tapping opens the exact Order or panel. Use FCM high priority only for pushes that show a notification. [24][25]
11. **Verification Code entry:** one text field, never 8 boxes. Paste and autofill allowed. Accept lower case, spaces and dashes. Show the code in capitals in a monospace font with letter spacing. Hint: "8 letters and numbers, as printed on your letter". Specific errors for too short, too long, expired and wrong. Allow at least 10 tries. [3][28][43]
12. **Phone number:** any format, with spaces and `+63` allowed; give an example in the hint, not as a placeholder. [27][28]
13. **Dates:** date of birth as Day, Month, Year fields. Pickup and harvest dates through the native picker, with "Today" and "Tomorrow" shortcuts. [28]
14. **Ratings Due screen:**
    - "Skip" and "Rate now" get equal visual weight in the skip confirmation, and the text says a skip can't be undone.
    - After "Later", don't reopen at every launch: at most once a day, or when a new Order becomes due.
    - No preselected stars, and nothing unlocked for high ratings only.
    - Never the Play or App Store review prompt. [46][47][49][50] (API changelog, tickets 37 and 40)
15. **Estimates:** Freshness, ETA and Suggested Stop Order are always labelled as estimates, with the exact wording from the API changelog. Use categories (Fresh, Use soon, Past) rather than percentages. [54][55]
16. **Strings:** no hard-coded strings. Give every string a translator note with its context and maximum length, use plurals resources, and wrap Order numbers and amounts in `<xliff:g>`. Let labels grow 200–300% (short) and 130–160% (long). Format dates and money through the locale (CLDR `fil` gives ₱#,##0.00). Keep only the shipped languages in the build. [15][64][66][68]
17. **Help:** a "Call or text Farm to Home" entry in the same place on every screen. [8][76][77]
18. **Assisted use:** many older Farmers are helped by family members [85]. Don't design flows that assume the Farmer alone holds the phone. A product decision to raise, not a rule.

## Changes worth making in the web portals and Staff dashboard

1. **Field borders.** Darken `--fth-grey-line` in `shared/static/shared/look.css` from `#d0d5dd` (1.47:1) to `#7d8696` (3.67:1) or darker, for fields, selects and tracker circles. Card lines can stay light. [1] WCAG 1.4.11
2. **Code field length.** Set `maxlength="32"` on the Verification Code fields (`farmers/templates/farmers/login.html:21`, `shared/templates/shared/_account_recovery.html:6`) to match `CODE_INPUT_MAX_LENGTH`. Add a one-line hint and monospace styling with letter spacing. [3][28][43]
3. **Specific error messages.** Write one per field in `shared/static/shared/registration.js` (`fieldProblem`), and stop relying on the browser's `validationMessage`. Add an error summary ("There is a problem") at the top of each step, linked to the fields. Prefix `<title>` with "Error: ". [27][28]
4. **Examples out of placeholders.** Move "0917 123 4567", "e.g. 120" and "e.g. 45.00" into hint text (`_account.html`, `_account_recovery.html`, `farmers/templates/farmers/login.html`, `farmers/templates/farmers/dashboard.html`). [27]
5. **No `type="number"`.** Replace it with `type="text" inputmode="decimal"` (or `numeric`) in `farmers/templates/farmers/dashboard.html`, `farmers/templates/farmers/registration_preview.html`, `shared/templates/shared/registration/_pin.html` and `businesses/templates/businesses/dashboard.html`. [27]
6. **Date of birth.** Replace `type="date"` with Day, Month and Year fields in `shared/templates/shared/registration/_account.html`. [28][32]
7. **Ratings Due wording.** In `shared/static/shared/ratings_due.js`, give the skip confirmation equal-weight buttons, and replace `SURE` with neutral wording that says the skip is final. [46][48][49] (API changelog, "A skip is final")
8. **Fewer confirmations.** Remove `data-confirm` from undoable Staff edits (the primary-tone ones in `crop_types.html`, `crop_names.html`, `reference_prices.html`, `regional_calendar.html` and similar). Keep them for destructive and money actions, and require typing the username to delete an Account (`farmer_detail.html`, and the Buyer and Mover equivalents). [14][34][35]
9. **Account timeline.** Add an MoJ-style Timeline (newest first, with a byline) to the Account and Code Request pages, from the audit log. [34]
10. **Filters.** Use an Apply button, or a visible note before the filters, instead of submitting on change (`dashboard/static/dashboard/filters.js`). Show the active filters as removable chips. [34]; WCAG 3.2.2 not verified
11. **Table captions.** Add `<caption>` (or `aria-labelledby` to the heading) on dashboard tables. Right-align money and kg columns with tabular figures. [27]
12. **Column width without dragging.** Add a way to change a column's width with a single click or tap (a menu choice), next to the 10 px drag handle in `accounts.css` and `columns.js`. WCAG 2.5.8 and 2.5.7 (2.5.7 not verified)
13. **Help in every portal.** Put "Contact Farm to Home" (`_contact.html`) in the shared frame, in the same place on every page, not only on sign-in. [1] 3.2.6; [8]
14. **Ready for translation.**
    - Wrap template strings in `{% translate %}` and Python strings in `gettext`.
    - Set `<html lang>` from the active language.
    - Give `format.js` a locale parameter and take "Today" and "Tomorrow" from the catalogue.
    - Add `LANGUAGES` and `LOCALE_PATHS` when Filipino starts.
    - Expect to translate Django's own form messages ourselves.

    [64][65][67]
15. **Registration on weak data.** Let the Province, Town and Barangay choice stand without a map pin when the map can't load. Staff could add the pin, or the barangay centre could be used. Product decision; based on [16][83].
16. **Bigger tab labels.** Raise the bottom-tab and phone-card labels from 12 px to 13–14 px. [10][80][81] (inference)
17. **"Saved or not?"** Network errors that touch stock, money or Orders should say whether the change was saved, as `messages.js` already does. [16][19]

## Sources

All checked 2026-12-20 by the research helpers for this note. The scratch notes and extracted texts are in the session scratchpad (`uiux/`).

**Accessibility**
1. W3C, WCAG 2.2 (Recommendation, 12 Dec 2024): https://www.w3.org/TR/WCAG22/. Read in chunks; criteria checked against Understanding pages where listed below.
2. Understanding 2.5.8 and 2.5.5: https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html , https://www.w3.org/WAI/WCAG22/Understanding/target-size-enhanced.html
3. Understanding 3.3.8: https://www.w3.org/WAI/WCAG22/Understanding/accessible-authentication-minimum.html. Read in full; it has no passage on letter codes.
4. Understanding 1.4.3: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
5. Understanding pages for 1.3.5, 1.4.10, 1.4.11, 1.4.12, 3.2.6, 3.3.4, 3.3.7 and 4.1.3, at https://www.w3.org/WAI/WCAG22/Understanding/ (`identify-input-purpose`, `reflow`, `non-text-contrast`, `text-spacing`, `consistent-help`, `error-prevention-legal-financial-data`, `redundant-entry`, `status-messages`). Not opened: 1.1.1, 1.3.1, 1.4.1, 1.4.4, 2.4.7, 3.1.x, 3.2.2, 3.3.1–3.3.3, 2.5.7.
6. W3C, WCAG2ICT (Group Note, 11 Dec 2025): https://www.w3.org/TR/wcag2ict-22/
7. W3C WAI, Older Users and Web Accessibility (updated 20 Nov 2025): https://www.w3.org/WAI/older-users/ ; Developing for older people (2018): https://www.w3.org/WAI/older-users/developing/
8. W3C, Making Content Usable for People with Cognitive and Learning Disabilities (Note, 29 Apr 2021): https://www.w3.org/TR/coga-usable/
9. Android, Make apps more accessible: https://developer.android.com/guide/topics/ui/accessibility/apps
10. Android design, Accessibility foundations: https://developer.android.com/design/ui/mobile/guides/foundations/accessibility
11. Android Compose, accessibility API defaults: https://developer.android.com/develop/ui/compose/accessibility/api-defaults
12. Android 14 features (font scaling to 200%): https://developer.android.com/about/versions/14/features
13. Apple HIG, Accessibility (JSON form of the page; the HTML is JavaScript-only): https://developer.apple.com/tutorials/data/design/human-interface-guidelines/accessibility.json
14. Apple HIG, Alerts (JSON): https://developer.apple.com/tutorials/data/design/human-interface-guidelines/alerts.json

**Android: low-end devices, offline, notifications**

15. Android (Go edition): https://developer.android.com/guide/topics/androidgo , …/androidgo/best-practices , …/androidgo/optimize-memory , …/androidgo/optimize-size , …/androidgo/optimize-startup
16. Build for billions: https://developer.android.com/docs/quality-guidelines/build-for-billions/device-capacity , …/data-cost , …/connectivity (undated; the 2G figure is probably old)
17. Reduce your app size: https://developer.android.com/topic/performance/reduce-apk-size ; App Bundle: https://developer.android.com/guide/app-bundle
18. Play vitals: https://developer.android.com/google/play/vitals/launch-time , …/anr , …/crash
19. Build an offline-first app: https://developer.android.com/topic/architecture/data-layer/offline-first
20. WorkManager, define work: https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work
21. Data Saver: https://developer.android.com/develop/connectivity/network-ops/data-saver
22. Notification runtime permission: https://developer.android.com/develop/ui/views/notifications/notification-permission (served the Compose version)
23. Request runtime permissions: https://developer.android.com/training/permissions/requesting ; usage notes: https://developer.android.com/training/permissions/usage-notes ; minimise requests: https://developer.android.com/privacy-and-security/minimize-permission-requests
24. Notification channels: https://developer.android.com/develop/ui/views/notifications/channels ; Compose notifications: https://developer.android.com/develop/ui/compose/notifications ; design guide: https://developer.android.com/design/ui/mobile/guides/home-screen/notifications
25. FCM message priority: https://firebase.google.com/docs/cloud-messaging/android/message-priority ; message lifespan: https://firebase.google.com/docs/cloud-messaging/customize-messages/setting-message-lifespan
26. Compose snackbar, dialog, progress (stand-ins for Material 3, which is JavaScript-only): https://developer.android.com/develop/ui/compose/components/snackbar , …/dialog , …/progress

**GOV.UK**

27. GOV.UK Design System components: https://design-system.service.gov.uk/components/ (`error-message`, `error-summary`, `date-input`, `text-input`, `button`, `summary-list`, `notification-banner`, `table`, `character-count`)
28. GOV.UK Design System patterns: https://design-system.service.gov.uk/patterns/ (`telephone-numbers` serving "Phone numbers", `confirm-a-phone-number`, `confirm-an-email-address`, `create-a-username`, `create-accounts`, `addresses`, `dates`, `question-pages`, `check-answers`, `validation`, `names`, `complete-multiple-tasks`, `step-by-step-navigation`)
29. GOV.UK publishing guidance: https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/ , …/clear-structure/
30. GDS blog, ways to test content (6 Apr 2016; the reading-age-9 report): https://gds.blog.gov.uk/2016/04/06/guest-post-looking-at-the-different-ways-to-test-content/
31. GOV.UK Service Manual: https://www.gov.uk/service-manual/design/writing-for-user-interfaces , https://www.gov.uk/service-manual/design/form-structure , https://www.gov.uk/service-manual/helping-people-to-use-your-service/assisted-digital-support-introduction , https://www.gov.uk/service-manual/technology/designing-for-different-browsers-and-devices , https://www.gov.uk/service-manual/design/writing-effective-letters
32. GOV.UK blogs: https://designnotes.blog.gov.uk/2015/07/03/one-thing-per-page/ ; https://userresearch.blog.gov.uk/2015/08/13/no-more-accordions-how-to-choose-a-form-structure/ ; https://designnotes.blog.gov.uk/2013/12/05/asking-for-a-date-of-birth/
33. GOV.UK Design System discussion #2375, date pickers (10 Oct 2022): https://github.com/alphagov/govuk-design-system/discussions/2375

**Admin interfaces**

34. Ministry of Justice Design System: https://design-patterns.service.justice.gov.uk/ (components `filter`, `sortable-table` ("to be reviewed"), `timeline`, `badge`, `button-menu`, `multi-select`, `pagination`, `add-another`; `archive/banner` (archived Feb 2025); pattern `confirm-an-action`)
35. IBM Carbon: https://carbondesignsystem.com/components/data-table/usage/ , https://carbondesignsystem.com/components/modal/usage/ , https://carbondesignsystem.com/patterns/common-actions/

**Print and codes**

36. UKAAF MS03, Minimum standards: clear and large print (June 2012), PDF: https://www.ukaaf.org/wp-content/uploads/2020/03/MS03-UKAAF-Minimum-standards-Clear-and-large-print.pdf. Text extracted; the quotes are exact.
37. GOV.UK, Accessible communication formats: https://www.gov.uk/government/publications/inclusive-communication/accessible-communication-formats
38. RNIB, making communication accessible (large print only): https://www.rnib.org.uk/living-with-sight-loss/supporting-others/making-communication-and-environments-accessible/
39. GOV.UK Notify: https://www.notifications.service.gov.uk/using-notify/guidance/upload-a-letter , …/using-notify/fonts-typefaces/letter , …/using-notify/formatting
40. Home Office Design System, Send users a letter: https://design.homeoffice.gov.uk/design-system/patterns/send-users/letter
41. Douglas Crockford, Base32: https://www.crockford.com/base32.html
42. NIST SP 800-63A-4, §3.8 confirmation codes: https://pages.nist.gov/800-63-4/sp800-63a.html
43. NIST SP 800-63B-4 (paste; §8.1 usability): https://pages.nist.gov/800-63-4/sp800-63b.html. Section labels came from the fetch tool.
44. UK DfE design history, reference numbers for connection requests (21 Apr 2023): https://design-histories.education.gov.uk/connect-families-to-support/reference-numbers-for-connection-requests
45. OVO design system, large value reference (a company source, weaker): https://design.ovo.com/latest/components/large-value-reference/overview-i4BdUsY5

**Trust, dark patterns, prices**

46. FTC staff report, Bringing Dark Patterns to Light (Sept 2022), PDF: https://www.ftc.gov/system/files/ftc_gov/pdf/P214800%20Dark%20Patterns%20Report%209.14.2022%20-%20FINAL.pdf. Text extracted; the Appendix A table layout is jumbled.
47. FTC Rule on Consumer Reviews and Testimonials: Federal Register, 22 Aug 2024 (first 100k characters): https://www.govinfo.gov/content/pkg/FR-2024-08-22/html/2024-18519.htm ; §465.4: https://www.law.cornell.edu/cfr/text/16/465.4 ; §465.7: https://www.law.cornell.edu/cfr/text/16/465.7
48. OECD, Dark commercial patterns, Digital Economy Papers No. 336 (Oct 2022), PDF: https://www.oecd.org/content/dam/oecd/en/publications/reports/2022/10/dark-commercial-patterns_9f6169cd/44f5e846-en.pdf
49. EU Digital Services Act, Regulation (EU) 2022/2065, Art. 25 and recital 67: https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R2065. It loaded this time; the sibling note's earlier failure is resolved.
50. European Commission, UCPD guidance 2021/C 526/01, §4.2.4 and §4.2.7: https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:52021XC1229(05)
51. EDPB Guidelines 03/2022 v2.0 (24 Feb 2023), PDF: https://www.edpb.europa.eu/system/files/documents/2023-02/edpb_03-2022_guidelines_on_deceptive_design_patterns_in_social_media_platform_interfaces_v2_en_0.pdf
52. NPC Advisory No. 2023-01, Guidelines on Deceptive Design Patterns (7 Nov 2023), in the 2023 Compendium, pp. 10–13: https://privacy.gov.ph/wp-content/uploads/2024/05/2023-compendium-2.pdf
53. RA 7394, Consumer Act, Arts. 50, 81–83: https://lawphil.net/statutes/repacts/ra1992/ra_7394_1992.html
54. Google PAIR Guidebook, Explainability + Trust: https://pair.withgoogle.com/chapter/explainability-trust/
55. UK Government Analysis Function, Communicating quality, uncertainty and change (2018, "under review"): https://analysisfunction.civilservice.gov.uk/policy-store/communicating-quality-uncertainty-and-change/

**Philippines: statistics, language, localisation**

56. PSA, 2024 FLEMMS final results on literacy, Ref. 2025-227 (30 June 2025). The signed PSA PDF was read from a copy hosted by ABS-CBN, because psa.gov.ph returned 403: https://od2-image-api.abs-cbn.com/prod/20250801060852/2024%20FLEMMS%20Press%20Release%20Final%20Results_signed_0.pdf
57. Newsbytes.ph, report of the PSA's FLEMMS internet figures (23 Jun 2026; secondary): https://newsbytes.ph/?p=110462
58. OpinYon, Calabarzon media figures (13 Jun 2025; secondary; not Region III): https://opinyon.net/national/pinoys-now-overwhelmingly-prefer-digital-media. Not used in the tables.
59. PIDS Policy Note 2021-08 (NICTHS 2019 results): https://pidswebs.pids.gov.ph/CDN/PUBLICATIONS/pidspn2108.pdf
60. DICT, NICTHS 2019 presentation to ITU EGH (Sept 2020): https://www.itu.int/en/ITU-D/Statistics/Documents/events/egh2020/EGHEGTI2020_ICTHHSurvey2019Philippines_Presentation.pdf. Its headline figures are images and could not be read.
61. Manila Bulletin, DA on farmers' average age (17 Apr 2024; secondary): https://mb.com.ph/2024/4/17/farmers-struggle-with-succession-plans-as-youth-shun-agriculture-1
62. Executive Order No. 335 (1988): https://lawphil.net/executive/execord/eo1988/eo_335_1988.html
63. KWF, Bayung Ortograpiyang Kapampangan: page https://kwfwikaatkultura.ph/kapampangan-3/ ; PDF https://kwfwikaatkultura.ph/wp-content/uploads/2024/03/Kapampangan.pdf
64. Unicode CLDR JSON (`fil` numbers, currencies, dates, plurals), https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/ ; `pam.xml` 404: https://raw.githubusercontent.com/unicode-org/cldr/main/common/main/pam.xml
65. Django `django/conf/locale` folder on GitHub (stable/5.2.x, stable/6.1.x, main): no `tl`, `fil` or `pam`.
66. W3C, Text size in translation (2016 version): https://www.w3.org/International/articles/article-text-size
67. Django translation docs (5.2; the last 823 characters not read): https://docs.djangoproject.com/en/5.2/topics/i18n/translation/
68. Android, Localize your app (updated 2026-12-09): https://developer.android.com/guide/topics/resources/localization
69. DOST-ICTO, Government Website Template Design Guidelines v1.6 (effective 13 Jan 2014). Copy at https://ycdc.gov.mm/library/GWTD.pdf; possibly superseded.
70. DICT memorandum circular on web accessibility (12 May 2017), text copy at PWAG: https://www.pwag.org/wp-content/uploads/2020/01/DICT-Memo-Circular-2019-04-txt-format.txt
71. Caparas & Gustilo (2017), *Indonesian Journal of Applied Linguistics* 7(2), doi:10.17509/ijal.v7i2.8137. **Abstract only** (Crossref).
72. Bautista (2004), *Asia Pacific Education Review* 5(2):226–233. **Metadata only**; not used for any claim.
73. Escaño (2023), DLSU master's thesis: https://animorepository.dlsu.edu.ph/etdm_deal/20. **Abstract only**; not peer-reviewed.
74. Oda & Vizconde (2021), *Asian Journal of English Language Studies* 9, doi:10.59960/9.a1. **Full text**: https://ajels.ust.edu.ph//wp-content/uploads/2022/06/AJELS-Vol9-RA1.pdf
75. Gutierrez (2022), *Language, Discourse & Society*, doi:10.5281/zenodo.10207924. **Abstract only**; peer review not stated: https://www.language-and-society.org/the-language-shift-from-the-middle-and-upper-middle-class-families-in-the-kapampangan-speaking-region/

**Studies: low literacy, older users, farmers**

76. Medhi et al. (2011), Designing mobile interfaces for novice and low-literacy users, *ACM TOCHI* 18(1), doi:10.1145/1959022.1959024. **Full text**: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/ToCHI2711_Medhi.pdf
77. Medhi, Sagar & Toyama (2006), Text-free user interfaces for illiterate and semi-literate users, IEEE ICTD (journal version ITID 4(1), 2007). **Full text of the 2006 version**: https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/medhi_ictd2006.pdf
78. Patel et al. (2009), speech vs dialed input, CHI 2009. **Full text**: https://hci.stanford.edu/publications/2009/chi2009_patel.pdf
79. Patel et al. (2010), Avaaj Otalo, CHI 2010. **Full text**: https://collablab.northwestern.edu/CollabolabDistro/nucmc/PatelEtAl-AvaajOtalo-VoiceForumForSmallFarmers-2010.pdf
80. Gomez-Hernandez et al. (2023), design guidelines of mobile apps for older adults, *JMIR mHealth uHealth* 11:e43186, doi:10.2196/43186. **Full text** (first ~100k characters, covering all guidelines): https://pmc.ncbi.nlm.nih.gov/articles/PMC10557006/
81. Hou, Anicetus & He (2022), font size for older adults, *Frontiers in Psychology* 13:931646, doi:10.3389/fpsyg.2022.931646. **Full text** (first ~100k characters): https://pmc.ncbi.nlm.nih.gov/articles/PMC9376262/
82. Lee & Bellemare (2013), *Journal of Development Studies* 49(5), doi:10.1080/00220388.2012.740014. **Full text of the 2012 working paper** (https://mpra.ub.uni-muenchen.de/38908/1/MPRA_paper_38908.pdf); journal abstract only.
83. Manalo, Pasiona & Bautista (2022), Rice Crop Manager adoption, *International Journal of Agricultural Sustainability* 20(4), doi:10.1080/14735903.2021.1934363. **Abstract only** (DOAJ API; the publisher returned 403).
84. Contillo & Tiongco (2019), RCM adoption in Pangasinan, IEEE HNICEM, doi:10.1109/HNICEM48295.2019.9072690. **Abstract only**: https://animorepository.dlsu.edu.ph/faculty_research/3480
85. Briones, Galang & Latigar (2023), PIDS Discussion Paper 2023-29. **Full text; not peer-reviewed** ("unedited and unreviewed"): https://pidswebs.pids.gov.ph/CDN/document/pidsdps2329.pdf
86. Fafchamps & Minten (2012), *World Bank Economic Review* 26(3), doi:10.1093/wber/lhr056. **Abstract only**, plus the J-PAL summary: https://www.povertyactionlab.org/evaluation/improving-price-negotiations-and-profits-through-sms-based-agricultural-information?lang=en
87. Courtois & Subervie (2015), *American Journal of Agricultural Economics* 97(3), doi:10.1093/ajae/aau051. **Abstract only** (IDEAS).
88. Chen et al. (2021), *Frontiers in Psychology* 12:727644, doi:10.3389/fpsyg.2021.727644. **Full text** (first ~100k characters): https://pmc.ncbi.nlm.nih.gov/articles/PMC8586645/

**Repository files read (not changed):**
- Docs: `GLOSSARY.md`; `API_GUIDE.md` (skimmed); `farmers/MOBILE_API_CHANGELOG.md`; `dashboard/ADMIN_GUIDE.md`; `.scratch/ui-refresh/spec.md`; `.scratch/capstone-scope/issues/45-printable-code-letter.md`; `.scratch/capstone-scope/rating-gate-research.md`; `.scratch/private/ui-refresh-notes.md`; `.scratch/private/GS-Frontend1.md`.
- Shared CSS: `shared/static/shared/look.css`, `orders_list.css`, `account.css`.
- Portal CSS: `dashboard/static/dashboard/staff.css` and `accounts.css`; `farmer_look.css`, `buyer_look.css`, `mover_look.css`.
- JavaScript: `shared/static/shared/format.js`, `registration.js`, `ratings_due.js`; `dashboard/static/dashboard/filters.js` and `columns.js`.
- Templates: `shared/templates/shared/frame.html`; `registration/_account.html`, `_address.html`, `_pin.html`, `_progress.html`, `_nav.html`; `_account_recovery.html`, `ratings_due.html`; `farmers/templates/farmers/login.html` and `dashboard.html`; `dashboard/templates/dashboard/*.html` (counts of confirmations, tables and captions; `farmer_detail.html`; `marketplace_order_detail.html`).
- Python: `shared/verification_codes.py`, `fth_backend/settings.py` (i18n settings).

## Failed fetches

- **Material Design 3** (m3.material.io): every page tried (structure, accessibility basics, snackbar, dialogs, progress indicators) returned only a title, because the site is JavaScript-only. m2.material.io snackbars was the same. Android's Compose and design pages stood in.
- **Apple HIG HTML pages:** JavaScript-only. The JSON routes worked (sources 13 and 14).
- **psa.gov.ph and rsso03.psa.gov.ph (403):**
  - the 2020 Census ethnicity and household-language releases;
  - the 2022 Census of Agriculture and Fisheries press release;
  - the Region III FLEMMS report.
- **Other government sites (403):** dict.gov.ph (NICTHS 2019 page), ntc.gov.ph and kwf.gov.ph.
- **web.archive.org:** blocked for the fetch tool, and its API was "Temporarily Offline".
- **eCFR, Part 465:** redirected to an unblock page. Cornell LII was used instead.
- **OECD:** one.oecd.org returned 403 for the document and the oecd.org HTML page returned 403. The oecd.org PDF worked.
- **Carbon:** the delete and remove pattern pages (`/community/patterns/delete-pattern/`, `/remove-pattern`) returned 404.
- **RNIB:** help.rnib.org.uk large-print page gave a DNS error. The RNIB health-and-social-care page returned only navigation.
- **UKAAF minimum-standards web page:** no standards text. The PDF worked.
- **GOV.UK Notify, `fonts-typefaces`:** covers emails only.
- **GOV.UK writing-for-gov-uk:** a 301 to the publishing guidance site, which was followed.
- **Papers, first copies tried:**
  - Medhi 2007: MIT OCW copy 404; University of Washington copies need a login.
  - Courtois & Subervie: HAL copy behind a bot block.
  - Manalo et al.: Taylor & Francis and DOAJ web page 403; other mirrors blocked or timed out.
  - Caparas & Gustilo full text: 403.
  - Bautista 2004: Springer login.
  - Others: Neliti, USURJ and Diliman journal pages 403 or 404; the Łódź repository timed out.
- **News pages (403):** two BusinessWorld pages, PCO and Inquirer.

## Not confirmed / not found

- **The 2020 Census household-language figures** for Region III and Pampanga, and the **PSA average age of farmers** (2022 CAF). Search snippets suggested a 7 March 2023 PSA release (Tagalog in 39.9% of households; Kapampangan in about 640,000) and an average farmer age of about 57. **Not opened, so not cited.**
- **Region III FLEMMS figures by province** (a snippet mentioned Nueva Ecija and Zambales). Not opened.
- **The 2024 FLEMMS internet-use figure** (78.2%) is from a news report of the PSA release, not the PSA page.
- **NTC statistics** on mobile subscriptions or SMS: none opened.
- **KWF's Filipino style guidance** (*Ortograpiyang Pambansa*, *Manwal sa Masinop na Pagsulat*) on numbers, dates and abbreviations: not read.
- **Peer-reviewed usability studies of farm apps with older farmers** in Indonesia, Vietnam or Thailand: not found. **Studies of ratings on B2B produce platforms**: not found.
- **GOV.UK:**
  - Guidance on alphanumeric or letter codes, case or confusable characters: not found. The nearest is the 5-digit SMS code pattern and "ignore letter case" for usernames.
  - Guidance on hierarchical place pickers: not found.
  - The full sentence in Date input about looking dates up "without using a calendar": not confirmed.
  - The claim that Complete multiple tasks uses adjectives for statuses: not confirmed.
- **WCAG Understanding pages not opened:** 3.2.2 On Input (auto-submitting filters), 2.5.7 Dragging Movements (column resize), and 1.4.11's discussion of text-field borders. Those three verdicts are flagged as our reading.
- **The size and grouping of a printed code:** no primary source. "24–28 pt, two groups of four" is our suggestion.
- **Window-envelope address position for US Letter, #10 or Philippine envelopes:** not found. Notify's figures are for UK A4 and C5.
- **The DSA, UCPD and FTC rules apply to the EU and the US.** Whether any Philippine rule covers non-data dark patterns (for example from DTI): not found.
- **Whether RA 7394's price-tag articles cover bulk business-to-business sales:** not researched.
- **Material 3's own 48 dp and dialog guidance:** read only through Android's docs, which cite Material.
- **Not tested in a browser:**
  - focus being hidden by the sticky top bar and bottom tabs (2.4.11);
  - text-spacing overrides (1.4.12);
  - whether every 20–22 px checkbox is inside its label;
  - whether registration offers "same as where I live" (3.3.7).
