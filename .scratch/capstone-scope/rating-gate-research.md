# Rating gate: mandatory, gated or optional ratings?

Research for `.scratch/capstone-scope/issues/37-ratings-after-delivery.md`: should a Buyer, Farmer or Mover who hasn't rated a Completed Order within 7 days be blocked from the app until they rate?

I checked every source on 2026-12-20 with web search and fetch. Where a page loads only with JavaScript, refused the fetch, or I could see only a search-engine summary of it, this file says so. "Not found" means I found no primary source for the fact. Nothing here is filled in from memory.

## Answer

The evidence points to **a soft gate with nudges, not a full lock**. Neither Apple's nor Google's rules forbid requiring an in-app rating of another user. Their bans on forcing ratings cover **app-store** reviews only. So the choice is about design, not compliance.

On data quality, research gives a real argument for pushing people to rate. Voluntary ratings come from a self-selected group and are skewed. Silence often hides bad experiences. Ratings collected with an incentive, a reminder, or a forced condition are less extreme and closer to the true distribution (Marinescu et al. 2021; Fradkin & Holtz 2023; Dellarocas & Wood 2008). Glassdoor's "Give-to-Get" is a long-running gate, and the peer-reviewed study of it found that it reduced bias. But it blocks only access to *more content*, never something the user already has in progress.

Against a full lock, research on forced answering finds that it increases dropout and lowers answer quality, through reactance (Décieux et al. 2015; Sischka et al. 2022). HCI research names "requiring the user to perform a certain action to access (or continue to access) certain functionality" as the *forced action* dark pattern (Gray et al. 2018). None of the platforms I checked (Uber, Grab, Lalamove, Airbnb, eBay, Shopee) publishes a rule that blocks further use until you rate. Uber's own post says only that riders are *reminded* to rate before requesting the next trip.

I found **no study** that measures churn or app-store reviews after a marketplace introduced a mandatory peer-rating gate. That gap matters. The data-quality gain is documented; the cost to how the app is received is not.

**Recommendation:**

- Nudges at completion and at day 5.
- Then a **soft gate** that asks for the pending rating when the user tries to start new business (propose an Order, choose a Delivery). It never touches Orders in progress, payments, payouts or messages.
- The gate should offer an explicit "I'd rather not rate this one" that clears it, so nobody is pushed into a random star.
- Keep the hidden-until-both-rate rule already planned in ticket 37.

The decline option is my inference from the survey research, not a tested result.

## 1. Platform rules (Apple App Store, Google Play)

### Apple: App Store Review Guidelines (page "Last updated: October 16, 2026")

Source: https://developer.apple.com/app-store/review/guidelines/ (checked 2026-12-20)

- **3.2.2(x)**, listed as unacceptable: "Apps must not force users to rate the app, review the app, download other apps, or other store-related actions in order to access functionality, content, or use of the app. Apps may otherwise incentivize users to take specific actions within apps (such as by completing a level or watching an ad)."
- **5.6.1 App Store Reviews:** "Use the provided API to prompt users to review your app; this functionality allows customers to provide an App Store rating and review without the inconvenience of leaving your app, and we will disallow custom review prompts."
- **5.6.3 Discovery Fraud:** "Manipulating any element of the App Store customer experience such as charts, search, reviews, or referrals to your app erodes customer trust and is not permitted."
- **Section 3 intro:** apps that "manipulate reviews, inflate your chart rankings with paid, incentivized, filtered, or fake feedback" risk expulsion from the Developer Program.

**Scope:** every one of these rules is about rating or reviewing *the app* on the App Store ("store-related actions"). None mentions a marketplace's own ratings of other users. 3.2.2(x) goes on to say apps "may otherwise incentivize users to take specific actions within apps". **Not found:** any Apple text that addresses gating an in-app action, such as rating a seller, behind another action. How App Review would judge a full lock is also not found.

**Not found:** Apple's StoreKit page "Requesting App Store reviews" (https://developer.apple.com/documentation/storekit/requesting-app-store-reviews) and the HIG page "Ratings and reviews" (https://developer.apple.com/design/human-interface-guidelines/ratings-and-reviews) load only with JavaScript; the fetch returned the titles only. Their limits on how often the system prompt is shown are therefore **not confirmed** here.

### Google Play

Policy: "User Ratings, Reviews, and Installs", https://support.google.com/googleplay/android-developer/answer/9898684?hl=en (checked 2026-12-20)

- "We prohibit any manipulation of ratings, reviews, or install counts." This "includes incentivizing feedback, using forced pop-ups, or paying for fake reviews."
- Key considerations: "Don't offer rewards or incentives for ratings or reviews." "Don't use deceptive pop-ups or force users to rate your app." "Prompt users to leave a rating in a clear, non-deceptive way."
- The example of a violation is a notification that offers a discount for a high rating.

**Scope:** this policy covers ratings of the app on Google Play ("influence an app's placement on Google Play"). It doesn't address ratings that users of a marketplace give each other inside the app.

Developer guide: Play In-App Review API, https://developer.android.com/guide/playcore/in-app-review (checked 2026-12-20)

- "Don't prompt the user excessively for a review."
- "Your app shouldn't ask the user any questions before or while presenting the rating button or card, including questions about their opinion (such as "Do you like the app?") or predictive questions (such as "Would you rate this app 5 stars")."
- Google Play enforces a time-bound quota on how often the dialog shows. The exact value is not published and can change.
- "you should not have a call-to-action option (such as a button) to trigger the API".

### What this means for us

- A gate on rating *another user* (Farmer, Buyer, Mover) is not covered by either store's ban on forced ratings.
- **Never mix the two.** Don't show the App Store or Play review prompt as part of the peer-rating gate. Don't show it only to users who just gave 4 or 5 stars. Google forbids asking any opinion question before its card, and both stores forbid forcing or filtering store ratings.

### Other law checked

- **Philippines, RA 11967 (Internet Transactions Act of 2023),** https://lawphil.net/statutes/repacts/ra2023/ra_11967_2023.html (checked 2026-12-20). The Act contains no sentence with "review", "rating" or "feedback".
- **Not found:** a Philippine rule on in-app rating prompts.
- **Not found:** the EU Digital Services Act Art. 25 text on interface design. EUR-Lex returned an empty page. It would not bind a Philippine-only app anyway.

## 2. How major two-sided platforms handle it

Nowhere did I find a published rule that blocks further use of the app until a rating is given.

| Platform | Prompt | Required before further use? | Window / other rules | Source (checked 2026-12-20) |
|---|---|---|---|---|
| **Uber** (riders) | "Riders will also be reminded to rate every trip before requesting their next." Expected result: "the majority of your trips to be rated". | **A reminder, not stated as a block.** Whether it can be skipped is not stated. A rating is optional, but "riders will be required to provide feedback on all trips rated 4 stars or below." | Driver average = "an average of the last 500 ratings"; low ratings caused by things like traffic "will not count towards your average". | Uber blog, 16 Nov 2017: https://www.uber.com/us/en/blog/180-days-change-ratings-experience/ ; Uber driver basics (Canada): https://www.uber.com/ca/en/drive/basics/how-ratings-work/ |
| **Uber** (general) | Riders and drivers are "given the opportunity to rate one another". "If you never rate your drivers, you may see your own rating fall." | Not stated | Uber Help "Rating FAQs" says nothing on whether rating is required | https://www.uber.com/eg/en/blog/how-the-uber-rating-system-works/ (22 Nov 2018); https://help.uber.com/h/0539e772-747c-49a7-8c26-f28c65e6f14d |
| **Uber** (drivers rating riders) | Third-party guides and forums say drivers must rate the rider before the next request | **Not confirmed** from any Uber page | — | Not found on uber.com |
| **Grab** (passengers, Malaysia) | "Passengers will now be asked to rate and provide feedback at the end of their trip." Feedback is asked "on all trips that was rated unsatisfactory." | Not stated | — | Grab MY driver blog, 15 Feb 2019: https://www.grab.com/my/blog/driver/updated-passenger-rate-trip-and-tipping/ |
| **Grab** (drivers, Malaysia) | Prompt at the end of a trip; if missed, rate "at the Job History section within 72 hours" | Optional by implication: you can rate later. Not stated outright | "after 72 hours, you will not be able to rate anymore" | Grab MY blog (Malay), 17 Jun 2020: https://www.grab.com/my/ms/blog/driver/new-rating-feature/ |
| **Grab** (drivers, **Philippines**) | Trip Review after drop-off; if it doesn't show, use Job History | "Pwede" ("can") give feedback: optional wording | Feedback only for trips within 7 days; a rating "ay final na" (is final, can't be changed) | Grab PH driver blog, 1 Mar 2019: https://www.grab.com/ph/blog/driver/car/tripreview/ |
| **Grab** (passengers, current help centre) | — | **Not found.** help.grab.com passenger pages load only with JavaScript (fetch got "Oops! Something went wrong") | — | https://help.grab.com/passenger/en-ph/360001140167 ; https://help.grab.com/passenger/en-my/360026391211 |
| **Lalamove** (**Philippines**) | "After the order has been completed, you will be prompted to rate the driver." | **Not stated.** You can rate later from the order details, and change a rating with the pencil icon | — | https://www.lalamove.com/en-ph/faq |
| **Airbnb** | "both the guest and their host will be prompted to leave a review" | Not stated as required | "Both parties will have 14 days after checkout to submit their review." "Reviews are only posted after both parties have submitted their reviews" (or when the 14 days end) | Airbnb Help "Reviews for homes": https://www.airbnb.com/help/article/13 |
| **eBay** (buyers) | Email reminder: "we'll send you an email reminding you to leave feedback for your seller" | Optional ("can") | Up to 60 days from receiving the item (90 from purchase if no delivery date). eBay may add automated positive feedback for successful transactions | https://www.ebay.com/help/buying/leaving-feedback-sellers/leaving-feedback-sellers?id=4007 |
| **eBay** (sellers) | "We recommend you leave feedback as soon as they've paid" | Optional | "As a seller, you can only leave positive feedback for buyers." Up to 90 days | https://www.ebay.com/help/selling/leaving-feedback-buyers/leaving-feedback-buyers?id=4078 |
| **Shopee** (**Philippines**) | Rate once the order is "Completed" | Not stated as required. But "You must rate all 3 areas before submitting" (Product Quality, Seller Service, Delivery Speed) | **Incentive:** up to 0.2 Shopee Coins (≥100 characters + 1 photo), 0.4 with a video. Rating deadline not stated | https://help.shopee.ph/portal/4/article/82883-[Product-Ratings]-How-do-I-rate-and-review-a-product |
| **Lazada** (Philippines) | Search snippet of the Help Center: "Go to 'My Order' and click on 'To Review'" | **Not found** | A seller-community FAQ, per search summary, gives a 30-day buyer window; **not confirmed** (page returned HTTP 500) | https://helpcenter.lazada.com.ph/ (search result only); https://community.lazada.com.ph/article/faqs-to-be-reviewed-tab-in-asc-1025600-hc (fetch failed) |
| **Glassdoor** (not a two-sided marketplace) | "Give-to-Get": after viewing three pieces of content, the user "is forced to submit a piece of content themselves in order to continue viewing additional content" | **Yes: a gate, but only on viewing *more* content.** About 24% of reviews (Jan 2018) came right after the gate | In place since 2007 | Described in Marinescu et al. (IZA DP 11367, full text): https://repec.iza.org/dp11367.pdf |

The common patterns are:

- a prompt right after completion
- a reminder by email or at the next booking
- rating still possible later from history, within a window (Grab PH: 7 days for drivers; Grab MY: 72 hours; Airbnb: 14 days; eBay: 60 or 90 days)
- a required *reason* for low ratings (Uber, Grab)
- incentives (Shopee Coins)
- simultaneous reveal (Airbnb)

## 3. Research on reputation systems

### Voluntary ratings are biased; silence hides bad experiences

- **Resnick & Zeckhauser (2002)**, eBay 1999 data: "feedback was provided more than half the time"; "well beyond reasonable expectation, it was almost always positive"; "there was a high correlation between buyer and seller feedback, suggesting that the players reciprocate and retaliate." In M. R. Baye (ed.), *The Economics of the Internet and E-Commerce*, Advances in Applied Microeconomics 11, 127–157. https://presnick.people.si.umich.edu/papers/ebayNBER/index.html
- **Dellarocas & Wood (2008)**, *Management Science* 54(3):460–476, doi:10.1287/mnsc.1070.0747. "Most online feedback mechanisms rely on voluntary reporting of privately observed outcomes". The authors draw information from transactions where partners "choose to remain silent". They find "eBay traders are more likely to post feedback when satisfied than when dissatisfied", so the ">99%" positive rate overstates how safe trading is. https://ideas.repec.org/a/inm/ormnsc/v54y2008i3p460-476.html
- **Nosko & Tadelis**, NBER WP 20830 (2015); *Quantitative Marketing and Economics* 24(1), 2026. Abstract: "reputations will be biased", and buyers "may draw conclusions about the quality of the platform from single transactions". https://econpapers.repec.org/RePEc:nbr:nberwo:20830. The "effective percent positive" measure (positive ÷ all transactions, so that silence counts) appears in search summaries but **not confirmed** from the paper itself: nber.org refused the fetch.
- **Zervas, Proserpio & Byers (2021)**, *Marketing Letters* 32(1):1–16, doi:10.1007/s11002-020-09546-4. "nearly 95% of Airbnb properties boast an average star-rating of either 4.5 or 5 stars", against "only about 85%" on TripAdvisor. https://ideas.repec.org/a/kap/mktlet/v32y2021i1d10.1007_s11002-020-09546-4.html
- **Filippas, Horton & Golden (2022), "Reputation Inflation"**, *Marketing Science* 41(4):733–745, doi:10.1287/mksc.2022.1350. "average buyer ratings of sellers have grown substantially more positive over time in five online marketplaces"; "much of the observed increase in ratings is attributable to reputation inflation." https://econpapers.repec.org/RePEc:inm:ormksc:v:41:y:2022:i:4:p:733-745. The details on private versus public feedback, and on bad public feedback costing the rater, come from search summaries of working-paper versions only: **not confirmed**.
- **Garg & Johari**, "Designing Informative Rating Systems: Evidence from an Online Labor Market" (arXiv 1810.13028, rev. 22 Jul 2019). Ratings "are often highly inflated". "Positive-skewed verbal rating scales yield rating distributions that significantly reduce rating inflation." https://arxiv.org/abs/1810.13028

### Reciprocity and retaliation: simultaneous reveal works

- **Bolton, Greiner & Ockenfels (2013), "Engineering Trust"**, *Management Science* 59(2):265–285, doi:10.1287/mnsc.1120.1609. "Reciprocity in feedback giving distorts the production and content of reputation information in a market". Using eBay patterns and lab experiments, the authors find that redesigning feedback flows gives more accurate information, more trust and more efficient trade. https://econpapers.repec.org/RePEc:inm:ormnsc:v:59:y:2013:i:2:p:265-285
- **Fradkin, Grewal & Holtz (2021)**, *Marketing Science* 40(6):1013–1029, doi:10.1287/mksc.2021.1311. Airbnb experiment: "Feedback was hidden until both parties submitted a review in the treatment group." It increased total reviewing and reduced retaliation and reciprocation, which led to lower (more honest) ratings. "The effects of the policy on feedback did not translate into reduced adverse selection on the platform." https://ideas.repec.org/a/inm/ormksc/v40y2021i6p1013-1029.html
- **Klein, Lambertz & Stahl (2016)**, *Journal of Political Economy* 124(6):1677–1713, doi:10.1086/688875. After eBay improved market transparency, there was "a significant increase in buyer satisfaction with seller performance, but not to an increase in seller exit". https://econpapers.repec.org/RePEc:ucp:jpolec:doi:10.1086/688875. That the change was eBay removing sellers' negative feedback for buyers comes from a search snippet of the paper: **not confirmed** from the full text. eBay's current help page does confirm sellers "can only leave positive feedback for buyers" (see section 2).
- **Implication:** ticket 37 already plans hidden-until-both-rate, and this evidence supports it. It matters more if ratings are pushed: a gate makes everyone rate, so the counterpart's rating mustn't be visible first.

### Pushing people to rate (reminders, incentives, forcing): more ratings, less selection bias

- **Marinescu, Klein, Chamberlain & Smart**, "Incentives Can Reduce Bias in Online Reviews", IZA DP 11367 (Feb 2018); *Journal of Experimental Psychology: Applied* 27(2):393–407 (2021). https://www.iza.org/publications/dp/11367/incentives-can-reduce-bias-in-online-reviews ; full text https://repec.iza.org/dp11367.pdf
  - Glassdoor's gated "Give-to-Get" reviews against voluntary ones: voluntary reviews "are 1.4 percentage points more likely to be one star, and 4.3 percentage points more likely to be five star compared to incentivized GTG reviews".
  - MTurk experiment: in the Forced condition, refusing meant losing base pay, and "no participant in these conditions terminated their participation". Voluntary ratings were lower (M = 2.30, SD = 1.89) than forced ones (M = 4.02, SD = 0.86).
  - The introduction states "voluntary reviews are 0.6 stars lower than forced reviews (p < 0.05)". That number differs from the reported means; I could not reconcile the two from the text.
  - The authors treat forced reviews as "the best measure of the 'true' distribution". They describe the Hu et al. (2009) CD study as using "a strategy similar to ours": Amazon's J-shaped ratings against a group that "had to review the CD". I could **not** open Hu, Zhang & Pavlou, *CACM* 52(10), 2009 itself (403).
- **Fradkin & Holtz (2023), "Do Incentives to Review Help the Market?"**, *Marketing Science* 42(5):853–865, doi:10.1287/mksc.2023.1439. https://econpapers.repec.org/RePEc:inm:ormksc:v:42:y:2023:i:5:p:853-865 ; preprint https://arxiv.org/abs/2112.09783 (full text read)
  - The control group got Airbnb's standard reminder email; the treatment group got the same email plus a $25 coupon.
  - "The incentivized first review policy increased the review rate by 53% and resulted in reviews with a lower average rating."
  - There was no detectable effect on nights sold or revenue, and "Measures of transaction quality in the treatment group fall".
  - Even with the coupon, "many lower quality transactions (expensive trips and those with customer complaints) are not reviewed".
- **Brandes, Godes & Mayzlin**, "Extremity Bias in Online Reviews: The Role of Attrition", *Journal of Marketing Research* 59(4):675–695 (2022). According to search summaries, a reminder email from a travel platform reduced review extremity: people with moderate experiences drop out of reviewing. **Not confirmed** from a primary page (sciencegate 403, econbiz bot wall).
- **Askalidis & Malthouse**, "Understanding and Overcoming Biases in Customer Reviews" (arXiv 1604.00417, 2016). Customers prompted by email "submit, on average, up to 0.5 star higher ratings than self-motivated web reviewers", and email-prompted reviews "remain stable over time". https://arxiv.org/abs/1604.00417
- **Burtch, Hong, Bapna & Griskevicius (2018)**, *Management Science* 64(5):2065–2082. "financial incentives are more effective at inducing larger volumes of reviews", "social norms have a greater effect on the length of reviews", and "The combination ... yields the greatest overall benefit." https://ideas.repec.org/a/inm/ormnsc/v64y2018i5p2065-2082.html

### Do forced ratings become random or careless?

- **Décieux, Mergener, Neufang & Sischka (2015)**, *Psihologija* (BiB lists it as 40(4):311–326), doi:10.2298/PSI1504311D. "requiring participants answer every question increases dropout rates" and "decreases quality of answers"; "respondents typically have plausible reasons for not answering questions." https://bib.bund.de/Publikation/2015/Implementation-of-the-forced-answering-option-within-online-surveys.html?nn=1210484
- **Sischka, Décieux, Mergener, Neufang & Schmidt (2022)**, *Social Science Computer Review* 40(2):405–425, doi:10.1177/0894439320907067. "FA increased state reactance and questionnaire dropout as well as reduced answer length in open-ended questions"; "Results of survival and mediation analyses corroborate negative FA effects on data quality". The abstract also mentions earlier evidence of faking. https://bib.bund.de/Publikation/2022/The-Impact-of-Forced-Answering-and-Reactance-on-Answering-Behavior-in-Online-Surveys.html?nn=1209660
- **Caveat:** these are surveys, where forcing is per question. The marketplace studies above find forced or incentivized ratings *less* biased than voluntary ones. Both can be true: forcing brings in the silent moderate majority, and it also pushes some people into low-effort answers. **Not found:** any study that measures random or careless star ratings under a marketplace rating gate.
- **Bias that a gate won't fix:** customer ratings can carry customers' biases into how workers are judged. Rosenblat, Levy, Barocas & Hwang, "Discriminating Tastes", Data & Society, 19 Oct 2016; *Policy & Internet* 9(3), 2017. https://datasociety.net/library/discriminating-tastes-customer-ratings-as-vehicles-for-bias/. This bears on Movers, if ratings ever feed Strikes or deactivation.

## 4. Mandatory feedback, frustration and churn

- **Direct evidence: not found.** I found no study and no platform report that measures churn, satisfaction or app-store reviews after a marketplace made peer ratings mandatory or gated.
- **Closest evidence:**
  - Forced answering raises dropout through reactance (Décieux 2015; Sischka 2022, above).
  - Glassdoor has run its Give-to-Get gate since 2007, but the study of it doesn't measure user loss (Marinescu et al.).
  - In the MTurk forced condition nobody quit, but participants were paid and would lose that pay (Marinescu et al.).
- **Design ethics:** Gray, Kou, Battles, Hoggatt & Toombs, "The Dark (Patterns) Side of UX Design", CHI 2018 (full text read), https://par.nsf.gov/servlets/purl/10057203
  - **Forced action:** "Requiring the user to perform a certain action to access (or continue to access) certain functionality."
  - **Nagging:** "a repeated intrusion during normal interaction, where the user's desired task is interrupted one or more times by other tasks not directly related to the one the user is focusing on."
  - A full lock matches the first definition. Repeated pop-ups risk the second.
- **Store guidance:** Google's in-app review guide says not to prompt "excessively" in order to "minimize user frustration" (section 1).

## Implications for ticket 37 (inference, not research findings)

1. **Full lock:** not recommended. No platform I checked does it. It matches the "forced action" pattern. It would block payments, payouts, messages and Orders in progress, which the owner already wants protected.
2. **Soft gate:** supported in spirit by Glassdoor's gate (blocks only *new* access) and Uber's "reminded to rate every trip before requesting their next". It brings in the silent moderate majority, which the bias research says voluntary ratings miss.
3. **Escape hatch:** offer an explicit "I'd rather not rate this Order" that clears the gate. Record declines for Staff. This follows Décieux et al.: people have "plausible reasons for not answering". A forced star from someone who has no opinion adds noise.
4. **Keep the rating open while the gate is up.** If the rating window closes at day 7 and the gate starts at day 7, a user could be blocked with no way to unblock. Grab PH (7 days), Grab MY (72 h) and Airbnb (14 days) all close their windows; none of them gates.
5. **Simultaneous reveal:** keep hidden-until-both-rate (Fradkin et al. 2021; Bolton et al. 2013). For low ratings, consider asking for a reason, as Uber and Grab do.
6. **Keep the app-store prompt separate.** Never trigger the App Store or Play review prompt from the rating flow, and never only after a high peer rating (Apple 3.2.2(x) and 5.6; Google Play policy and in-app review guide).
7. **Farmers on SMS:** an in-app gate can't reach a Farmer who works only by SMS. Deciding how the gate applies to them is a product decision; no source covers it.
8. For the API guide note the owner asked for: the mobile developers need the gate's scope (which actions it blocks and which it never blocks), the decline option and the reminder schedule.

## Sources

All checked 2026-12-20.

**Platform rules**
- Apple App Store Review Guidelines (last updated 16 Oct 2026): https://developer.apple.com/app-store/review/guidelines/
- Apple StoreKit "Requesting App Store reviews" (JavaScript only, not readable): https://developer.apple.com/documentation/storekit/requesting-app-store-reviews
- Apple HIG "Ratings and reviews" (JavaScript only, not readable): https://developer.apple.com/design/human-interface-guidelines/ratings-and-reviews
- Google Play "User Ratings, Reviews, and Installs": https://support.google.com/googleplay/android-developer/answer/9898684?hl=en
- Android Developers, Play In-App Review API: https://developer.android.com/guide/playcore/in-app-review
- Philippines RA 11967, Internet Transactions Act of 2023: https://lawphil.net/statutes/repacts/ra2023/ra_11967_2023.html

**Platform help pages**
- Uber blog, 180 days of change (16 Nov 2017): https://www.uber.com/us/en/blog/180-days-change-ratings-experience/
- Uber blog, how the rating system works (22 Nov 2018): https://www.uber.com/eg/en/blog/how-the-uber-rating-system-works/
- Uber driver basics, how ratings work (Canada): https://www.uber.com/ca/en/drive/basics/how-ratings-work/
- Uber Help, Rating FAQs: https://help.uber.com/h/0539e772-747c-49a7-8c26-f28c65e6f14d
- Grab MY, fairer and more accurate ratings (15 Feb 2019): https://www.grab.com/my/blog/driver/updated-passenger-rate-trip-and-tipping/
- Grab MY, new rating feature (17 Jun 2020): https://www.grab.com/my/ms/blog/driver/new-rating-feature/
- Grab PH, Trip Review (1 Mar 2019): https://www.grab.com/ph/blog/driver/car/tripreview/
- Grab TH, rate your trip: https://www.grab.com/th/en/rateyourtrip/
- Grab passenger help (JavaScript only, failed): https://help.grab.com/passenger/en-ph/360001140167 , https://help.grab.com/passenger/en-my/360026391211
- Lalamove PH FAQ: https://www.lalamove.com/en-ph/faq
- Airbnb Help, Reviews for homes: https://www.airbnb.com/help/article/13
- eBay, leaving feedback for sellers: https://www.ebay.com/help/buying/leaving-feedback-sellers/leaving-feedback-sellers?id=4007
- eBay, leaving feedback for buyers: https://www.ebay.com/help/selling/leaving-feedback-buyers/leaving-feedback-buyers?id=4078
- Shopee PH, how do I rate and review a product: https://help.shopee.ph/portal/4/article/82883-[Product-Ratings]-How-do-I-rate-and-review-a-product
- Shopee SG, product review coins: https://help.shopee.sg/s/article/How-and-when-do-I-rate-sellers-1542975930897
- Lazada PH seller community FAQ (HTTP 500, not read): https://community.lazada.com.ph/article/faqs-to-be-reviewed-tab-in-asc-1025600-hc

**Research**
- Resnick & Zeckhauser 2002: https://presnick.people.si.umich.edu/papers/ebayNBER/index.html
- Dellarocas & Wood 2008: https://ideas.repec.org/a/inm/ormnsc/v54y2008i3p460-476.html
- Bolton, Greiner & Ockenfels 2013: https://econpapers.repec.org/RePEc:inm:ormnsc:v:59:y:2013:i:2:p:265-285
- Klein, Lambertz & Stahl 2016: https://econpapers.repec.org/RePEc:ucp:jpolec:doi:10.1086/688875
- Nosko & Tadelis (NBER WP 20830): https://econpapers.repec.org/RePEc:nbr:nberwo:20830
- Zervas, Proserpio & Byers 2021: https://ideas.repec.org/a/kap/mktlet/v32y2021i1d10.1007_s11002-020-09546-4.html
- Filippas, Horton & Golden 2022: https://econpapers.repec.org/RePEc:inm:ormksc:v:41:y:2022:i:4:p:733-745
- Garg & Johari (arXiv 1810.13028): https://arxiv.org/abs/1810.13028
- Fradkin, Grewal & Holtz 2021: https://ideas.repec.org/a/inm/ormksc/v40y2021i6p1013-1029.html
- Fradkin & Holtz 2023: https://econpapers.repec.org/RePEc:inm:ormksc:v:42:y:2023:i:5:p:853-865 ; https://arxiv.org/abs/2112.09783
- Marinescu, Klein, Chamberlain & Smart: https://www.iza.org/publications/dp/11367/incentives-can-reduce-bias-in-online-reviews ; https://repec.iza.org/dp11367.pdf
- Brandes, Godes & Mayzlin 2022 (search summaries only): https://www.sciencegate.app/document/10.1177/00222437211073579
- Askalidis & Malthouse (arXiv 1604.00417): https://arxiv.org/abs/1604.00417
- Burtch, Hong, Bapna & Griskevicius 2018: https://ideas.repec.org/a/inm/ormnsc/v64y2018i5p2065-2082.html
- Décieux et al. 2015: https://bib.bund.de/Publikation/2015/Implementation-of-the-forced-answering-option-within-online-surveys.html?nn=1210484
- Sischka et al. 2022: https://bib.bund.de/Publikation/2022/The-Impact-of-Forced-Answering-and-Reactance-on-Answering-Behavior-in-Online-Surveys.html?nn=1209660
- Gray et al. 2018 (CHI): https://par.nsf.gov/servlets/purl/10057203
- Rosenblat, Levy, Barocas & Hwang 2016/2017: https://datasociety.net/library/discriminating-tastes-customer-ratings-as-vehicles-for-bias/

## Not confirmed / not found

- Any study or platform report on churn, satisfaction or app-store reviews after a mandatory or gated peer rating.
- Any study of random or careless star ratings under a marketplace gate. The evidence on this is from surveys only.
- Whether Uber's "rate before next request" reminder can be skipped today. Whether Uber drivers must rate riders before the next request (third-party claims only).
- Current Grab passenger rules: window, whether it can be skipped (help centre is JavaScript only).
- Whether Lalamove's prompt can be dismissed.
- Lazada's review window and whether rating is optional.
- Shopee PH's rating deadline.
- Apple's frequency limit for the system review prompt (StoreKit and HIG pages unreadable).
- How Apple App Review would treat a full in-app lock tied to peer ratings.
- Hu, Zhang & Pavlou 2009 (seen only as described in Marinescu et al.).
- Brandes, Godes & Mayzlin 2022 details.
- EPP details in Nosko & Tadelis.
- The private-feedback details in Filippas et al.
- That Klein et al.'s transparency change was eBay removing negative seller-to-buyer feedback.
- EU DSA Art. 25 text.
- The "0.6 stars" figure against the reported means in Marinescu et al., which differ in the paper itself.
