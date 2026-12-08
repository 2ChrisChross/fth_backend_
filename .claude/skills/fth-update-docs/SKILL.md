---
name: fth-update-docs
description: Update docs/ARCHITECTURE.md and docs/CHANGELOG.md after any change to code, schema, endpoints, settings or deploy steps in the Farm to Home backend. Use at the end of every change, and at the start of a session to catch up on commits nobody documented.
---

# Keep the architecture docs current

The project owner requires the architecture docs to describe the system as it
is, with a dated history of every change, until the project is finished.

## When to run

- At the end of any task that changed behaviour, models, migrations, endpoints,
  permissions, throttles, settings, env vars, commands or deploy steps.
- At the start of a session: compare `git log` against the **"Last commit
  documented"** marker at the top of `docs/CHANGELOG.md`, and document any newer
  commits.

Pure refactors with no behaviour change only need a one-line changelog entry.

## Steps

1. **Collect the facts** from the diff (`git diff`, `git diff --stat`, or
   `git show <commit>`). Note:
   - new or changed migrations (`*/migrations/00NN_*.py`);
   - new or changed routes (`*/api_urls.py`, `*/web_urls.py`, `dashboard/urls.py`);
   - authentication, permission and throttle classes;
   - env vars read (`os.environ`);
   - new management commands.
2. **Add a changelog entry** to `docs/CHANGELOG.md`:
   - Put it under `## Unreleased`, or under a dated heading with the commit hash
     once committed.
   - Use the template at the top of that file: What, Why, Migrations, API
     impact, Config/ops, Files.
   - Once the commit is known, move the entry out of "Unreleased" and update
     "Last commit documented".
3. **Update the matching sections of `docs/ARCHITECTURE.md`:**

   | Change | Sections |
   |---|---|
   | Endpoint | §5 Routing map, plus the domain section (§7–§14) |
   | Model or migration | §17 Data model: tables, constraints, latest migration per app; update the mermaid ER diagram if relationships changed |
   | Authentication or roles | §6 |
   | R2 or uploads | §8 |
   | Rate limits | §18 |
   | Env var or deploy step | §3 |
   | Gap fixed or found | §20 Known gaps and risks (remove fixed items, add new ones) |

   Also bump **"Documented state"** and **"Last updated"** at the top.
4. **If any endpoint changed**, update its entry in `API_GUIDE.md` (the single
   complete API reference). For mobile-facing changes, update `farmers/MOBILE_API_CHANGELOG.md`
   too, including its "Migrations to apply" list.
5. **Check accuracy:** every file path you link must exist, and every claim must
   come from the code, not from memory. Write in plain statements and link to
   files using relative paths.

## Style

- Present tense for ARCHITECTURE.md ("Orders lock the crop row…"). Past tense
  for the changelog.
- Record facts, not plans. Planned work belongs in §20 or in the backlog, never
  described as if it already exists.
- Never include secrets, real user data or credentials.
