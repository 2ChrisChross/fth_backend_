# 44: Region III Crop Types seeded automatically

**Source:** Owner, 2026-12-20: "put as much crop types as possible into the seed for region III crops". Decided the same day: automatic, not a file run by hand.

**What to build:** A data migration in `farmers` that adds the Region III Crop Types from `database_migrations/region_iii_crop_types_review_seed.sql`, as extended by the research in `.scratch/capstone-scope/region-iii-crop-types.md`. It runs on the next deploy and after every wipe.

- Adds a Crop Type only if no Crop Type has that name (case and outer spaces ignored). An existing Crop Type keeps its name and category; its shelf life is filled in only where it is empty, never overwritten, because Staff may have set it.
- Adds each crop's local names as **Crop Aliases** for SMS, skipping any name that is already a Crop Type or an alias of another Crop Type.
- Undoing the migration removes nothing (Staff may have used the rows).
- Gets its categories from the seeded Produce Categories (fruit, vegetable, grain, legume).
- The SQL review file stays as the readable source list, with a note that the migration now applies it.

**Owner's decisions (2026-12-20), after the research** (`.scratch/capstone-scope/region-iii-crop-types.md`, 128 rows):
- **Plant parts stay separate** Crop Types (Green Papaya and Papaya, Young and Mature Coconut, Sweet Potato Tops, Taro Leaves and so on).
- **A new Produce Category "Nuts"** (slug `nut`), seeded by this migration, holds Cashew and Pili Nut.
- **Pechay: 2 days** (Acedo 1997, measured open-air), not 5. Change the SQL review file to match.
- **Weak shelf-life figures stay blank** (NULL) for Staff to fill: Taro 8, Mature Coconut 120, Duhat 4, Asparagus 5, Radish 5, Spinach 5, Baby Corn 5, Basil 5, Lime 14, Banana 11, Pineapple 3 (the research notes' "weakest shelf lives used"). The other sourced figures are seeded. Change the SQL review file to match.
- The migration never overwrites a shelf life Staff set; it only fills an empty one.

**Blocked by:** none (research in). If ticket 43 also adds a `farmers` migration, number this one after it at merge.

**Status:** resolved (branch cap-44-region-iii-crop-seed)

- [x] Data migration adding missing Crop Types and filling empty shelf lives only
- [x] Crop Aliases from local names, with no clashes
- [x] Tests: a fresh database gets every row; running it on a database that already has some (including a Staff-changed shelf life) changes nothing Staff set; aliases never clash
- [x] Docs: docs/ARCHITECTURE.md (what a wipe restores), docs/CHANGELOG.md, the SQL file's header

## Comments

**2026-12-20, agent.** Built as `farmers/migrations/0026_region_iii_crop_types.py` (after `0024_produce_categories`; renumber after ticket 43's migration at merge if it adds one). Decisions:
- The list is a frozen tuple in the migration, so it never changes with the SQL file. `farmers/test_region_iii_crop_seed.py` checks that the SQL file's insert matches it row for row (name, category, shelf life), so a later edit of the file without a new migration fails a test.
- Counts on a fresh database: 128 Crop Types (vegetable 74, fruit 42, legume 7, grain 3, nut 2), 31 with a shelf life, 131 Crop Aliases. Checked on a scratch database `fth_seedcheck` (schema SQL, `migrate`, reverse to 0024 removes nothing, re-apply adds nothing), then dropped.
- Names are compared with case and all extra spaces ignored (not only outer ones), as SMS matches them, so "Bell  Pepper" is not added again.
- Nuts: slug `nut`, name "Nuts", added only if missing; a category already named Nuts under another key is used instead, so the unique name rule cannot stop the deploy. A crop whose category key is missing (Staff deleted an unused one) is added with no category for Staff to choose.
- Aliases: lower case; the research's local-names column, minus notes ("ripe", "corms", "red and white") and English names Farmers would not text (sapodilla, soursop, Java plum, Malabar spinach, water spinach). Kept English or variety names Farmers do text: cherry tomato, finger pepper, bok choy, shallot, guapple, honeydew, muskmelon, cantaloupe, star fruit, camote tops, Baguio beans, Kentucky beans, and the banana and mango varieties (saba, lakatan, latundan, bungulan, cavendish; carabao, piko; "indian" left out as too generic). Two names not in the column, added as the obvious local names: "mangga" (Mango) and "malunggay" (Moringa Leaves, the usual sense). Also PSA spellings: sitao, camatchili, tugue, alucon, aratelis, manzanita. No Kapampangan names: the research has none; Staff can add them on Crop names.
- On an existing database the aliases go to the oldest Crop Type of that name (as SMS finds it); every empty shelf life of that name is filled. A name that is already a Crop Type's name or any alias is skipped, so nothing moves between crops.
- The SQL review file now fills only empty shelf lives (it overwrote them before), and adds the Nuts category if missing, so running it by hand agrees with the migration.

**2026-12-20, lead (merge).** Renumbered to `farmers/migrations/0026_region_iii_crop_types.py`, after ticket 43's `0025_crop_type_proposals`, which it now depends on. Seeded rows take `proposal_status` `approved` (the column default). ARCHITECTURE §20 item renumbered 41 (43 took 40).
