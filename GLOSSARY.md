# Farm to Home

A marketplace where **Farmers** sell produce directly to **Buyers**, with delivery handled by **Movers**, and **Staff** reviewing every new **Account** before it can trade.

## Language

### People

**Account**:
A **Farmer**, **Buyer** or **Mover Manager** registered to use the marketplace, identified by a phone number that no other Account uses.
_Avoid_: User, member

**Farmer**:
An **Account** that grows produce on one or more **Farms** and offers it as **Listings**.

**Buyer**:
An **Account** that buys produce in bulk from **Farmers** for its **Business** by placing **Orders**.
_Avoid_: Bulk buyer, customer

**Business**:
The company a **Buyer** buys for. Only a **Buyer** has a Business; the word is never used for a **Mover**.
_Avoid_: Organization, buyer company

**Mover**:
An operation that carries **Deliveries** with its own **Vehicles**, from a trucking fleet down to a single motorbike.
_Avoid_: Logistics company, logistics business, delivery company, hauler

**Mover Manager**:
The **Account** that runs exactly one **Mover**.
_Avoid_: Logistics manager, fleet manager

**Driver**:
A person who drives for a **Mover**, kept on record by its **Mover Manager**; a Driver is not an **Account** and cannot sign in. An owner-driver is their own **Mover Manager** and records themselves as its Driver.
_Avoid_: Rider, logistics person

**Staff**:
A person on the Farm to Home team who reviews **Code Requests** and runs the dashboard; never an **Account**.
_Avoid_: Admin, user

**Party name**:
How the parties of an **Order** are named to each other: a **Farmer** by first and last name with their **Farm** ("Ana Dela Cruz of Dela Cruz Farm", or just the person where the **Farm** is named anyway), a **Buyer** by their **Business** name, a **Mover** by its own name. A missing name gives way to the next most specific one (the **Farm** for a **Farmer** with no name), then to the role word; never a username. The reader is always "you", and names are shown only to the parties of that **Order**; the one exception is a **Farmer**'s profile, which shows their name to any **Verified** **Buyer**.
_Avoid_: Display name, username, handle

### Verification

**Code Request**:
A request for **Staff** to review an **Account** and, if approved, mail it a **Verification Code**, either at registration, after a code expires, or to recover a **Farmer**'s access.
_Avoid_: Application, verification request, account request

**Verification Code**:
An 8-character code that **Staff** mail on paper after approving a **Code Request**; entering it proves the **Account** holder received the mail.
_Avoid_: OTP, one-time code, mailed code, SMS code

**Verified**:
The state of an **Account** whose **Verification Code** was redeemed together with its phone number, proving someone received the letter at the registered address, or that **Staff** verified by hand. It belongs to the whole **Account**, including its **Business** and contact details; nothing else is verified separately, and it does not prove who holds the phone.
_Avoid_: Approved, activated

### Marketplace

**Crop Type**:
A kind of produce Farm to Home supports, such as Tomato or Mango, kept by **Staff** with its **Produce Category** and its shelf life in days. A Crop Type with no **Produce Category** cannot be listed; processed food and livestock are never supported.
_Avoid_: Product, commodity, produce type

**Proposed Crop Type**:
A **Crop Type** a **Farmer** asks for, with a name and a **Produce Category**, that waits for **Staff** to decide. Until then only that **Farmer** sees it: they may grow it on their own **Farm** and keep its crop calendar and photos, but not list it. **Staff** approve it, and it becomes an ordinary **Crop Type** everyone sees; reject it with a reason, and it is never listed; or match it to an existing **Crop Type**, which the **Farmer**'s **Crops** then use, its name becoming a **Crop Alias**. A name that is already a **Crop Type** or a **Crop Alias** can't be proposed.
_Avoid_: Crop request, custom crop, pending crop

**Produce Category**:
A group of **Crop Types** that Farm to Home sells, such as fruit, vegetable, grain, legume or nuts, kept by **Staff**, who may add more. A retired Produce Category takes no new **Listings**; those already up stay.
_Avoid_: Category on its own, type, class

**Regional Crop Calendar**:
The seasons **Staff** record for a **Crop Type** in Central Luzon: the months it is usually planted, harvested and available, by area, with a source. **Farmers** read it while planning a **Crop**'s own crop calendar and **Buyers** see it on **Preorder** Listings. Informational only, never a guarantee of yield; a **Farmer**'s own crop calendar is separate.
_Avoid_: Crop calendar (that is the **Farmer**'s own, per Listing), harvest schedule, forecast

**Crop**:
A **Farmer**'s batch of one **Crop Type** on a **Farm**; it holds the stock that its **Listings** sell from.
_Avoid_: Product, produce batch

**Crop Stage**:
Where the **Farmer** plans or reports a **Crop** to be in its life: Land Preparation, Planting, Growing, Harvesting, Packing, Ready for Delivery or Delivered. It describes the whole **Crop**, never the state of any single **Order**.
_Avoid_: Calendar status, phase

**Freshness**:
An estimate of how fresh a **Crop**'s harvest is, from when it was harvested and its **Crop Type**'s shelf life: Fresh, Use soon (the last third of the shelf life) or Past. A harvest is good until its last good day, the day before harvest day plus the shelf life (a 7-day shelf life is 7 days on sale); the day after, it is Past and no longer offered. An **Order** keeps the Freshness of the harvest its stock came from. Never proof of quality.
_Avoid_: Quality, expiry, grade, best-before day (say last good day)

**Suggested shelf life**:
What published trials found for how many days a **Crop Type** keeps at room temperature, without a cold chain, shown to **Staff** with its conditions and source beside the shelf life they type. The low end of its range is the safer choice; a crop with only cold-storage figures gets no number, only those figures labelled as cold storage. Never filled in for **Staff**.
_Avoid_: Recommended shelf life, default shelf life, expiry

**Listing**:
An offer of a **Crop** on the marketplace at a price per kilogram, which also says whether the **Farmer** delivers; several Listings of one **Crop** share its stock.
_Avoid_: Marketplace listing, product, post

**Order**:
A **Buyer**'s proposal to take a quantity from a **Listing** at an **Agreed Price**, which becomes binding only when the **Farmer** accepts it; the **Farmer** may also decline it. Stock is held for the Order only once it is accepted.
_Avoid_: Agreement, reservation, purchase

**Order Status**:
Where an **Order** stands: Proposed, Accepted, Picked Up, Arrived, then Completed once the **Buyer**'s **Payment** clears; a **Buyer Pickup** goes from Picked Up to Completed the same way. **Staff** settling a **Problem** at nothing also completes the Order, with no **Payment**. It may instead end Declined (by the **Farmer**), Withdrawn (by the **Buyer**, before it is Picked Up), Lapsed (a **Buyer Pickup** not collected within 3 days after its **Pickup Date**, or after the **Buyer** switched to it if that was later), Cancelled (by **Staff** before it is Completed; or, when no **Mover** chose its **Delivery**, by the **Buyer**, or automatically and free if the **Buyer** doesn't answer within 2 days of being offered the choice) or Unpaid (closed by **Staff** when the **Buyer** never paid; it keeps the **Buyer** from proposing new Orders until **Staff** lift that block).
_Avoid_: Order state, stage (that is **Crop Stage**)

**Available Action**:
Something a party may do with an **Order** right now (for example withdraw, pay, report a **Problem**, accept, give back a **Delivery**), with the time it stops being available, if any. Farm to Home decides them; every screen shows only these. An action that is only briefly out of reach, such as reporting a **Problem** while a **Payment** is in progress, is shown as unavailable with the reason.
_Avoid_: Permission, allowed button, capability

**Preorder**:
An **Order** on a **Crop** that has not been harvested yet, taken against the quantity the **Farmer** expects to harvest. Preorders on a **Crop** may together take at most 80% of that expected quantity.
_Avoid_: Advance order, reservation, forward order

**Pickup Date**:
The day an **Order**'s produce is ready to leave the **Farm**, set by the **Farmer** on accepting the **Order**; for a **Preorder** it falls within the **Crop**'s harvesting window.
_Avoid_: Delivery date, harvest date

**Reference Price**:
What a **Crop Type** sold for per kilogram, low to high, at a market on a given day, as **Staff** recorded it from a named source such as the Department of Agriculture's price monitoring. **Farmers** see the latest one beside their suggested price. A reference, never a set price: Farm to Home does not set or enforce prices.
_Avoid_: Market price, SRP, price ceiling, official price

**Agreed Price**:
The price per kilogram the **Buyer** proposes in an **Order**; it may differ from the **Listing**'s price and is fixed once the **Farmer** accepts.
_Avoid_: Offer price, negotiated price

### Payment

**Payment**:
The single amount a **Buyer** pays Farm to Home for an **Order** once the produce has reached them: the quantity times the **Agreed Price**, plus the **Delivery Fee**. It is requested when the **Order** is Arrived, or Picked Up for a **Buyer Pickup**, and paying it is the **Buyer**'s confirmation that the produce was received.
_Avoid_: Transaction, GCash payment, deposit

**Problem**:
Short, damaged or wrong produce that a **Buyer** reports at arrival instead of paying, any time while the **Payment** is requested and unpaid, even once it is overdue. It pauses the **Payment** until **Staff** settle it: they set what the **Buyer** owes, from the full amount to nothing, and how much less the **Farmer**'s **Payout** and the **Delivery Fee** **Payout** are. Settling at nothing completes the **Order** with no **Payment**.
_Avoid_: Dispute, complaint, claim

**Payout**:
The share of a **Payment** that Farm to Home sends on, once the **Buyer**'s **Payment** has cleared: the produce amount to the **Farmer**, and the **Delivery Fee** to whoever carried the **Delivery** (the **Mover**, or the **Farmer**). A Payout is only ever paid out of a **Buyer**'s **Payment**, so if the **Buyer** never pays, nobody is paid. Every Payout goes to the one GCash number the **Farmer** or **Mover Manager** gave for Payouts; changing it needs a **Staff** check.
_Avoid_: Disbursement, split, settlement

### Delivery

**Delivery**:
The carrying of one **Order** from the **Farm** to the **Buyer**, either by the **Farmer**, when the **Listing** says the Farmer delivers, or otherwise by a **Mover** that chose it as an **Open Delivery**. The **Buyer** never picks who carries it, and a **Buyer Pickup** is not a Delivery.
_Avoid_: Delivery assignment, assignment

**Open Delivery**:
A **Delivery** that no **Mover** has chosen yet. It appears to **Movers** once the **Farmer** has accepted the **Order**, and leaves once a **Mover** chooses it or, still unchosen on its **Pickup Date**, its **Buyer** is offered cancelling or switching to **Buyer Pickup**.
_Avoid_: Job, job posting, booking

**Delivery Fee**:
What a **Buyer** pays to have one **Order** carried, set by Farm to Home from the **Rate Card** using the road distance from the **Farm** to the **Business** and the weight of the **Order**. It is fixed when the **Farmer** accepts the **Order**.
_Avoid_: Shipping fee, freight, mover fee

**Straight-line distance**:
The distance between two map pins as the crow flies, which is always shorter than the road. A **Mover** may filter **Open Deliveries** by the straight-line distance from its own address to the pickup and drop-off, because no route is fetched for a filter. It is labelled "straight line" wherever it is shown, and it never sets a **Delivery Fee**, which uses the road distance.
_Avoid_: Air distance, crow-fly distance, "distance" on its own when the road is not meant

**Rate Card**:
Farm to Home's table of weight bands, each with a base fee and a per-km rate, from which every **Delivery Fee** is worked out. **Staff** maintain it; **Movers** never set their own rates.
_Avoid_: Price list, tariff

**Buyer Pickup**:
An **Order** that the **Buyer** chooses to collect from the **Farm** with its own transport. It has no **Delivery Fee** and is never offered to **Movers**.
_Avoid_: Self-pickup, collection

**Strike**:
A mark against a **Mover** or a **Buyer** for letting an **Order** down. A **Mover** gets one for releasing a **Delivery** less than 24 hours before its **Pickup Date**, or for not showing up. A **Buyer** gets one for withdrawing less than 24 hours before the **Pickup Date**, not paying within 24 hours of the **Payment** request, or never collecting a **Buyer Pickup**; **Staff** may also give one when they cancel an **Order**. Refusing the produce at arrival without reporting a **Problem** is simply not paying, so it gives the late-payment Strike and no other. **Staff** use Strikes to judge whom to trust and when to suspend an **Account**.
_Avoid_: Penalty, demerit

**Rating**:
One party's score of another party on a **Completed** **Order**, 1 to 5 stars with an optional comment, or **No opinion**, given within 7 days of completion (until the end of the seventh Manila day after it): the **Buyer**, the **Farmer** and the **Mover** (when one carried it) each rate the others. An opinion only: it never makes a **Strike**, never blocks the person rated (only **Staff** and the system's own rules do that) and never changes an **Order**. It stays hidden until both people have answered each other or the 7 days end, can be changed until then, and its comment is shown only once **Staff** approve it. A comment **Staff** reject is "Not shown": the person rated never sees it, and its writer sees why and may rewrite it within the 7 days. Each Rating keeps what its **Order** was about (for a **Mover**, the **Trip**'s **Driver** and **Vehicle**), which only the person rated and **Staff** see. An average shows from 3 revealed Ratings with stars.
_Avoid_: Review, feedback, score (on its own)

**No opinion**:
An answer to a **Rating** with no stars and no comment. It counts as answering, so it reveals the other person's Rating, but never counts in an average.
_Avoid_: Skip (that is answering every Rating on an **Order** with No opinion, under **Ratings Due**), N/A

**New Commitment**:
Anything that commits a person to something new: a **Buyer** proposing an **Order**; a **Farmer** posting a **Listing**, changing its price or stock, or putting it back on sale; a **Mover** choosing a **Delivery** or a **Consolidation Group**, or planning a **Trip**. It waits while **Ratings Due**, and for a **Buyer** also while a **Payment** is overdue or after an **Order** was closed Unpaid. Work already under way is never held back: accepting or declining **Orders**, taking a **Listing** down or deleting it, picking up and delivering, paying, reporting a **Problem**, giving back a **Delivery**.
_Avoid_: New business (a **Business** is a **Buyer**'s company)

**Ratings Due**:
A person's state from day 3 after a **Completed** **Order** (Manila days) until they have answered everyone they rate on it, by rating or skipping, or its 7 days end: the rating screen comes first when they open the app or sign in, and they cannot make a **New Commitment** until they answer. Work already under way, paying, **Payouts**, **Problems**, reviews and messages always carry on. Skipping ("Skip this Order", "Skip all") answers everyone not yet answered with **No opinion**; it is final for that **Order**. Only the person's own answers clear it; **Staff** never have Ratings Due. By text, a **Farmer** rates and skips with the **SMS Commands** `RATE` and `SKIP`; while due, `LIST`, `STOCK`, `PRICE` and `ON` get a text asking them to rate first, and an **SMS-only Account** is texted once a day with the **Orders** to rate. Nobody gets more than one Ratings Due **Text** a day.
_Avoid_: Rating lock, rating block

**Rating Review**:
A rated person's request that **Staff** look again at one **Rating** they believe is unfair, once per **Rating**, with a reason. **Staff** may remove its stars (they no longer count in any average, though **Staff** still see them), its comment or both, or keep it with a note; the person who asked is told.
_Avoid_: Appeal, dispute (that is a **Problem**)

**Strike Review**:
A **Buyer**'s or **Mover**'s request that **Staff** look again at one of their **Strikes** because they believe it was a mistake. They see why each Strike was given and what to do next, and may ask for one review per Strike, within 30 days of it. **Staff** either remove the Strike, so it no longer counts against them though **Staff** still see it in the history, or keep it with a reply; either way they are told.
_Avoid_: Appeal, dispute (that is a **Problem**)

**Vehicle**:
A vehicle a **Mover** owns or uses, with a cap on the weight and volume it can carry, which its **Mover Manager** sets (never a **Driver**). A **Trip** is held to the weight cap only; the volume cap is information for the **Mover Manager**, because produce carries no volume. The weight cap also shows the **Mover** which **Open Deliveries** and **Consolidation Groups** fit one of its Vehicles: a load fits when its weight is at or under the cap.
_Avoid_: Truck, unit

**Carrier**:
A **Driver** together with the **Vehicle** they are manning, paired by the **Mover Manager** for each **Trip**; a **Mover** runs one or more Carriers.
_Avoid_: Crew, logistics person

**Trip**:
One run by a **Carrier** that picks up and drops off one or more **Deliveries**, from different **Farms** to different **Buyers**, up to its **Vehicle**'s cap.
_Avoid_: Manifest, route, run

**ETA**:
An estimate of when a **Delivery** reaches the **Business**, from the road travel time quoted with its **Delivery Fee**. Before pickup it is only the day (the same day as the **Pickup Date**), never a clock time; once Picked Up it is the pickup time plus the travel time. Always shown labelled as an estimate, and not shown at all when the travel time is unknown.
_Avoid_: Arrival time, delivery time, schedule

**Consolidation Group**:
Two or more **Open Deliveries** that Farm to Home suggests one **Mover** carries together: the same drop-off area (the same town, or the same **Business**), pickups in the same province, and **Pickup Dates** within 3 days, or within the shortest shelf life among their **Crop Types** if that is shorter. Worked out from the current **Open Deliveries** whenever they are shown, never imposed: a **Mover** may choose the whole group, all or nothing, or its **Deliveries** one by one, and **Pickup Dates** and **Strikes** are unchanged. The window is an estimate. A **Buyer** sees only how many other **Orders** theirs travels with.
_Avoid_: Batch, bundle, pool (for a **Farmer**'s view, say nearby **Farms**), load (a heavy enough group is a **Ready Load**)

**Shared pickup**:
A **Farmer**'s word that one **Order** may travel with **Orders** from nearby **Farms**: **Consolidation Groups** that hold such an **Order** are suggested to **Movers** first. Before choosing, the **Farmer** sees how many other **Farms** in the same town ship to the same drop-off area in one window, and their total weight, never which **Farms** they are. Copy says "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner", never a promise. **Farmers** say it in the app or with the **SMS Commands** `SHARE` and `NOSHARE`, and are reminded once per **Order** when nearby **Farms** ship the same way.
_Avoid_: Pooling (in copy for people), carpool

**Weight Threshold**:
The weight at which **Staff** judge a **Consolidation Group** worth dispatching, set for each destination province, with a default for every other province. The same for every **Mover**; not a **Vehicle**'s weight cap, and there is no per-**Mover** load percentage.
_Avoid_: Minimum load, quota

**Ready Load**:
A **Consolidation Group** whose total weight has reached the **Weight Threshold** of the province it goes to. **Movers** whose saved filters it matches are told of it once. A signal, not a lock: a lighter group can still be chosen.
_Avoid_: Full truck, dispatch

**Suggested Stop Order**:
The order in which Farm to Home suggests a **Trip** visits its stops: every pickup first, ending at the **Farm** nearest the drop-offs, then the drop-offs in order of travel time. It is worked out from road travel times and is only a suggestion; the **Mover Manager** may keep or save their own order instead, which replaces it and stays until they ask for a new suggestion. A Suggested Stop Order is dropped when a **Delivery** leaves the **Trip**; the **Mover Manager**'s own order is kept for the rest.
_Avoid_: Optimized route, route plan, routing

### SMS

**Text**:
One SMS that Farm to Home sends to or receives from an **Account**'s phone: at most 160 characters of plain ASCII, always worded from the **Message Catalogue**. Texts go only to a phone that is **Verified** with its **Account**.
_Avoid_: Message (that is a conversation message), SMS notification

**Message Catalogue**:
The one list of every **Text** Farm to Home sends, by message id, with each message in every SMS language. English is the only SMS language now; a new language is new catalogue entries, never new code. Command words are the same in every language.
_Avoid_: Templates, translations

**SMS Setting**:
Whether an **Account** gets **Texts**, in which SMS language, and for which notifications. It is off until the **Account** turns it on.
_Avoid_: SMS opt-in, subscription

**SMS Command**:
A **Text** a **Farmer** sends Farm to Home to see or change something, such as `ORDERS`, `LIST`, `ACCEPT`, `RATE` or `YES`, from the phone of their **Verified** **Account**. The words are the same in every SMS language, and an optional `FTH` before them is ignored.
_Avoid_: SMS keyword, text command

**Confirmation Code**:
The one-time 4-digit code Farm to Home texts back for an **SMS Command** that changes something; the change happens only when the **Farmer** replies `YES` and the code from the same phone within 10 minutes. It is never a **Verification Code**.
_Avoid_: OTP, PIN, SMS code

**SMS-only Account**:
A **Farmer**'s **Account** that **Staff** registered for someone without a smartphone. **Texts** are on, every **Order** notification that concerns the **Farmer** is texted by default, no app password is shown, and the **Farmer** verifies it by texting `VERIFY` and the mailed **Verification Code**.
_Avoid_: Offline account, feature-phone account

**Crop Alias**:
Another name a **Farmer** may text for a crop type in an **SMS Command**, such as "kamatis" for Tomato, usually its local name. **Staff** keep the list; a name belongs to one crop type only.
_Avoid_: Synonym, nickname

**SMS Tester**:
The **Staff** page for trying two-way SMS on a test server while no real SMS provider is set: a tester sends a **Text** as any phone, handled as if that phone had texted Farm to Home, and reads the latest **Texts** with **Confirmation Codes** in full. It lets its holder act as any **Farmer** by text, so it is for test servers only, needs its own permission and is audited. It is gone once a real provider is set.
_Avoid_: Fake SMS page (that is the local-development page), SMS simulator

### Push

**Push**:
A notification shown on an **Account**'s **Device** while the app is closed, with the same title and words as in the app's notifications. Every notification is pushed, unless the **Account** turned pushes off.
_Avoid_: Alert, FCM message

**Device**:
A phone on which an **Account** signed in to the app and let it show notifications; Farm to Home knows it only by the token the phone gave. A phone is the **Device** of one **Account** at a time, the last one to sign in on it. Signing out removes it, and so does FCM saying the app is gone from the phone.
_Avoid_: Token (that is how a Device is known), handset

### Messaging

**Conversation**:
The private chat between two **Accounts** of different roles (a **Farmer** and a **Buyer**, a **Farmer** and a **Mover Manager**, or a **Buyer** and a **Mover Manager**), one per pair, not per **Order**. Either person may block the other or report the conversation to **Staff**.
_Avoid_: Thread, chat room, inbox

**Block**:
What one person in a **Conversation** sets on the other. While either has blocked the other, neither can message the other and they do no new business together: a **Buyer** doesn't see or order a **Farmer**'s **Listings** or profile, and a **Mover** doesn't see, isn't told of and can't choose an **Open Delivery** whose **Farmer** or **Buyer** is the other person, nor can a **Buyer** name that **Mover**. To the person blocked, what is hidden looks as if it isn't there. **Orders** already made between them carry on to their end. It lasts until whoever set it unblocks; once neither blocks the other, everything shows again.
_Avoid_: Ban (that is **Staff**'s), mute

**Unsent Message**:
A message in a **Conversation** that its sender took back within the unsend limit (15 minutes by default). Both people see "Message unsent" in its place, with no text and no photos; **Staff** still see what it said on the conversation's report. Only the sender can unsend, and never after the limit.
_Avoid_: Deleted message, recalled message
