# Region III crop types: research for the crop-type seed

Research for the owner's request to seed "as many crop types as possible" for Region III (Central Luzon: Aurora, Bataan, Bulacan, Nueva Ecija, Pampanga, Tarlac, Zambales). The output is `database_migrations/region_iii_crop_types_review_seed.sql`, a review draft. It is not an automatic migration. See GLOSSARY: **Crop Type**, **Produce Category**, **Freshness**, **Suggested shelf life**.

All pages were checked on **2026-12-20**.

## Short answer

- **128 crop types, up from 29.** The 29 existing rows are unchanged, and 99 rows are new.
- **By category:**

  | Category | Rows |
  |---|---|
  | vegetable | 74 (root crops, herbs, spices, edible leaves and flowers, and mushrooms count as vegetables, as the draft already says) |
  | fruit | 44 |
  | legume | 7 |
  | grain | 3 |

- **Shelf life: 42 rows have a number, 86 are NULL.** Of the 42, 15 are existing rows and 27 are new. NULL means no comparable published ambient figure was found. It does not mean the crop keeps indefinitely.
- **Evidence for growing in the region:** every new row comes from the Philippine Statistics Authority (PSA) OpenSTAT production tables (R10–R12). These are official province-level statistics for 2023–2025. The rule for a new row: **Region III produced at least 1 tonne in at least one of 2023, 2024 or 2025.** Crops below that, or with no Region III production, are listed under "Skipped". PSA also confirms all 29 existing rows; for soybean the confirmation is weak (see the existing-rows table).
- **How the shelf-life research was done:** three research helpers searched in parallel. Each figure below says whether the full text, only the abstract, or only a search snippet was read. No snippet-only figure was used.
- **Check:** the file loads into a scratch PostgreSQL database after `migrate`. It inserts 128 rows, and running it a second time inserts nothing. Details are at the end.

## How rows were chosen

- **One row per crop, with aliases in the comment.** Varieties stay inside one row:
  - Banana: Saba, Lakatan, Latundan, Bungulan.
  - Mango: Carabao, Piko, Indian.
  - Guava: guapple, native.
  - Papaya: Hawaiian, Solo, native.
  - Melon: honeydew, muskmelon.
  - Onion: red creole, yellow granex, shallot.
  - Snap Bean: habichuelas, Baguio beans, Kentucky beans.
- **Exceptions where PSA reports a separate commodity that sells as a different product:**
  - The existing seed already separates Hot Pepper (siling labuyo) from Siling Panigang (finger pepper). Bell Pepper is added as its own row.
  - Chinese Cabbage (wombok) is a different crop from native Pechay, although PSA reports both under "Pechay".
- **Plant parts are separate rows when PSA reports them separately.** Examples:
  - Sweet Potato and Sweet Potato Tops.
  - Papaya (ripe, fruit) and Green Papaya (vegetable).
  - Jackfruit (ripe) and Young Jackfruit.
  - Tamarind and Tamarind Flowers.
  - Taro, Taro Leaves and Taro Runners.
  - Moringa Leaves and Moringa Pods.
  - Young Coconut, Mature Coconut and Coconut Pith.

  These are different market items with different shelf lives. In some cases they also have different categories. If Staff prefer fewer rows, these are the first to merge.
- **Categories (seeded slugs only):**
  - Green pods eaten as vegetables are `vegetable`, following the existing String Bean row: Snap Bean, Winged Bean and Cowpea (paayap).
  - Dry pulses are `legume`: Lima Bean, Kidney Bean, Pigeon Pea and Black Bean.
  - Kamias follows PSA, which lists it as a vegetable.
  - **Nuts have no category.** Cashew and Pili Nut are seeded as `fruit` and flagged. Staff may prefer a new Produce Category, or may drop them.
- **Not seeded:** crops PSA lists that are not fresh food produce. These include ornamentals, forage, fibre, medicinal herbs, beverage crops sold dried, and saps. See "Skipped".

## Shelf-life rules (unchanged from the draft header)

- **What a figure means:** whole days after harvest, for sound, uncut, untreated produce in open, shaded air at about 25–30 °C. No coating, cold chain, evaporative cooler or bagging.
- **Ranges:** the midpoint, rounded. Where two comparable studies disagree, the midpoint of the two, and the shorter observed figure is named, as the draft does for okra.
- **Which sources count:** a measured control arm, or an institutional guideline that states ambient conditions.
- **What does not count:** cold-storage figures, model predictions, ripening times, and statements seen only in search snippets.
- **The weakest numbers used**, which should be checked first:
  - Taro 8 (S37): a secondary FAO compilation.
  - Mature Coconut 120 (S28): a guideline, "3 to 5 months".
  - Duhat 4 (S26): the temperature is not stated.
  - Asparagus 5 (S36): the temperature is reported inconsistently.
  - Radish, Spinach, Baby Corn and Basil, 5 each (S9): see the S9 warning below.
- **Warning about S9.** The UPLB postharvest infographic (logos of UPLB, CAFS, PHTRC and iCROPS; hosted on orminagri.com) gives "3 to 7 days" at room temperature. It gives no temperature or method, and its tip 2 recommends pinholed plastic bags, so its ranges may assume bagging. Measured open-air trials are shorter:
  - Pechay: 2.3 days at 29.1 °C (Acedo 1997, the paper behind S29).
  - Mustard greens: about 1 day (S32).
  - Malunggay: 2 days (S30).

  S9 is used only where no measured trial was found.

## Crop types

**Key to the table:**
- **Evidence column:** the R code, then Region III production in tonnes for 2023/2024/2025 (— means none reported), then the provinces that reported any production in those years. "all 7" means every province reported production. Province abbreviations: Aur Aurora, Bat Bataan, Bul Bulacan, NE Nueva Ecija, Pam Pampanga, Tar Tarlac, Zam Zambales.
- **Shelf-life column:** the S code and the conditions.

### Existing 29 rows (unchanged), with the PSA cross-check

| Crop | Local names / aliases | Category | Shelf life (days) | Evidence | Shelf-life source |
|---|---|---|---|---|---|
| Mango | Carabao, Piko, Indian | fruit | 4 | R5; R10: 52,083/49,276/51,062 t; all 7 | S1 |
| Calamansi | kalamansi | fruit | — | R6; R10: 9,779/9,941/9,407 t; all 7 | — |
| Guava | bayabas; guapple, native | fruit | 4 | R4; R10: 1,247/1,084/827 t; all 7 | S2 |
| Watermelon | pakwan | fruit | 11 | R7; R10: 8,541/7,367/8,287 t; all 7 | S3 |
| Eggplant | talong | vegetable | 4 | R1, R2; R11: 28,977/28,494/28,841 t; all 7 | S4 |
| Tomato | kamatis; cherry tomato | vegetable | 7 | R1, R2; R11: 35,543/35,949/36,225 t; all 7 | S4 |
| Hot Pepper | siling labuyo | vegetable | 5 | R1; R11: 251/269/269 t; all 7 | S6 |
| Siling Panigang | finger pepper, siling haba | vegetable | 5 | R1; R11: 1,418/1,342/1,378 t; all 7 | S6 |
| Squash | kalabasa | vegetable | — | R1, R2; R11: 22,729/22,461/18,973 t; all 7 | — |
| String Bean | sitaw | vegetable | 3 | R1, R2; R11: 29,887/28,722/27,280 t; all 7 | S7 |
| Bitter Gourd | ampalaya | vegetable | 4 | R1, R2; R11: 27,110/27,075/27,973 t; all 7 | S8 |
| Okra | — | vegetable | 5 | R1; R11: 12,153/11,074/9,291 t; all 7 | S4, S5 |
| Sponge Gourd | patola | vegetable | — | R1; R11: 1,924/1,833/1,850 t; all 7 | — |
| Bottle Gourd | upo | vegetable | 10 | R1; R11: 11,938/10,603/10,102 t; all 7 | S15 |
| Onion | sibuyas; red creole, yellow granex, shallot (sibuyas Tagalog) | vegetable | — | R2, R3; R11: 138,028/158,088/150,363 t; all 7 | — |
| Pechay | native pechay, bok choy | vegetable | 5 | R8; R11: 4,254/3,986/3,970 t; all 7 | S9 |
| Lettuce | — | vegetable | 7 | R8; R11: 8.07/15/11 t; Bat, Bul, NE, Pam, Tar, Zam | S14 |
| Peanut | mani | legume | — | R2, R3; R11: 2,217/1,932/1,072 t; all 7 | — |
| Mung Bean | monggo | legume | — | R2, R3; R11: 7,930/7,893/7,614 t; all 7 | — |
| Soybean | — | legume | — | R3; R11: —/0.21/— t; NE | — |
| Sweet Potato | kamote | vegetable | — | R3; R11: 45,800/46,662/46,788 t; all 7 | — |
| Cassava | kamoteng kahoy | vegetable | 2 | R3; R11: 22,161/22,008/20,777 t; all 7 | S12 |
| Yam Bean | singkamas (PSA "Singkamas [Turnip]") | vegetable | — | R3; R11: 3,942/3,417/2,506 t; Aur, Bat, Bul, NE, Tar, Zam | — |
| Rice | palay | grain | — | R2, R3, R4; R13: 3,638,431/3,482,484/3,541,191 t; all 7 | S10 |
| Corn | mais; yellow and white | grain | — | R3; R13: yellow 256,458/226,742/224,564 t, white 28,911/23,566/24,904 t; all 7 | — |
| Sorghum | — | grain | — | R3; R12: 564/592/864 t; NE, Tar | S11 |
| Ginger | luya | vegetable | — | R9; R11: 1,516/2,007/1,862 t; all 7 | — |
| Oyster Mushroom | kabuteng pamaypay | vegetable | — | R4; R11: 43/92/95 t; Bul, NE, Pam, Tar (all mushrooms) | — |
| Paddy Straw Mushroom | kabuteng saging | vegetable | 1 | R4; R11: 43/92/95 t; Bul, NE, Pam, Tar (all mushrooms) | S13 |

Notes on the existing rows:

- **None was changed. No source shows a row is wrong, but four deserve review:**
  - **Pechay 5 (S9).** Acedo 1997 measured **2.3 days** at 29.1 °C and 78 % RH for pechay crowns. The full text was read as page images (the shelf-life table on p. 105 is printed as "Table 2" but cited in the text as Table 3). S9 may assume bagging. If the owner prefers measured open-air figures, pechay should be **2**.
  - **Mango 4 (S1).** Acedo 1997 gives mature-green mango **10.3 days** at 29.1 °C, but its mango and banana shelf-life rows are identical. The earlier note `shelf-life-sources.md` flags that as a possible typesetting error, so 4 stays. ACIAR reports decay onset at 5–6 days in carbide-ripened Carabao mango.
  - **Soybean.** PSA reports only 0.21 t, in Nueva Ecija in 2024. The row rests on R3 (research and feed), so it is weak for a produce marketplace.
  - **Calamansi stays NULL.** The VSU study (Bayogan et al. 2025, *Annals of Tropical Research* 47(2)) refused every fetch (connection reset). Its abstract, read via the ejournals.ph mirror, gives no shelf-life day count for ambient fruit: 78 % were at least 51 % yellowed at 15 days, at 26.85 °C and 85.8 % RH.
- **The mushroom rows** rest on R4. PSA reports only "Mushroom" in total (Bulacan, Nueva Ecija, Pampanga, Tarlac), not by type.
- **Corn** is the grain (yellow and white). PSA does not report sweet corn separately. A study of fresh sweet-corn ears found 2 days at 25 °C (Ding & Raja Mat 2021, *Sains Malaysiana* 50(12), full text). That figure was not used, because the row is grain corn.

### New rows (99)

| Crop | Local names / aliases | Category | Shelf life (days) | Evidence | Shelf-life source |
|---|---|---|---|---|---|
| Banana | saging; Saba, Lakatan, Latundan, Bungulan | fruit | 11 | R10: 52,768/47,873/42,752 t; all 7 | S18: Cardaba control 11 d at ambient; Acedo 1997 Saba 10.3 d at 29.1 °C agrees (abstract only) |
| Pineapple | pinya | fruit | 3 | R10: 3,721/3,089/2,730 t; Aur, Bat, Bul, Zam | S19: Queen control marketable 3 d at ambient, PH (partial abstract) |
| Papaya | ripe; Hawaiian, Solo, native | fruit | — | R10: 4,751/4,519/4,673 t; all 7 | — |
| Melon | honeydew, muskmelon/cantaloupe | fruit | — | R10: 3,547/3,541/3,424 t; Bul, NE, Pam, Tar | — |
| Star Apple | kaimito, caimito | fruit | — | R10: 2,538/2,478/2,504 t; all 7 | — |
| Santol | cotton fruit | fruit | — | R10: 1,357/1,295/1,385 t; all 7 | — |
| Tamarind | sampalok, fruit | fruit | — | R10: 1,391/1,448/864 t; all 7 | — |
| Jackfruit | langka, ripe | fruit | — | R10: 829/784/706 t; all 7 | — |
| Avocado | abokado | fruit | 14 | R10: 830/742/462 t; all 7 | S20: Hass control discarded after 14 d, ~25 °C, 53% RH, South Africa (full text) |
| Chico | tsiko, sapodilla | fruit | — | R10: 735/708/698 t; all 7 | — |
| Guyabano | soursop | fruit | 6 | R10: 433/365/325 t; all 7 | S21: senescence onset 6 d at 28 ± 2 °C, NaOCl-dipped (full text) |
| Pomelo | suha | fruit | — | R10: 325/280/254 t; all 7 | — |
| Atis | sugar apple | fruit | 4 | R10: 317/300/283 t; all 7 | S22: softened and split by 4 d at 28 ± 2 °C, Taiwan (abstract) |
| Duhat | Java plum | fruit | 4 | R10: 439/148/126 t; Bat, Bul, NE, Pam, Tar, Zam | S26: bamboo-basket control 4.0 d at room temperature, °C not stated, India (full text) |
| Dragon Fruit | pitaya | fruit | — | R10: 302/290/309 t; all 7 | — |
| Rambutan | — | fruit | — | R10: 123/138/161 t; all 7 | — |
| Breadfruit | rimas | fruit | — | R10: 181/85/118 t; Bul, NE, Pam, Zam | — |
| Canistel | tiesa, chesa | fruit | — | R10: 150/127/96 t; all 7 | — |
| Camachile | kamatsile; PSA Camatchili | fruit | — | R10: 118/70/68 t; Bat, Bul, NE, Pam, Tar | — |
| Mandarin | dalanghita | fruit | 8 | R10: 100/57/14 t; Aur, Bat, Bul, Zam | S25: uncoated tangerine wilted after 8 d at 25 °C (abstract) |
| Sineguelas | siniguelas, Spanish plum | fruit | — | R10: 68/77/53 t; all 7 | — |
| Lemon | limon | fruit | — | R10: 50/40/14 t; Aur, Bat, Bul, Zam | — |
| Makopa | wax apple | fruit | — | R10: 35/32/32 t; Aur, Bat, Bul, Pam, Tar, Zam | — |
| Lime | dayap | fruit | 14 | R10: 18/26/25 t; Aur, Bul, Pam | S23, S24: midpoint of 18 d at 26.4 °C (full text) and 10 d at 29 °C (abstract); shorter is 10 |
| Mabolo | velvet apple | fruit | — | R10: 22/26/21 t; Aur, Bat, Bul, Pam, Tar, Zam | — |
| Bignay | — | fruit | — | R10: 6.06/20/4.83 t; Aur, Bat, Bul, NE, Tar | — |
| Aratiles | Jamaican cherry; PSA Aratelis (Manzanita) | fruit | — | R10: 14/14/9.37 t; Aur, Bat, Bul, Pam, Zam | — |
| Balimbing | star fruit, carambola | fruit | — | R10: 2.69/2.91/10 t; Aur, Bat, Bul, Zam | — |
| Lanzones | lansones | fruit | — | R10: 6.67/3.60/3.64 t; Aur, Bat, Bul, Pam | — |
| Grapes | ubas; red and green | fruit | — | R10: —/3.60/5.26 t; Aur, Bat, Pam | — |
| Karamay | PSA Karamay | fruit | — | R10: 5.22/5.40/4.61 t; NE, Tar, Zam | — |
| Pomegranate | granada | fruit | — | R10: 4.04/4.03/3.99 t; Pam | — |
| Miracle Fruit | — | fruit | — | R10: —/2.08/3.27 t; Aur | — |
| Mulberry | amoras | fruit | — | R10: —/—/1.86 t; Bat, Pam, Tar | — |
| Orange | kahel | fruit | — | R10: —/2.75/— t; Aur | — |
| Lipote | — | fruit | — | R10: —/1.23/— t; Aur | — |
| Young Coconut | buko | fruit | 5 | R12: 32,902/27,677/33,892 t; all 7 | S27: whole unhusked tender nut, water good to day 5 at 27 ± 2 °C (full text) |
| Mature Coconut | niyog | fruit | 120 | R12: 59,902/59,662/18,389 t; all 7 | S28: husk intact 3–5 months at ambient; midpoint 4 months as 120 d (guideline, not a trial) |
| Cashew | kasoy; raw nuts, no nut category | fruit | — | R12: 3,525/2,478/1,980 t; Bat, Bul, NE, Pam, Tar, Zam | — |
| Pili Nut | pili; no nut category | fruit | — | R12: —/5.86/— t; Aur | — |
| Kangkong | water spinach, swamp cabbage | vegetable | 1 | R11: 1,843/1,937/1,914 t; all 7 | S16: 1 d in the open at 22–27 °C, Vietnam (abstract) |
| Taro | gabi, corms | vegetable | 8 | R11: 9,617/10,190/10,272 t; all 7 | S37: FAO table: corms unfit after 5–10 d in traditional ambient storage; midpoint 8 (secondary compilation) |
| Taro Leaves | dahon ng gabi, with stem | vegetable | — | R11: 461/493/536 t; all 7 | — |
| Taro Runners | gabi runner | vegetable | — | R11: —/5.09/0.90 t; Aur | — |
| Garlic | bawang, dried bulb | vegetable | 45 | R11: 404/380/338 t; NE | S17: cured dry bulbs 1–2 months at 20–30 °C, <75% RH; midpoint as 45 d |
| Radish | labanos | vegetable | 5 | R11: 550/505/310 t; Bat, Bul, NE, Pam, Tar, Zam | S9: UPLB infographic 3–7 d at room temperature; midpoint 5; no conditions given |
| Greater Yam | ubi, purple yam | vegetable | — | R11: 460/182/282 t; all 7 | — |
| Lesser Yam | tugi; PSA Tugue | vegetable | — | R11: 12/10/7.74 t; Aur, Bul, NE, Pam, Tar | — |
| Arrowroot | uraro | vegetable | — | R11: 24/2.05/1.95 t; Bat, Tar | — |
| Banana Blossom | puso ng saging | vegetable | — | R11: 1,749/2,199/2,302 t; all 7 | — |
| Bell Pepper | sweet pepper | vegetable | 8 | R11: 197/181/147 t; Aur, Bul, NE, Zam | S29: mature-green Grossum 8.1 d at 29.1 °C, 78% RH, Leyte (full text) |
| Cucumber | pipino | vegetable | 3 | R11: 2,036/2,113/3,359 t; all 7 | S34: paper says 2 d (abstract) and 4 d (results) at 29–33 °C; midpoint 3 (full text) |
| Sweet Potato Tops | talbos ng kamote, camote tops | vegetable | — | R11: 2,237/1,907/2,356 t; all 7 | — |
| Squash Tops | talbos ng kalabasa | vegetable | — | R11: 149/132/138 t; all 7 | — |
| Bitter Gourd Leaves | dahon ng ampalaya | vegetable | — | R11: 356/320/282 t; all 7 | — |
| Chili Pepper Leaves | dahon ng sili | vegetable | — | R11: 126/124/38 t; Aur, Bat, Bul, NE, Pam, Tar | — |
| Chayote Tops | talbos ng sayote | vegetable | — | R11: —/—/4.85 t; Aur | — |
| Cowpea Tops | talbos ng paayap | vegetable | — | R11: 8.57/9.83/19 t; Zam | — |
| Cassava Tops | talbos ng kamoteng kahoy | vegetable | — | R11: 1.09/1.47/2.91 t; Aur, Pam, Zam | — |
| Alugbati | Malabar spinach | vegetable | 2 | R11: 134/119/144 t; all 7 | S30: 2 d regardless of treatment, as above (full text) |
| Jute Mallow | saluyot | vegetable | 2 | R11: 182/313/178 t; all 7 | S33: saluyot tops 2 d at 28 °C, UPLB (abstract) |
| Mustard Greens | mustasa | vegetable | 1 | R11: 319/272/214 t; Aur, Bat, Bul, NE, Pam, Tar | S32: "one day or less" at 27–34 °C, Laos (abstract) |
| Spinach | — | vegetable | 5 | R11: 36/55/50 t; Aur, Bul, Pam, Tar, Zam | S9: as Radish |
| Amaranth | kulitis | vegetable | — | R11: 1.45/1.43/0.56 t; Aur | — |
| Chinese Cabbage | wombok, pechay Baguio | vegetable | — | R11: 15/14/15 t; Bul, Pam | — |
| Edible Fern | pako | vegetable | 2 | R11: 130/114/10 t; Aur, Bat, Pam | S30: pako 2 d regardless of treatment, as above (full text) |
| Moringa Leaves | dahon ng malunggay | vegetable | 2 | R11: 172/168/181 t; all 7 | S30: 2 d regardless of treatment, ambient 25.7 °C, 84% RH, Davao (full text) |
| Moringa Pods | bunga ng malunggay | vegetable | 4 | R11: 170/192/124 t; all 7 | S31: unpackaged control 4.00 d at 25–28 °C, Bangladesh (full text) |
| Chinese Malunggay | PSA Chinese malunggay | vegetable | — | R11: 0.05/0.65/1.75 t; Aur, Zam | — |
| Papait | sasalida | vegetable | — | R11: 15/15/13 t; NE, Pam, Tar, Zam | — |
| Alibangbang Leaves | kulibangbang | vegetable | — | R11: 5.94/6.95/7.33 t; NE, Pam, Tar | — |
| Alukon | himbabao flowers; PSA Alucon | vegetable | — | R11: 12/11/9.63 t; Aur, NE, Pam, Tar, Zam | — |
| Katuray Flowers | katuray | vegetable | — | R11: 23/23/31 t; Aur, Bul, NE, Pam, Tar, Zam | — |
| Bagbagkong Flowers | sabidokong | vegetable | — | R11: 0.09/2.78/1.15 t; Aur, Zam | — |
| Tamarind Flowers | bulaklak ng sampalok | vegetable | — | R11: 21/20/20 t; Aur, Bat, Bul, Pam, Tar | — |
| Young Jackfruit | langkang hilaw | vegetable | — | R11: 250/212/461 t; all 7 | — |
| Green Papaya | papayang hilaw | vegetable | — | R11: 3,978/3,596/3,595 t; all 7 | — |
| Breadnut | kamansi | vegetable | — | R11: 93/93/162 t; Aur, Bat, Bul, Pam, Tar, Zam | — |
| Wax Gourd | kundol | vegetable | — | R11: 48/40/32 t; Aur, Bul, Pam, Zam | — |
| Kamias | bilimbi; PSA lists it as a vegetable | vegetable | — | R11: 364/307/352 t; all 7 | — |
| Bamboo Shoots | labong | vegetable | — | R11: 240/169/161 t; all 7 | — |
| Coconut Pith | ubod | vegetable | — | R11: 2.82/55/— t; Aur, NE | — |
| Baby Corn | young corn | vegetable | 5 | R11: —/2.00/0.09 t; Zam | S9: as Radish (young corn) |
| Asparagus | — | vegetable | 5 | R11: 12/12/12 t; Tar | S36, S9: lost commercial value after 5 d; temperature reported inconsistently (full text); S9 3–7 d agrees |
| Winged Bean | sigarilyas, pods | vegetable | — | R11: 102/136/119 t; all 7 | — |
| Snap Bean | habichuelas, Baguio beans, Kentucky beans | vegetable | 3 | R11: 87/79/47 t; Aur, NE, Pam, Zam | S35: 2–3 d at 21.9–33.5 °C; rounded midpoint 3 (abstract) |
| Cowpea | paayap, green pods | vegetable | — | R11: 89/88/5.21 t; NE, Zam | — |
| Spring Onion | sibuyas dahon | vegetable | — | R11: 9.63/12/34 t; Bul, Pam | — |
| Chinese Celery | kinchay | vegetable | — | R11: 3.67/3.37/3.37 t; Bul | — |
| Basil | balanoy | vegetable | 5 | R11: 8.92/8.74/11 t; Bul, Pam, Zam | S9: as Radish; a review gives 6.8–7.3 d at 20–25 °C (secondary) |
| Lemongrass | tanglad | vegetable | — | R11: 39/48/70 t; Aur, Bat, Bul, NE, Pam, Zam | — |
| Pandan Leaves | pandan | vegetable | — | R11: 61/59/24 t; Aur, Bat, Bul, Pam | — |
| Oregano | Philippine oregano | vegetable | — | R12: 2.80/2.78/2.80 t; Aur, Pam, Tar | — |
| Turmeric | luyang dilaw | vegetable | — | R11: 0.01/132/156 t; Aur, Bat, Bul, Tar, Zam | — |
| Annatto | achuete, atsuete | vegetable | — | R11: 11/11/10 t; Bat, Bul, Pam | — |
| Lima Bean | patani | legume | — | R11: 27/20/5.50 t; Aur, NE, Pam, Tar, Zam | — |
| Kidney Bean | red and white | legume | — | R11: 20/20/20 t; Pam | — |
| Pigeon Pea | kadios | legume | — | R11: 7.75/8.48/5.29 t; Aur, Bat, NE, Pam, Zam | — |
| Black Bean | — | legume | — | R11: 2.78/2.79/2.77 t; Pam | — |

### Figures found but not used (new rows left NULL)

- **Balimbing (star fruit):** the two sources conflict, so NULL is the cautious choice.
  - Untreated control 12 days at 25 ± 5 °C (Baraiya et al. 2014, *Fruits* 69(3); abstract only).
  - A University of Hawaii guideline gives **3–4 days** at 20 °C and 60 % RH (Paull & Chen 2014, F_N-30; full text).
- **Papaya:**
  - 'Solo' papaya in Ethiopia (mean 27.7 °C): 58 % were marketable at day 6, and all were discarded at day 12. The study gives no single shelf-life end point (full text).
  - 'Sinta' papaya (Philippines, 28–30 °C) reached full yellow on day 8. That is a ripening time (abstract).
- **Jackfruit:** fruit ripens in 6–7 days at 25 °C. That is a ripening time, and the fruit was fungicide-treated.
- **Lemon:** 18.8 days at 25 °C is a model prediction from chamber data at 95 % RH.
- **Makopa:** 57 % decay on day 4 at 25 °C, with no shelf-life day count. "A week at ambient" is a second-hand citation.
- **Pineapple:** an MD2 figure of about 27 days at 25 °C is model-predicted. The measured Philippine 'Queen' figure (3 days) was used. The two disagree sharply.
- **Snippet only (not used):**
  - Rambutan 2–3 days (Acedo 1997; the reader could not render the scan).
  - Dragon fruit 2.5 days (author affiliated with a cold-room vendor).
  - Lanzones 4–6 days.
  - Baby corn 6 days at 25 °C (INRAE).
  - Muskmelon 5–6 days (ICAR-IIHR).
- **Weak or non-comparable:**
  - Santol "up to 7 days" (an undergraduate thesis, general statement).
  - Star apple: quality "worse in 5 days", with no shelf-life end point.
  - Winged bean 2 days (a BS thesis with a chemical end point).
  - Bamboo shoots 6–9 days (precooled, held in a container).
  - Chinese cabbage: under 6 days, no exact figure.
  - Radish 1 day (red radish at 20 °C).
  - Turmeric, gabi and ubi: S9 says only "more than a week".
  - Greater yam: dormancy of 3–4 months (FAO). That is a storage period, not shelf life.
- **No ambient figure found:** chico, pomelo, melon, green papaya, banana blossom, lemongrass, spring onion, and all the minor leaves, flowers and fruits.

## Skipped candidates

| Candidate | Why skipped |
|---|---|
| Durian (0.98 t), Passion Fruit (0.55), Anonas (0.13), Longan (0.11), Kalumpit (0.08) | Under 1 t a year in Region III (R10) |
| Chayote fruit (0.72 t), Lupo (0.82), Mint (0.23), Chives (0.33), Talinum (0.12), Wonder beans (0.05), Sweet peas (0.03), Black pepper/paminta (0.02), Coriander (0.02) | Under 1 t a year (R11). Chayote tops are seeded |
| Bagbagkong fruit (0.94 t) | Under 1 t; the flowers are seeded, with sabidokong (the PSA code list pairs the two names) |
| Banana Cavendish (2.64 t, 2025) | A banana variety: an alias in the Banana row |
| Cassava for industrial use | Part of Cassava (Aurora, Pampanga) |
| PSA "Yam beans" (52.86 t) | Unclear against PSA "Singkamas [Turnip]", which matches the existing Yam Bean row. The 2019 PSA code list has both "Yam bean" (215900) and "Singkamas" (214680). Their definitions were not found, so this was not added, to avoid a duplicate |
| PSA "Onion leeks" (3.13 t) | Unclear against Spring Onion; definitions not found |
| Pao Galiang (148 t, Aurora, Pampanga) | Identity not confirmed. A germplasm record names "Galiang" as giant swamp taro (*Cyrtosperma*), but "pao galiang" itself was not found. Worth adding once Staff confirm the English name |
| Alubihod (1.65 t, Aurora) | Identity not confirmed |
| Cabbage, potato, carrot, broccoli, cauliflower, celery, zucchini, strawberry, sayote fruit at volume, dalandan, kale, parsley, yerba buena | No Region III production in PSA 2023–2025 (R10–R12). Strawberry, kale, parsley, mint and coriander were in the header's national NUPAP list; PSA does not support them for Region III |
| Cacao, coffee | Beverage crops sold dried or fermented (R12), not fresh produce |
| Sugarcane | Region III cane is reported for centrifugal sugar and muscovado, not chewing cane (R12) |
| Tobacco, abaca, cotton, cogon, pandan fibre, nipa leaves, kapok, betel nut, ikmo/buyo | Not food, or not produce |
| Lagundi, sambong, banaba | Medicinal herbs; a Buyer marketplace for food produce should not seed them |
| Ornamentals and flowers (orchids, roses, sampaguita, anthurium and others) | Not food |
| Napier, guinea and carabao grass, rice hay, green corn stalk | Forage or feed |
| Banana leaves, coconut leaves | Wrapping and craft materials, not food |
| Nipa sap, coconut sap (tuba) | Saps that are mostly processed into drinks or vinegar; "processed food" is never supported |

Other notes:
- Adlai, sweet corn and cherry tomato: a search of DA RFO 3 news found no Region III evidence. Cherry tomato is an alias of Tomato.
- Crops a Farmer grows but this list misses can be added by Farmers and verified by Staff, as the owner plans.

## Open points for the owner

1. **Header comment.** Under "Additional Philippine candidates, NOT included in the executable insert", the SQL header still lists banana, melon, papaya, cucumber, bell pepper, kangkong, mustard greens, Chinese cabbage, radish, turmeric, basil, oregano, lemongrass and spring onion. PSA evidence (R10–R12) now supports those, and they are in the insert. I was asked to keep the header unchanged, so I added a note under R10–R13 instead. Someone should trim that paragraph.
2. **Existing databases.** In a database that already has rows, the seed's `UPDATE` overwrites the shelf life of any name it matches whenever the seed's value is not NULL. For example, `20260930_local_dev_seed.sql` has Banana 7, and this seed would change it to 11. Its Mango 10 would change to 4, and Tomato 7 stays 7. That is the script's existing behaviour, but it now reaches more names.
3. **Granularity.** Should leaves, tops and flowers stay as their own rows (about 20 rows)? Should nuts get a category?
4. **Pechay:** move to 2 (measured) or keep 5 (S9)?

## Sources

### Regional evidence (new)

- **R10: PSA OpenSTAT**, "Fruit Crops: Volume of Production, by Region, Province, Quarter, and Semester, 2010-2026" (table updated 2026-11-27).
  - Page: https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0072E4EVCP2.px/
  - API: https://openstat.psa.gov.ph/PXWeb/api/v1/en/DB/2E/CS/0072E4EVCP2.px
- **R11: PSA OpenSTAT**, "Vegetables and Root Crops: Volume of Production, by Region, Province, Quarter, and Semester, 2010-2026" (updated 2026-11-27).
  - Page: https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0082E4EVCP3.px/
  - API: https://openstat.psa.gov.ph/PXWeb/api/v1/en/DB/2E/CS/0082E4EVCP3.px
- **R12: PSA OpenSTAT**, "Non-Food and Industrial Crops: Volume of Production, by Region, Province, Quarter, and Semester, 2010-2026" (updated 2026-11-27).
  - Page: https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0072E4EVCP1.px/
  - API: https://openstat.psa.gov.ph/PXWeb/api/v1/en/DB/2E/CS/0072E4EVCP1.px
- **R13: PSA OpenSTAT**, "Palay and Corn: Volume of Production in Metric Tons by Ecosystem/Croptype, Quarter, Semester, Region and Province, 1987-2026" (updated 2026-10-29).
  - Page: https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0012E4EVCP0.px/
  - API: https://openstat.psa.gov.ph/PXWeb/api/v1/en/DB/2E/CS/0012E4EVCP0.px
- **How the PSA figures were retrieved:**
  - R10–R13 were queried on 2026-12-20 through the PXWeb JSON API, as POST requests for "Annual" 2023, 2024 and 2025, Region III and its seven provinces, all commodities, CSV output.
  - `curl` failed the TLS handshake on this machine, so Python `urllib` was used. The web UI pages were not opened.
  - In PSA's data, ".." means not available. It is treated here as no production.
- **PSA Crops Production Survey 2019 code list** (FAO microdata catalogue), used only to confirm local names: Himbabao/Alucon, Sasalida/Papait, Tugi, Kulibangbang/Alibangbang, Sabidokong/Bagbagkong. https://microdata.fao.org/index.php/catalog/2385/variable/F1/V6?name=Crops (summarised by the fetch tool)
- **R1 was re-checked:** DA RFO 3 Mabalacat techno-demo, posted 2024-08-02. It names talong, kamatis, hot pepper, siling panigang, kalabasa, sitao, ampalaya, okra, patola and upo.

R1–R9 are unchanged; their URLs are in the SQL header.

### Shelf life (new)

| Code | Source | What was read |
|---|---|---|
| S16 | Acedo, Hang, Linh, Hanh, Thuy 2009, kangkong ambient vs 13 °C, SE Asia Symposium abstract. https://phtnet.agri.cmu.ac.th/research/download/pdf/mg857.pdf | Abstract (from `shelf-life-sources.md`) |
| S17 | USDA ARS Agriculture Handbook 66 (rev. 2016), Garlic summary. https://ageconsearch.umn.edu/record/348552/files/ah66rev.pdf | Full text (from `shelf-life-sources.md`) |
| S18 | Lacap, Bayogan, Secretaria, Tac-an, Lubaton 2021, "Ethephon as an Alternative Ripening Agent for 'Cardaba' Banana", *Mindanao J. Sci. Technol.* 19(2). https://mjst.ustp.edu.ph/index.php/mjst/article/view/1000 | Abstract only |
| S19 | Angeles, Agravante, Esguerra 2011, "Extending the shelf-life of 'Queen' pineapple with 1-methylcyclopropene", *Philipp. J. Crop Sci.* 36(1). https://agris.fao.org/search/en/providers/122430/records/647369b72c1d629bc980a81e | Partial abstract (AGRIS) |
| S20 | Kassim & Workneh 2020, "Influence of postharvest treatments and storage conditions on the quality of Hass avocados", *Heliyon* 6(6):e04234. https://pmc.ncbi.nlm.nih.gov/articles/PMC7334236 | Full text |
| S21 | Palomino-Hermosillo et al. 2022, "Transcriptome Analysis of Soursop…", *Plants* 11(14):1798. https://pmc.ncbi.nlm.nih.gov/articles/PMC9325311 | Full text (most of it) |
| S22 | Tsay 1988, "Effect of Storage Temperature on the Quality of Sugar Apple", *J. Jpn. Soc. Cold Preserv. Food* 14(1):3–7. https://www.jstage.jst.go.jp/article/jafps1987/14/1/14_1_3/_article/-char/en | Abstract only |
| S23 | Lerslerwong et al. 2023, "Effects of 1-MCP, GA and Aloe vera Coating on Lime Storage Life…", *Hort. J.* 92(2):125–133. https://www.jstage.jst.go.jp/article/hortj/92/2/92_QH-033/_html/-char/en | Full text (via fetch summariser, with quotes) |
| S24 | Pimsorn et al. 2022, "Effects of Aloe vera Gel Coating on Quality and Shelf Life of Lime", *Hort. J.* 91(3):416–423. https://www.jstage.jst.go.jp/article/hortj/91/3/91_UTD-359/_article/-char/en | Abstract only |
| S25 | Kumpoun, Andgard, Uthaibutra 2008, "Storage life extension of 'Sai Nam Peung' tangerine…", *Acta Hortic.* 768:265–269. https://www.ishs.org/ishs-article/768_33 | Abstract only |
| S26 | Pattar et al. 2021, "Effect of different packaging materials and storage condition on quality of jamun", *J. Pharmacogn. Phytochem.* 10(1):928–932. https://www.phytojournal.com/archives/2021/vol10issue1/PartM/10-1-138-365.pdf | Full text |
| S27 | Haseena, Kasturi Bai, Padmanabhan 2010, "Post-harvest quality and shelf-life of tender coconut", *J. Food Sci. Technol.* 47(6):686–689. https://pmc.ncbi.nlm.nih.gov/articles/PMC3551135 | Full text (via fetch summariser) |
| S28 | Paull & Ketsa 2015, "Coconut: Postharvest Quality-Maintenance Guidelines", UH-CTAHR F_N-45. https://www3.ctahr.hawaii.edu/oc/freepubs/pdf/F_N-45.pdf | Full text |
| S29 | Acedo 1997, "Improving quality and shelf life of vegetables and fruits by evaporative cooling storage", *Trans. NAST PHL* 19:97–108. https://transactions.nast.ph/wp-content/uploads/2026/03/TNP-1997-19_12_Improving-Quality-and-Shelf-Life-of-Vegetables-and-Fruits.pdf | Full text, read as scanned page images |
| S30 | Bayogan, Sampiano, Urquiola, Secretaria 2023, "Shelf-life of four Philippine indigenous leafy vegetables…", CGIAR FRESH report. https://cgspace.cgiar.org/items/119d6ca1-8e40-464b-85ed-0e267b90a7ef | Full text |
| S31 | Rahman, Islam, Basunia, Rahman 2020, "Influence of storage temperature and packaging materials on… moringa pods", *J. Bangladesh Agric. Univ.* 18(2):316–322. https://www.banglajol.info/index.php/JBAU/article/view/73635 | Full text (Table 6) |
| S32 | Acedo, Vanndy, Buntong, Chanthasombath, Phommachan 2009, "Shelf life of leafy vegetables in simple evaporative coolers in Cambodia and Laos", SE Asia Symposium abstract. https://phtnet.agri.cmu.ac.th/research/download/pdf/mg873.pdf | Abstract only |
| S33 | Absulio-Morales et al. 2026, "Postharvest Response of Jute Mallow Tops to Different Storage Temperatures", *Philipp. Agric. Sci.* 109(2) art. 15. https://ukdr.uplb.edu.ph/pas/vol109/iss2/15 | Abstract only; the full-text PDF refused the fetch (403) |
| S34 | Dhall, Sharma, Mahajan 2012, "Effect of shrink wrap packaging for maintaining quality of cucumber during storage", *J. Food Sci. Technol.* 49(4):495–499. https://pmc.ncbi.nlm.nih.gov/articles/PMC3550898 | Full text (figures not seen); internally inconsistent, 2 vs 4 days |
| S35 | Babatola & Adewoyin 2023, "Deterioration of green beans as affected by storage methods", *Acta Hortic.* 1364:417–424. https://www.ishs.org/ishs-article/1364_53 | Abstract only |
| S36 | Nikaido et al. 2014, "Quality Change of Asparagus Spears Stored with Snow Cooling", *J. Jpn. Soc. Hortic. Sci.* 83(4):327–334. https://www.jstage.jst.go.jp/article/jjshs1/83/4/83_CH-113/_html/-char/en | Full text (HTML) |
| S37 | Opara (ed. Mejía), FAO INPhO "Edible Aroids: Post-harvest Operations" compendium, Table 14. https://www.fao.org/fileadmin/user_upload/inpho/docs/Post_Harvest_Compendium_-_Edible_aroids.pdf | Full text (secondary compilation of 1922–1983 studies) |

S1–S15 are unchanged; their URLs are in the SQL header. S9 (the UPLB infographic on orminagri.com) was opened this time: an image-only PDF of six pages, read as images.

### Pages that refused the fetch or were seen only in part

- **atr.vsu.edu.ph** (VSU *Annals of Tropical Research*: calamansi, Latundan banana): connection reset every time. The calamansi abstract was read via ejournals.ph.
- **ukdr.uplb.edu.ph** full-text PDF (S33): 403.
- **hal.inrae.fr** (baby corn): bot wall.
- **MDPI XML** (bamboo shoot): blocked.
- **ProQuest** (dragon fruit): redirect loop.
- **doaj.org** (sugar apple, 2nd source): 403.
- **bio-conferences.org** (lanzones): 403.
- **daf.nt.gov.au** (rambutan Agnote): 403.
- **Embrapa** soursop chapter: the file was too large to fetch.
- **Acedo 1997 rambutan figure:** one helper could not render the scan. Another read the same scan as page images for sweet pepper and pechay, but the rambutan row was not reported, so rambutan stays NULL.
- **OpenSTAT web UI:** not opened. The API returned data. `curl` failed TLS on this machine.

## Check that the SQL runs

Run on 2026-12-20 against local PostgreSQL:
1. Created `fth_cropcheck`.
2. Loaded `database_migrations/20260930_local_dev_schema.sql`.
3. Ran `manage.py migrate --noinput`, which completed and seeded the Produce Categories.
4. Executed the review seed through a Django cursor:
   - Before: `CROP_TYPES` had 0 rows.
   - After run 1: 128 rows, 42 with a shelf life; fruit 44, grain 3, legume 7, vegetable 74.
   - After run 2: the same 128 and 42, so nothing new was added.
5. Dropped `fth_cropcheck` with `DROP DATABASE … WITH (FORCE)`, and confirmed it is gone.

The category foreign key to the Produce Category slug accepted every row.
