-- Region III crop types: the readable source list.
--
-- APPLIED AUTOMATICALLY: migration farmers.0025_region_iii_crop_types (capstone
-- ticket 44) now applies this list on every `migrate`, including after a wipe,
-- with each crop's local names as Crop Aliases. It keeps its own frozen copy,
-- so editing this file changes no database; a change here needs a new
-- migration. Running this file by hand is no longer needed. The owner's
-- decisions of 2026-12-20 are applied here and in the migration: Pechay 2 days
-- (S29's measured trial, not S9); the weakest figures (Taro, Mature Coconut,
-- Duhat, Asparagus, Radish, Spinach, Baby Corn, Basil, Lime, Banana,
-- Pineapple) are NULL for Staff to fill; Cashew and Pili Nut are in a new
-- Produce Category "Nuts" (key nut); plant parts stay separate rows.
--
-- This catalogue is not exhaustive and does not establish that each crop is
-- commercially available in every province. Regional evidence includes farm
-- production, demonstrations, research, and planned support.
--
-- Before use:
-- 1. Back up the target database and review this list with local stakeholders.
-- 2. Compare existing crop names, local names and varieties; reconcile aliases
--    manually. The name comparison below only handles case and outer spaces.
--    It does not merge aliases. Duplicate matching names abort the transaction.
-- 3. Decide whether the categories and distinction between pepper types
--    suit the application. A category is the key of a Produce Category
--    Staff keep (fruit, vegetable, grain or legume are seeded; capstone
--    tickets 05 and 25; nut by farmers.0025, ticket 44, and below if
--    missing); root crops, ginger and the mushrooms are vegetables. This
--    script fills in the shelf life of a matching name only where it is
--    empty, never overwriting one Staff set, and leaves names and
--    categories unchanged.
-- 4. Run only with explicit approval on the intended PostgreSQL database.
--    This file inserts reference types, not farm crops or stock.
--
-- Shelf-life assumptions:
-- * Estimates are approximate whole days after harvest for sound, whole,
--   fresh, uncut produce kept shaded at warm ambient temperature, generally
--   around 25-30 C, without special coatings or refrigeration. The exact
--   conditions, cultivars, maturity and end points vary by source below.
-- * Where a source gives a range, the midpoint is rounded to a whole day;
--   otherwise the study's reported result is used. These are starting points,
--   not measured population averages or food-safety expiry dates. Some lots
--   deteriorate sooner; assess each lot and validate with local experts.
-- * NULL means insufficient comparable evidence, not unlimited freshness.
--   Fresh grains/legumes need prompt drying or processing; their safe storage
--   depends on moisture. Rice should ideally be dried within 24 hours (S10);
--   warm wet sorghum may need drying within hours (S11).
-- * The local seed_farms command substitutes seven days for NULL. That
--   simulator fallback is not a storage recommendation.
--
-- Shelf-life sources (S codes refer to the rows below):
-- S1: Mango controls averaged 4.0 and 4.67 days for two varieties at
--     approximately 30 C; 4 is their rounded mean, not a local cultivar study.
-- https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0347546
-- S2: Guava review reports 3-4 days at room temperature; rounded midpoint 4.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC10930470/
-- S3: Whole watermelon, 7-14 days at 20-25 C; rounded midpoint 11.
--     This cooler-temperature household guidance may overestimate warm life.
-- https://productlifespans.com/blogs/food-beverage-shelf-life/how-long-does-watermelon-last
-- S4: Uncoated eggplant 4, tomato 7, and okra 7 days at 29 +/- 2 C.
-- https://www.ajol.info/index.php/sa/article/view/270460/255635
-- S5: Untreated okra 3 days at ambient conditions. Okra's estimate 5 is the
--     midpoint of S4 and S5; the shorter observed life is 3 days.
-- https://econpapers.repec.org/RePEc:bjf:journl:v:11:y:2026:i:10:p:28-39
-- S6: Uncoated green chilli 5 days at 26 +/- 2 C; applied to both pepper
--     labels as an approximation, not proof for every pepper variety.
-- https://www.sciencedirect.com/science/article/pii/S0925521414000398
-- S7: Yardlong bean control 2-3 days; the abstract describes 15 C as ambient,
--     so the rounded midpoint 3 could overestimate life in warmer storage.
-- https://agris.fao.org/search/en/providers/122456/records/64722617f762bd4124ec8c7a
-- S8: Bitter gourd 3-4 days at 20 C; rounded midpoint 4 could overestimate
--     life in warmer storage.
-- https://hal.science/hal-05049073v1
-- S9: Philippine guide gives pechay 3-7 days at room temperature; midpoint 5.
-- https://orminagri.com/wp-content/uploads/2023/09/Shelf-Life-of-Vegetables-Legumes-at-Room-Temperature.pdf
-- S10: Fresh paddy drying guidance:
-- http://knowledgebank.irri.org/step-by-step-production/postharvest/drying
-- S11: Fresh sorghum drying guidance:
-- https://fieldreport.caes.uga.edu/publications/C1017/grain-sorghum-harvesting-drying-and-storing/
-- S12: Fresh cassava physiological deterioration starts at 24-72 hours;
--      2 days is the midpoint for onset, not a safe-use or expiration date.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC10011484/
-- S13: Ambient paddy straw mushrooms spoiled after two days; 1 day is a
--      conservative placeholder rather than a measured average.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC8076411/
-- S14: Lettuce visual-quality shelf life 7 days at 25 C, 51% RH.
-- https://bjas.bajas.edu.iq/index.php/bjas/article/view/3109
-- S15: Unpacked bottle gourd control 10 days at room temperature; actual
--      temperature is not specified in the abstract, so verify locally.
-- https://worldveg.tind.io/record/28302
-- S16: Kangkong 1 day in the open at 22-27 C (Vietnam; 3 days if bagged).
--      Abstract only; slightly cooler than our assumption.
-- https://phtnet.agri.cmu.ac.th/research/download/pdf/mg857.pdf
-- S17: USDA Agriculture Handbook 66, Garlic: cured bulbs keep 1-2 months
--      at 20-30 C and under 75% RH; the midpoint is entered as 45 days.
-- https://ageconsearch.umn.edu/record/348552/files/ah66rev.pdf
-- S18: Untreated 'Cardaba' banana 11 days at ambient (Mindanao; abstract
--      only; C not given). Acedo 1997 gives Saba 10.3 days at 29.1 C.
--      Cooking-banana figures; dessert types (Lakatan, Latundan) may differ.
-- https://mjst.ustp.edu.ph/index.php/mjst/article/view/1000
-- S19: 'Queen' pineapple control marketable 3 days at ambient (partial
--      abstract; C not given).
-- https://agris.fao.org/search/en/providers/122430/records/647369b72c1d629bc980a81e
-- S20: Untreated 'Hass' avocado discarded after 14 days at about 25 C,
--      53% RH (South Africa), not a local cultivar.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC7334236
-- S21: Soursop senescence began at 6 days at 28 +/- 2 C (NaOCl-dipped);
--      eating ripe at 3 days.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC9325311
-- S22: Sugar apple softened and split by 4 days at 28 +/- 2 C (abstract).
-- https://www.jstage.jst.go.jp/article/jafps1987/14/1/14_1_3/_article/-char/en
-- S23: Lime control 18 days at 26.4 C, 64% RH (Thailand); with S24 the
--      midpoint is 14; the shorter observed life is 10 days.
-- https://www.jstage.jst.go.jp/article/hortj/92/2/92_QH-033/_html/-char/en
-- S24: Lime control 10 days at 29 +/- 1 C, 74% RH (abstract only).
-- https://www.jstage.jst.go.jp/article/hortj/91/3/91_UTD-359/_article/-char/en
-- S25: Uncoated tangerine wilted after 8 days at 25 C (abstract only).
-- https://www.ishs.org/ishs-article/768_33
-- S26: Java plum (jamun) in bamboo baskets 4.0 days at room temperature;
--      the temperature is not stated, so verify locally.
-- https://www.phytojournal.com/archives/2021/vol10issue1/PartM/10-1-138-365.pdf
-- S27: Whole unhusked tender coconut: water good to day 5 at 27 +/- 2 C.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC3551135
-- S28: Mature coconut with husk 3-5 months at ambient (guideline, not a
--      trial); the 4-month midpoint is entered as 120 days.
-- https://www3.ctahr.hawaii.edu/oc/freepubs/pdf/F_N-45.pdf
-- S29: Acedo 1997: mature-green sweet pepper 8.1 days at 29.1 C, 78% RH.
-- https://transactions.nast.ph/wp-content/uploads/2026/03/TNP-1997-19_12_Improving-Quality-and-Shelf-Life-of-Vegetables-and-Fruits.pdf
-- S30: Malunggay leaves, alugbati and pako 2 days at 25.7 C, 84% RH,
--      regardless of treatment (unwrapped ambient control included).
-- https://cgspace.cgiar.org/items/119d6ca1-8e40-464b-85ed-0e267b90a7ef
-- S31: Unpackaged moringa pods 4.00 days at 25-28 C (Bangladesh).
-- https://www.banglajol.info/index.php/JBAU/article/view/73635
-- S32: Mustard greens "one day or less" at 27-34 C (Laos; abstract only).
-- https://phtnet.agri.cmu.ac.th/research/download/pdf/mg873.pdf
-- S33: Jute mallow (saluyot) tops 2 days at 28 C (abstract only).
-- https://ukdr.uplb.edu.ph/pas/vol109/iss2/15
-- S34: Unwrapped cucumber at 29-33 C: 2 days in the abstract, 4 in the
--      results; the midpoint 3 is entered.
-- https://pmc.ncbi.nlm.nih.gov/articles/PMC3550898
-- S35: Green beans 2-3 days at 21.9-33.5 C; rounded midpoint 3 (abstract).
-- https://www.ishs.org/ishs-article/1364_53
-- S36: Asparagus lost commercial value after 5 days in a carton; the paper
--      reports the room temperature inconsistently (26.3 C or 21.5-22.5 C).
-- https://www.jstage.jst.go.jp/article/jjshs1/83/4/83_CH-113/_html/-char/en
-- S37: FAO edible-aroids compendium: taro corms unfit after 5-10 days in
--      traditional ambient storage; midpoint 8 (secondary compilation).
-- https://www.fao.org/fileadmin/user_upload/inpho/docs/Post_Harvest_Compendium_-_Edible_aroids.pdf
-- S9 gave radish, spinach, baby corn and basil 3-7 days (midpoint 5). That
--      UPLB infographic gives no conditions and may assume bagging; measured
--      trials found pechay 2.3 days (S29's paper), so pechay is 2 and those
--      four are NULL (owner, 2026-12-20).
-- Left NULL as too weak (owner, 2026-12-20), sources kept for Staff: Banana
--      (S18), Pineapple (S19), Duhat (S26), Mature Coconut (S28), Lime (S23,
--      S24), Asparagus (S36), Taro (S37).
--
-- The lock prevents concurrent writes while this script checks and inserts.
-- It cannot prevent future inserts of duplicates. There is no unique name
-- constraint; create one only after separately resolving existing duplicates.
--
-- Regional sources, with each row marked by source code(s):
-- R1: Mabalacat lowland vegetables, planted and harvested:
-- https://rfo3.da.gov.ph/index.php/harvest-festival-ng-isinagawang-lowland-vegetable-techno-demo-idinaos-sa-mabalacat-city/
-- R2: Regional vegetable and legume production; rice and onion:
-- https://rfo3.da.gov.ph/index.php/lowland-vegetable-and-legumes-stakeholders-meeting-isinagawa/
-- R3: Regional research and demonstrations, including feed crops:
-- https://rfo3.da.gov.ph/index.php/research-outreach-station-for-hillyland-development-2/
-- R4: Tarlac farm: guava, rice and two mushroom types:
-- https://rfo3.da.gov.ph/index.php/win-na-win-ang-mushroom-queen-ng-tarlac/
-- R5: Regional mango-grower programme:
-- https://rfo3.da.gov.ph/index.php/supply-and-delivery-of-pesticides-for-distribution-to-the-mango-growers-associations-and-cooperatives-in-central-luzon-under-the-hvcdp-fy-2025-regular-program/
-- R6: Regional calamansi production:
-- https://rfo3.da.gov.ph/index.php/pasilidad-para-sa-calamansi-processing-at-vegetable-cold-storage-ipinagkaloob-ng-da-region-3/
-- R7: Dinalupihan project, including watermelon:
-- https://rfo3.da.gov.ph/index.php/10-farmers-10-eclectic-dinalupihan-project-seeing-success/
-- R8: Regional office planting: pechay and lettuce:
-- https://rfo3.da.gov.ph/index.php/sama-samang-pagtatanim-isinagawa-ng-da-rfo-3/
-- R9: Planned ginger planting-material distribution in Region III:
-- https://rfo3.da.gov.ph/index.php/supply-and-delivery-of-4000-kilograms-luya-rhizomes-to-be-distributed-to-indigenous-people-group-of-region-3-under-da-4ks-program-cy-2023-with-pr-no-2023-01-0166-and-abc-of-php-600000-00/
-- R10-R13: Philippine Statistics Authority OpenSTAT, annual volume of
--      production by province, 2023-2025, queried 2026-12-20. A row cites
--      one if Region III produced at least 1 tonne in one of those years.
--      They also support several of the national candidates listed below,
--      which are now in the insert.
-- R10: Fruit Crops:
-- https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0072E4EVCP2.px/
-- R11: Vegetables and Root Crops:
-- https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0082E4EVCP3.px/
-- R12: Non-Food and Industrial Crops (coconut, cashew, pili, oregano):
-- https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0072E4EVCP1.px/
-- R13: Palay and Corn (cross-check for the rice and corn rows):
-- https://openstat.psa.gov.ph/PXWeb/pxweb/en/DB/DB__2E__CS/0012E4EVCP0.px/
--
-- Candidates NOT included in the executable insert (checked 2026-12-20):
-- strawberry, kale, carrot, cabbage, potato, broccoli, cauliflower, celery,
-- zucchini, parsley and mint (yerba buena) show no Region III production in
-- PSA 2023-2025 (R10-R13); coriander, chives and mint fall under 1 t a year;
-- cherry tomato is an alias of Tomato. Reasons for every skipped candidate are
-- in .scratch/capstone-scope/region-iii-crop-types.md.

BEGIN;

LOCK TABLE "CROP_TYPES" IN SHARE ROW EXCLUSIVE MODE;

-- Cashew and Pili Nut need the Nuts category (farmers.0025 adds it too).
INSERT INTO "PRODUCE_CATEGORIES" ("slug", "name", "created_at")
SELECT 'nut', 'Nuts', now()
WHERE NOT EXISTS (
    SELECT 1 FROM "PRODUCE_CATEGORIES"
    WHERE "slug" = 'nut' OR lower("name") = 'nuts'
);

CREATE TEMPORARY TABLE crop_type_review_seed (
    crop_name TEXT PRIMARY KEY,
    category TEXT,
    base_shelf_life_days SMALLINT CHECK (base_shelf_life_days > 0)
) ON COMMIT DROP;

INSERT INTO crop_type_review_seed (crop_name, category, base_shelf_life_days)
VALUES
    ('Mango', 'fruit', 4),                     -- R5; S1
    ('Calamansi', 'fruit', NULL),              -- R6; kalamansi
    ('Guava', 'fruit', 4),                     -- R4; bayabas, S2
    ('Watermelon', 'fruit', 11),               -- R7; pakwan, S3
    ('Eggplant', 'vegetable', 4),              -- R1, R2; talong, S4
    ('Tomato', 'vegetable', 7),                -- R1, R2; kamatis, S4
    ('Hot Pepper', 'vegetable', 5),            -- R1; hot chili, S6
    ('Siling Panigang', 'vegetable', 5),       -- R1; long green chili, S6
    ('Squash', 'vegetable', NULL),             -- R1, R2; kalabasa
    ('String Bean', 'vegetable', 3),           -- R1, R2; sitaw, S7
    ('Bitter Gourd', 'vegetable', 4),          -- R1, R2; ampalaya, S8
    ('Okra', 'vegetable', 5),                  -- R1; S4, S5
    ('Sponge Gourd', 'vegetable', NULL),       -- R1; patola
    ('Bottle Gourd', 'vegetable', 10),         -- R1; upo, S15
    ('Onion', 'vegetable', NULL),              -- R2, R3; sibuyas
    ('Pechay', 'vegetable', 2),                -- R8; bok choy, S29 (Acedo 1997)
    ('Lettuce', 'vegetable', 7),               -- R8; S14
    ('Peanut', 'legume', NULL),                -- R2, R3; mani
    ('Mung Bean', 'legume', NULL),             -- R2, R3; monggo
    ('Soybean', 'legume', NULL),               -- R3; research/feed
    ('Sweet Potato', 'vegetable', NULL),       -- R3; kamote
    ('Cassava', 'vegetable', 2),               -- R3; kamoteng kahoy, S12
    ('Yam Bean', 'vegetable', NULL),           -- R3; singkamas
    ('Rice', 'grain', NULL),                   -- R2, R3, R4; palay, S10
    ('Corn', 'grain', NULL),                   -- R3; yellow corn, mais
    ('Sorghum', 'grain', NULL),                -- R3; research/feed, S11
    ('Ginger', 'vegetable', NULL),             -- R9; luya; was 'Spice'
    ('Oyster Mushroom', 'vegetable', NULL),    -- R4; kabuteng pamaypay; was 'Mushroom'
    ('Paddy Straw Mushroom', 'vegetable', 1),  -- R4; kabuteng saging, S13; was 'Mushroom'
    ('Banana', 'fruit', NULL),                 -- R10; saging; Saba, Lakatan, Latundan, Bungulan; S18 weak
    ('Pineapple', 'fruit', NULL),              -- R10; pinya; S19 weak
    ('Papaya', 'fruit', NULL),                 -- R10; ripe; Hawaiian, Solo, native
    ('Melon', 'fruit', NULL),                  -- R10; honeydew, muskmelon/cantaloupe
    ('Star Apple', 'fruit', NULL),             -- R10; kaimito, caimito
    ('Santol', 'fruit', NULL),                 -- R10; cotton fruit
    ('Tamarind', 'fruit', NULL),               -- R10; sampalok, fruit
    ('Jackfruit', 'fruit', NULL),              -- R10; langka, ripe
    ('Avocado', 'fruit', 14),                  -- R10; abokado; S20
    ('Chico', 'fruit', NULL),                  -- R10; tsiko, sapodilla
    ('Guyabano', 'fruit', 6),                  -- R10; soursop; S21
    ('Pomelo', 'fruit', NULL),                 -- R10; suha
    ('Atis', 'fruit', 4),                      -- R10; sugar apple; S22
    ('Duhat', 'fruit', NULL),                  -- R10; Java plum; S26 weak
    ('Dragon Fruit', 'fruit', NULL),           -- R10; pitaya
    ('Rambutan', 'fruit', NULL),               -- R10
    ('Breadfruit', 'fruit', NULL),             -- R10; rimas
    ('Canistel', 'fruit', NULL),               -- R10; tiesa, chesa
    ('Camachile', 'fruit', NULL),              -- R10; kamatsile; PSA Camatchili
    ('Mandarin', 'fruit', 8),                  -- R10; dalanghita; S25
    ('Sineguelas', 'fruit', NULL),             -- R10; siniguelas, Spanish plum
    ('Lemon', 'fruit', NULL),                  -- R10; limon
    ('Makopa', 'fruit', NULL),                 -- R10; wax apple
    ('Lime', 'fruit', NULL),                   -- R10; dayap; S23, S24 weak
    ('Mabolo', 'fruit', NULL),                 -- R10; velvet apple
    ('Bignay', 'fruit', NULL),                 -- R10
    ('Aratiles', 'fruit', NULL),               -- R10; Jamaican cherry; PSA Aratelis (Manzanita)
    ('Balimbing', 'fruit', NULL),              -- R10; star fruit, carambola
    ('Lanzones', 'fruit', NULL),               -- R10; lansones
    ('Grapes', 'fruit', NULL),                 -- R10; ubas; red and green
    ('Karamay', 'fruit', NULL),                -- R10; PSA Karamay
    ('Pomegranate', 'fruit', NULL),            -- R10; granada
    ('Miracle Fruit', 'fruit', NULL),          -- R10
    ('Mulberry', 'fruit', NULL),               -- R10; amoras
    ('Orange', 'fruit', NULL),                 -- R10; kahel
    ('Lipote', 'fruit', NULL),                 -- R10
    ('Young Coconut', 'fruit', 5),             -- R12; buko; S27
    ('Mature Coconut', 'fruit', NULL),         -- R12; niyog; S28 weak
    ('Cashew', 'nut', NULL),                   -- R12; kasoy; raw nuts
    ('Pili Nut', 'nut', NULL),                 -- R12; pili
    ('Kangkong', 'vegetable', 1),              -- R11; water spinach, swamp cabbage; S16
    ('Taro', 'vegetable', NULL),               -- R11; gabi, corms; S37 weak
    ('Taro Leaves', 'vegetable', NULL),        -- R11; dahon ng gabi, with stem
    ('Taro Runners', 'vegetable', NULL),       -- R11; gabi runner
    ('Garlic', 'vegetable', 45),               -- R11; bawang, dried bulb; S17
    ('Radish', 'vegetable', NULL),             -- R11; labanos; S9 weak
    ('Greater Yam', 'vegetable', NULL),        -- R11; ubi, purple yam
    ('Lesser Yam', 'vegetable', NULL),         -- R11; tugi; PSA Tugue
    ('Arrowroot', 'vegetable', NULL),          -- R11; uraro
    ('Banana Blossom', 'vegetable', NULL),     -- R11; puso ng saging
    ('Bell Pepper', 'vegetable', 8),           -- R11; sweet pepper; S29
    ('Cucumber', 'vegetable', 3),              -- R11; pipino; S34
    ('Sweet Potato Tops', 'vegetable', NULL),  -- R11; talbos ng kamote, camote tops
    ('Squash Tops', 'vegetable', NULL),        -- R11; talbos ng kalabasa
    ('Bitter Gourd Leaves', 'vegetable', NULL),-- R11; dahon ng ampalaya
    ('Chili Pepper Leaves', 'vegetable', NULL),-- R11; dahon ng sili
    ('Chayote Tops', 'vegetable', NULL),       -- R11; talbos ng sayote
    ('Cowpea Tops', 'vegetable', NULL),        -- R11; talbos ng paayap
    ('Cassava Tops', 'vegetable', NULL),       -- R11; talbos ng kamoteng kahoy
    ('Alugbati', 'vegetable', 2),              -- R11; Malabar spinach; S30
    ('Jute Mallow', 'vegetable', 2),           -- R11; saluyot; S33
    ('Mustard Greens', 'vegetable', 1),        -- R11; mustasa; S32
    ('Spinach', 'vegetable', NULL),            -- R11; S9 weak
    ('Amaranth', 'vegetable', NULL),           -- R11; kulitis
    ('Chinese Cabbage', 'vegetable', NULL),    -- R11; wombok, pechay Baguio
    ('Edible Fern', 'vegetable', 2),           -- R11; pako; S30
    ('Moringa Leaves', 'vegetable', 2),        -- R11; dahon ng malunggay; S30
    ('Moringa Pods', 'vegetable', 4),          -- R11; bunga ng malunggay; S31
    ('Chinese Malunggay', 'vegetable', NULL),  -- R11; PSA Chinese malunggay
    ('Papait', 'vegetable', NULL),             -- R11; sasalida
    ('Alibangbang Leaves', 'vegetable', NULL), -- R11; kulibangbang
    ('Alukon', 'vegetable', NULL),             -- R11; himbabao flowers; PSA Alucon
    ('Katuray Flowers', 'vegetable', NULL),    -- R11; katuray
    ('Bagbagkong Flowers', 'vegetable', NULL), -- R11; sabidokong
    ('Tamarind Flowers', 'vegetable', NULL),   -- R11; bulaklak ng sampalok
    ('Young Jackfruit', 'vegetable', NULL),    -- R11; langkang hilaw
    ('Green Papaya', 'vegetable', NULL),       -- R11; papayang hilaw
    ('Breadnut', 'vegetable', NULL),           -- R11; kamansi
    ('Wax Gourd', 'vegetable', NULL),          -- R11; kundol
    ('Kamias', 'vegetable', NULL),             -- R11; bilimbi; PSA lists it as a vegetable
    ('Bamboo Shoots', 'vegetable', NULL),      -- R11; labong
    ('Coconut Pith', 'vegetable', NULL),       -- R11; ubod
    ('Baby Corn', 'vegetable', NULL),          -- R11; young corn; S9 weak
    ('Asparagus', 'vegetable', NULL),          -- R11; S36, S9 weak
    ('Winged Bean', 'vegetable', NULL),        -- R11; sigarilyas, pods
    ('Snap Bean', 'vegetable', 3),             -- R11; habichuelas, Baguio beans, Kentucky beans; S35
    ('Cowpea', 'vegetable', NULL),             -- R11; paayap, green pods
    ('Spring Onion', 'vegetable', NULL),       -- R11; sibuyas dahon
    ('Chinese Celery', 'vegetable', NULL),     -- R11; kinchay
    ('Basil', 'vegetable', NULL),              -- R11; balanoy; S9 weak
    ('Lemongrass', 'vegetable', NULL),         -- R11; tanglad
    ('Pandan Leaves', 'vegetable', NULL),      -- R11; pandan
    ('Oregano', 'vegetable', NULL),            -- R12; Philippine oregano
    ('Turmeric', 'vegetable', NULL),           -- R11; luyang dilaw
    ('Annatto', 'vegetable', NULL),            -- R11; achuete, atsuete
    ('Lima Bean', 'legume', NULL),             -- R11; patani
    ('Kidney Bean', 'legume', NULL),           -- R11; red and white
    ('Pigeon Pea', 'legume', NULL),            -- R11; kadios
    ('Black Bean', 'legume', NULL);            -- R11

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM "CROP_TYPES" AS existing
        JOIN crop_type_review_seed AS seed
            ON lower(btrim(existing."crop_name")) = lower(btrim(seed.crop_name))
        GROUP BY lower(btrim(existing."crop_name"))
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate crop names match this seed; reconcile them before running it';
    END IF;
END $$;

UPDATE "CROP_TYPES" AS existing
SET "base_shelf_life_days" = seed.base_shelf_life_days
FROM crop_type_review_seed AS seed
WHERE lower(btrim(existing."crop_name")) = lower(btrim(seed.crop_name))
    AND seed.base_shelf_life_days IS NOT NULL
    AND existing."base_shelf_life_days" IS NULL;

INSERT INTO "CROP_TYPES" ("crop_name", "category", "base_shelf_life_days")
SELECT seed.crop_name, seed.category, seed.base_shelf_life_days
FROM crop_type_review_seed AS seed
WHERE NOT EXISTS (
    SELECT 1
    FROM "CROP_TYPES" AS existing
    WHERE lower(btrim(existing."crop_name")) = lower(btrim(seed.crop_name))
);

COMMIT;
