# 44: Region III Crop Types seeded automatically

**Source:** Owner, 2026-12-20: "put as much crop types as possible into the seed for region III crops". Decided the same day: automatic, not a file run by hand.

**What to build:** A data migration in `farmers` that adds the Region III Crop Types from `database_migrations/region_iii_crop_types_review_seed.sql`, as extended by the research in `.scratch/capstone-scope/region-iii-crop-types.md`. It runs on the next deploy and after every wipe.

- Adds a Crop Type only if no Crop Type has that name (case and outer spaces ignored). An existing Crop Type keeps its name and category; its shelf life is filled in only where it is empty, never overwritten, because Staff may have set it.
- Adds each crop's local names as **Crop Aliases** for SMS, skipping any name that is already a Crop Type or an alias of another Crop Type.
- Undoing the migration removes nothing (Staff may have used the rows).
- Gets its categories from the seeded Produce Categories (fruit, vegetable, grain, legume).
- The SQL review file stays as the readable source list, with a note that the migration now applies it.

**Blocked by:** the Region III crop research (running 2026-12-20), and ticket 43 if both add a `farmers` migration (number this one after it).

**Status:** needs-info (until the research is in)

- [ ] Data migration adding missing Crop Types and filling empty shelf lives only
- [ ] Crop Aliases from local names, with no clashes
- [ ] Tests: a fresh database gets every row; running it on a database that already has some (including a Staff-changed shelf life) changes nothing Staff set; aliases never clash
- [ ] Docs: docs/ARCHITECTURE.md (what a wipe restores), docs/CHANGELOG.md, the SQL file's header

## Comments
