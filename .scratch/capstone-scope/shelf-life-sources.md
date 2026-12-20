# Shelf-life suggestions for Staff: external sources

Research for the owner's Q1: Staff still type the shelf life in days for each Crop Type (`CROP_TYPES.base_shelf_life_days`, see `issues/01-shelf-life-and-freshness.md`). The owner wants the system to **suggest** a number, with the reason and the source.

All pages were checked on **2026-12-20** with web search and fetch. The PDFs were read in full where possible: Handbook 66 and the ACIAR report through `pdftotext`, and the scanned Acedo 1997 paper page by page. Where a site refused automated fetching, this file says so. "Not published" means I found no primary source for the fact. "Not confirmed" means a secondary page or a search summary claimed it, but I could not open the primary source.

## Answer

**Recommendation: ship a curated reference table with the app (approach a), and show Staff a suggestion only where a measured ambient (no cold chain) figure exists.**

- **Why not the obvious sources:** the big authoritative sources (USDA Agriculture Handbook 66; the McGregor tropical-products table reproduced by FAO/UC Davis) give storage life **under refrigeration at the crop's optimum temperature**. For our farmers, who have no cold chain, those numbers overstate shelf life several-fold. Examples: kangkong keeps 10–12 days at 12–14 °C, but only 1 day in the open at 22–27 °C. Eggplant keeps about 14 days at 10–12 °C, but 5 days at ambient in the Philippines.
- **Where the ambient figures are:** the useful ambient figures come from Philippine and Southeast Asian postharvest trials (Acedo 1997, ACIAR HORT/2012/098, CGIAR 2023, Acedo et al. 2009). These are a handful of papers, mostly PDFs (one is scanned), and none has an API.
- **No live API (approach b):** none publishes ambient produce shelf life. USDA FoodKeeper, the only JSON dataset, covers consumer home storage in the US, and its server refused our automated download.
- **LLM only as a helper (approach c):** an LLM call is cheap, but it is non-deterministic and can attach a real-looking citation to a number the source does not contain. I saw this during this research (see the comparison). An LLM can help Admins draft a new row, but a human must check every figure against the cited page before it goes into the table.
- **Coverage:** the table covers 8–10 crops well today. For the rest it should say honestly "no ambient figure published; cold-storage figure is X at Y °C".

## Sources

| # | Source (publisher) | What it gives | Central Luzon crops covered | Ambient (no cold chain) figures? | Licence / terms | Machine-readable? | URL (checked 2026-12-20) |
|---|---|---|---|---|---|---|---|
| 1 | **USDA ARS Agriculture Handbook 66**, *The Commercial Storage of Fruits, Vegetables, and Florist and Nursery Stocks*, revised Feb 2016, eds. Gross, Wang, Saltveit | 17 chapters + 138 commodity summaries. Each has an "Optimum Storage Conditions" paragraph: temperature, RH, storage life | Tomato, onion, garlic, eggplant, okra, bok choy (pechay-like), water convolvulus (kangkong), bean incl. long bean, summer squash, pumpkin/winter squash, mango, banana, lime, sweet corn, ginger, mushroom, peanut, luffa. **No summary** for bitter melon (ampalaya) or calamansi | **Mostly no.** Exceptions: garlic "1 to 2 mo at ambient temperatures of 20 to 30 °C … under 75% RH". Pumpkins "can be displayed in ambient conditions". Peanuts "normally marketed at ambient temperature". Sweet corn: at 30 °C, 60% of the sugar turns to starch in a day | No licence statement found in the PDF. It says the publication "in its entirety is freely accessible on the Internet". U.S. federal works are generally public domain (17 U.S.C. §105), but many summaries are by non-federal authors (e.g. Univ. of Hawaii), so check before copying text. Citing figures is fine | **PDF prose only** (one paragraph per crop; no summary table of storage life) | PDF: https://ageconsearch.umn.edu/record/348552/files/ah66rev.pdf · record: https://ideas.repec.org/p/ags/usdami/348552.html · ARS page (still calls it a draft; last modified 5/18/2022): https://www.ars.usda.gov/Services/docs.htm?docid=9409 |
| 2 | **McGregor 1989, USDA Agriculture Handbook 668** (*Tropical Products Transport Handbook*), table as reproduced in **Kitinoja & Kader, *Small-Scale Postharvest Handling Practices*, 4th ed. 2002/2003** (UC Davis PTRIC, hosted by FAO) | One table row per crop: °C, °F, RH, approximate storage life | Tomato (mature-green, firm-ripe), dry onion, garlic, eggplant, okra, **bitter melon**, Chinese cabbage, snap bean, **Chinese long bean**, summer/winter squash, pumpkin, mango, banana, lime, **calamondin**, sweet corn, ginger, mushroom. Not kangkong, not peanut | **No.** All rows are optimum (cold) storage | "The copyright of this publication is vested in the UNIVERSITY OF CALIFORNIA". Reproduction needs a request to UC | HTML table (scrapable, but two rows look garbled: "Bananas, green … 14 weeks", "Mushrooms … 34 days"; probably "1–4 weeks" and "3–4 days") | Table: https://www.fao.org/4/ae075e/ae075e15.htm · contents: https://www.fao.org/4/ae075e/ae075e00.htm |
| 3 | Kitinoja & Kader (same manual): "Relative perishability and storage life" classes | Five classes (very high, under 2 weeks, to very low, over 16 weeks) with example crops | Generic (ripe tomatoes, leafy greens, beans, eggplant, tropical fruit, onion, garlic, squash) | No: "in air at near optimum temperature and relative humidity" | As row 2 | HTML prose | https://www.fao.org/4/ae075e/ae075e02.htm |
| 4 | FAO, *Handling and preservation of fruits and vegetables by combined methods*, Ch. 5, Table 5.1 | Temperature, RH, shelf life | Onion, garlic, sweet corn, tomato, pepper, eggplant | No (0–13 °C) | FAO default terms (not checked) | HTML table | https://www.fao.org/4/y4358E/y4358e08.htm |
| 5 | **UC Davis Postharvest Technology Center, Produce Fact Sheets** | Per-crop fact sheets (search summaries show tomato and bok choy sheets exist) | Not confirmed | Not confirmed | Not confirmed | Not confirmed | https://postharvest.ucdavis.edu/produce-facts-sheets/vegetables (**HTTP 403 to automated fetch**) |
| 6 | **USDA FSIS FoodKeeper data** (Data.gov) | Consumer storage times per food product: pantry, refrigerator and freezer min/max with a unit (fields `Pantry_Min`, `Pantry_Max`, `Pantry_Metric` with values Days, Weeks, Months, When Ripe, Indefinitely, Not Recommended; this field list is **not confirmed**, seen only in a search snippet of the FSIS data documentation, whose PDF returned 403) | Produce entries **not confirmed** (download refused) | Its "pantry" times are **home storage after purchase in the US**, not time from harvest on a tropical farm | Data.gov page shows **no licence**. An old catalog page reportedly said CC0 (not confirmed). Last modified 2025-01-22, update frequency "irregular" | **Yes: JSON and XLS** (English, Spanish, Portuguese). The FSIS host returned **HTTP 403 (Access Denied)** to our plain download | https://catalog.data.gov/dataset/fsis-foodkeeper-data · JSON: http://www.fsis.usda.gov/shared/data/EN/foodkeeper.json |
| 7 | **Acedo, A.L. Jr. 1997.** "Improving quality and shelf life of vegetables and fruits by evaporative cooling storage." *Transactions NAST PHL* 19: 97–108 (Visayas State College of Agriculture, Leyte) | Measured shelf life in days at **ambient 29.1 ± 1.4 °C, 78.1 ± 5.3% RH** vs. an evaporative cooler (about 26 °C, 94–96% RH). Shelf life = days to the "limit of marketability" | Tomato (mature-green), sweet pepper, pechay, mango, banana (Saba, from the discussion), rambutan | **Yes, Philippine ambient** | CC BY 4.0 (the notice also says "for any non-commercial purpose", which contradicts CC BY; ask NAST before any commercial reuse of text. Citing figures is fine) | **Scanned PDF** (read visually; no text layer) | https://transactions.nast.ph/wp-content/uploads/2026/03/TNP-1997-19_12_Improving-Quality-and-Shelf-Life-of-Vegetables-and-Fruits.pdf · doi:10.57043/transnastphl.1997.5952 |
| 8 | **ACIAR FR2019-114, project HORT/2012/098** (2019), *Improved postharvest management of fruit and vegetables in the Southern Philippines and Australia* (UP Mindanao, VSU, UQ) | Trial summaries: ambient vs. evaporative cooler, low temperature, packaging, 1-MCP | Eggplant, tomato, bitter gourd, sweet pepper, mango (Carabao), Chinese cabbage, rambutan | **Partly.** Eggplant ambient shelf life 5 days (p. 48). Most other results are relative ("extended by 2 days") | "This work is copyright … no part may be reproduced … without prior written permission" (ACIAR). Cite figures only | Text PDF, prose | https://www.aciar.gov.au/sites/default/files/project-page-docs/final_report_hort-2012-098.pdf |
| 9 | **Bayogan, Sampiano, Urquiola, Secretaria 2023**, CGIAR FRESH Initiative report | Shelf life of indigenous leafy vegetables with banana-leaf wrapping and a brick evaporative cooler | Pako, tinangkong (camote tops), alugbati, malunggay (not kangkong) | Evaporative cooler (not plain ambient): 2 days (pako, alugbati, malunggay), 3 days (tinangkong), "regardless of intervention" | CC BY 4.0 | Repository page + PDF | https://cgspace.cgiar.org/items/119d6ca1-8e40-464b-85ed-0e267b90a7ef |
| 10 | **Acedo, Hang, Linh, Hanh, Thuy 2009**, conference abstract (SE Asia Symposium on Quality and Safety of Fresh and Fresh-Cut Produce, Bangkok), via PHTNet | Kangkong and Chinese mustard, ambient vs. 13 °C, with and without film packaging | Kangkong | **Yes, ambient 22–27 °C (Vietnam)** | Not published | Text PDF (one page) | https://phtnet.agri.cmu.ac.th/research/download/pdf/mg857.pdf |
| 11 | **Ndungu et al. 2026**, "Agronomic practices for climate-resilient okra production…", *Frontiers in Agronomy* 8 (review) | One sentence: okra pods "deteriorate within 2–3 days at ambient temperatures" | Okra | Yes, but **uncited** in the review | Licence not shown on the fetched part (Frontiers is usually CC BY; not confirmed) | HTML | https://www.frontiersin.org/journals/agronomy/articles/10.3389/fagro.2026.1771721/full |
| 12 | **PHilMech** | No shelf-life tables found. Search returned no philmech.gov.ph pages; third parties cite PHilMech only for loss rates (10–50%) and facilities | — | **Not published** (not found) | — | — | (no page found) |
| 13 | **DA / BPI / BAFS** | DA press item: onion cold storage "expected to prolong the shelf life of onions up to seven months" (no ambient figure). BAFS publishes PNS codes of practice (GAP; Packaging and Transport PNS/BAFS 198:2017; Hygienic Practice PNS/BAFS 233:2018), which I **did not open**; no shelf-life days confirmed in them | Onion | **Not published** (not found) | Government publications; terms not checked | PDFs | https://www.da.gov.ph/?p=56700 · https://bafs.da.gov.ph/bafs_admin/admin_page/pns_file/PNS.BAFS.198-2017.COP-Packaging-and-Transport-for-Fresh-Fruits-and-Vegetables.pdf |
| 14 | **PCAARRD** | Only news items (e.g. a coating that kept tomatoes fresh "from 27 to 83 days", conditions not given). No shelf-life table found | Tomato | **Not published** (not found) | — | — | https://newport.pcaarrd.dost.gov.ph/index.php/quick-information-dispatch-qid-articles/technologies-to-boost-philippine-vegetable-industry-evaluated (from search; not opened) |
| 15 | **PSA** | No shelf-life data found. PSA's role is production and price statistics; I did not confirm its API (OpenSTAT) | — | **Not published** | — | — | (no page found) |

## Ambient figures for a sample of Central Luzon crops

"Ambient" means the produce sat in open air at tropical room temperature, without refrigeration or an evaporative cooler.

The **Candidate suggestion** column is my own reading of the evidence, for discussion. It is not a figure taken from any single source.

The app's current seeded values (`database_migrations/20260930_local_dev_seed.sql`) are Mango 10, Banana 7, Tomato 7.

| Crop | Ambient figure found | Conditions | Source | Cold-storage figure (for contrast) | Candidate suggestion |
|---|---|---|---|---|---|
| **Tomato** (harvested mature-green) | about **13 days** to the limit of marketability. The decimal is illegible in the scan ("13.b"). Ripening took 8.2 days | 29.1 °C, 78% RH, Leyte, cv. 'Improved Pope' | Acedo 1997, Table 3 (row 7) | Mature-green 18–22 °C: 1–3 weeks; firm-ripe 13–15 °C: 4–7 days (row 2) | 7–13 days if harvested mature-green; shorter if harvested ripe (ripe-harvest ambient figure **not published** in what I found) |
| **Pechay** | **2.3 days** (wilting, then yellowing) | 29.1 °C, 78% RH; 25-day-old crowns | Acedo 1997, Table 3 | Bok choy 0–5 °C, >95% RH (row 1, Bok Choy summary; no day count given) | 2–3 days |
| **Kangkong** | **1 day** in the open; **3 days** in non-perforated LDPE bags | 22–27 °C, Vietnam | Acedo et al. 2009 (row 10) | "Tentative" 10–12 days at 12–14 °C, 90–95% RH (row 1, Water Convolvulus) | 1 day (3 if bagged) |
| **Eggplant** | **5 days** ("increased the shelf-life of eggplant to twice as much of the control in ambient conditions (5 days)") | Ambient, Southern Philippines (temperature not stated in that passage) | ACIAR HORT/2012/098, p. 48 (row 8) | 10–12 °C, 90–95% RH; quality falls after 14 days (row 1) | 4–5 days |
| **Okra** | **2–3 days** | "ambient temperatures" (tropical; no figures given) | Ndungu et al. 2026 review, **uncited claim** (row 11) | 7–14 days at 7–10 °C, >90% RH (row 1) | 2–3 days (weak evidence) |
| **Carabao mango** (mature-green) | **10.3 days**; ripening 8.9 days. The cultivar is not named for mango in the paper; fruit was about 114 days from flower induction. ACIAR adds that carbide-ripened Carabao mangoes in baskets showed decay onset at 5–6 days | 29.1 °C, 78% RH | Acedo 1997, Table 3; ACIAR p. 43 | 14–28 days at 10–13 °C, 85–90% RH (row 1) | 7–10 days from a mature-green harvest; fewer if ripened with carbide |
| **Banana** (Saba, mature) | **10.3 days**; ripening 8.6 days. **Caution:** the mango and banana shelf-life rows in Table 3 are identical (11.5 / 10.3), which may be a typesetting error | 29.1 °C, 78% RH | Acedo 1997, Tables 2–3 | Green bananas 13–14 °C, 90–95% RH (row 1) | 7–10 days (seed value 7 is consistent) |
| **Garlic** (cured, dry) | **1–2 months** | 20–30 °C, 75% RH | AH-66 Garlic summary (citing Hardenburg et al. 1986) (row 1) | >9 months at −1 to 0 °C, 60–70% RH | 30–60 days |
| **Calamansi** | **Not confirmed.** A 2025 VSU study (26.9 °C, 86% RH) reportedly found 78% of ambient fruit ≥51% yellowed at 15 days, but the journal page failed to load (connection reset), so this is from search snippets only | — | https://atr.vsu.edu.ph/article/view/1022 (not opened) | Calamondin 9–10 °C, 90% RH: 2 weeks (row 2) | No suggestion until confirmed |
| **Onion** (dry bulb) | **Not published** as a Philippine ambient day count in a primary source. News reports quote DA staff saying "one to three months in standard conditions" (secondary) | — | — | Pungent dry onions 6–9 months at 0 °C, 65–75% RH (row 1); DA: cold storage "up to seven months" (row 13) | No suggestion until confirmed |

Not in the sample, with what I found:

- **Ampalaya:** no primary ambient day count. ACIAR reports only that PE bags "for up to 3 days improved shelf life" and that KMnO₄ added 1 day. A search summary attributed "4 to 5 days ambient" to an MDPI paper, but that paper does not contain the claim. Cold storage: 2–3 weeks at 12–13 °C (row 2).
- **String beans / sitao:** no ambient figure. Long beans are "similar to snap beans", which keep 8–12 days at 5–7.5 °C (row 1).
- **Squash / calabaza:** no ambient day count. Pumpkins "can be displayed in ambient conditions"; storage 10–13 °C, 2–3 months (rows 1–2).
- **Ginger:** no ambient day count. Mature rhizomes keep 60–90 days at 12–14 °C (row 1).
- **Mushroom:** no ambient figure. 7–9 days at 0–1 °C, 3–5 days at 2 °C (row 1).
- **Peanut:** "normally marketed at ambient temperature" (row 1). No days figure, because it is a dried commodity.
- **Palay/rice, field corn, monggo:** dry grains or seeds whose keeping time depends on moisture content. None of the fresh-produce sources covers them, and I did not research grain storage sources.

## Comparing the three approaches

### (a) Curated reference table shipped with the app

Each row would hold: crop type, min and max days, the conditions (ambient °C and RH, maturity at harvest, packaging), the evidence level ("PH ambient trial", "tropical ambient elsewhere", "cold storage only, no suggestion"), the citation, the URL and the date checked. Staff would see, for example, "Suggested: 2–3 days at room temperature (Acedo 1997, Leyte, 29 °C). Using pechay crowns." Staff still type the number.

- **Accuracy:** as good as the trials, and no better. The figures come from few studies, single cultivars and single seasons, and some are old (1997). Still, they are the right *kind* of number: measured ambient shelf life to the end of marketability.
- **Traceability:** high. Every number has a page and a table row, and a reviewer can check it.
- **Cost:** a one-time curation effort (about 10 rows done here), plus occasional review. Nothing per request.
- **Failure modes:**
  - Rows go stale.
  - The table covers few crops, so new categories such as spices or mushrooms start with "no suggestion".
  - Staff may read a suggestion as an authority. Show the conditions and the evidence level next to the number.
  - A crop name may not match a row (e.g. "Saba" vs "Banana"). Rows should key on our Crop Type, not on free text.

### (b) Fetching from an external API when Staff ask for a suggestion

- **Accuracy:** poor fit. No source found publishes *ambient tropical* produce shelf life through an API. FoodKeeper (row 6) is the only JSON: it covers consumer pantry and fridge times in the US after purchase, its produce coverage is unverified, and it has no Philippine crops such as kangkong or ampalaya.
- **Traceability:** fine for what it returns, but it answers a different question.
- **Cost:** free.
- **Failure modes:**
  - The host refused our plain download (HTTP 403 Access Denied), so the feature would break or depend on a mirror.
  - The dataset updates "irregular[ly]".
  - It adds a network dependency to a Staff form.
  - Mapping crop names to FoodKeeper products is fuzzy.
  - **Not viable** as the main source. At most, import FoodKeeper once offline into approach (a) as a labelled "home storage, not from harvest" reference, after checking its licence.

### (c) Asking an LLM (e.g. the Claude API with its web search tool) for a number, reasoning and citations

- **Accuracy:** variable. A model can find the same papers this note cites, but it may:
  - merge cold-storage and ambient figures,
  - drop the maturity stage,
  - give different numbers on different days.
- **Traceability:** looks high, but each citation still needs checking. The Claude web search tool returns "citations for sources drawn from search results", each with the source URL (https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool). But a URL being cited does not prove that the page contains the number. During this research, a search-tool summary claimed that an MDPI bitter-gourd paper said "4 to 5 days under ambient conditions"; on opening the paper, the sentence was not there. A second summary called FoodKeeper "CC0" while the Data.gov page states no licence.
- **Cost:** small. Per https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-20): Claude Haiku 5.5 costs $0.10 per million input tokens and $0.50 per million output tokens (prompts up to 100k tokens); Claude Sonnet 5.5 costs $2 and $10. Web search costs "$10 USD per 1,000 searches" plus tokens. A suggestion with about 3 searches and about 20k tokens of search results on Sonnet 5.5 is roughly $0.03 + $0.04 ≈ **$0.07**, which is negligible at our volume. The figures come from the pricing page; the per-call estimate is mine.
- **Failure modes:**
  - Plausible, wrong numbers with real-looking citations.
  - It needs an API key, network access, and spending limits.
  - The output is non-deterministic, so two Staff can get two answers.
  - Free-text output has to be parsed.
  - The capstone's Delimitation 6 frames Freshness as an estimate; an AI-generated number with confident reasoning sits awkwardly with that.

### Verdict

Use **(a)**.

- If Admins want help, **(c) can be a drafting aid when adding a new crop or category**. It runs only when an Admin clicks, writes into a *draft* row that shows its citations, and needs a human to tick "I opened the source and the figure matches" before it can be suggested to Staff. Never put (c)'s output straight into the Staff form.
- Drop (b).

## Open questions

1. **What does "shelf life" mean for Buyers?**
   - The trials count from harvest at commercial maturity to the end of marketability. For tomato, mango and banana harvested mature-green, that period includes ripening (8–9 days).
   - Should "Fresh" mean "not yet ripe"?
   - Should Farmers report the maturity stage at harvest, so the suggestion can differ (mature-green vs. ripe)?
2. **Range or single number?** The sources support ranges. Should the suggestion show a range and let Staff pick (as the brief suggests), and should the form record which source Staff accepted?
3. **Evaporative coolers and bags.** Several trials show simple coolers or PE bags double shelf life (tomato 13 → 26 days; pechay 2.3 → 5.1; kangkong 1 → 3 days bagged). Should a Farmer or a Pickup Point be able to declare "evaporative cooler" or "bagged", with a separate suggestion?
4. **Learning from our own data.** Later, Buyer reports of spoilage on delivered Orders could calibrate the numbers for Central Luzon. Is that in scope?
5. **Calamansi and onion.** Someone should open the VSU calamansi paper (https://atr.vsu.edu.ph/article/view/1022; the fetch failed) and find a primary DA or PHilMech figure for onion storage without cold storage, before suggesting numbers for them.
6. **PHilMech and BAFS.** Ask PHilMech directly whether it has unpublished ambient shelf-life tables for Central Luzon crops; its website returned nothing in search. Open the BAFS PNS codes (row 13) to check for storage guidance.
7. **Licences.** If the table is shipped as data, are cited *figures* enough, or does the owner want written permission from NAST (row 7's notice is contradictory) and ACIAR (all rights reserved)? Facts are generally not copyrightable, but this note is not legal advice.
8. **Consolidation windows.** Issue 10 uses `base_shelf_life_days` (unknown or 0 counts as 3) for Consolidation Group windows. Accepting shorter, ambient-based numbers (kangkong 1, pechay 2) will narrow those windows. Is that intended?
