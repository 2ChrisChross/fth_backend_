# 03: CI checks the working branch and the browser flows; the deploy is written down as code

**What to build:**
1. `.github/workflows/ci.yml` runs on pushes to `ui-refresh` too (keep the existing branches and PRs).
2. A second CI job runs the demo browser check headless: Postgres service, Python deps incl. `tools/demo/requirements.txt`, `python -m playwright install --with-deps chromium`, `npm ci`/`npm install`, `python -m tools.demo reset`, `serve` in the background, wait for it, `flows` (21 must pass), and upload failure screenshots as an artifact. Reduce flakiness where cheap (replace fixed sleeps in `tools/demo/flows.py` with waits for a condition where it's simple), without changing what the flows check.
3. `render.yaml` (Render Blueprint) describing what is today set by hand: the web service (build: pip install, npm install, map tile download if the docs say so, `collectstatic`; start: gunicorn as documented; pre-deploy `migrate`), and both cron jobs (`process_order_deadlines` every 15 minutes, `run_daily_maintenance` daily) with their commands. Secrets and per-environment values as `sync: false` env vars; never commit values. Don't invent a plan, region or service name that the docs don't state: mark them clearly for the owner to fill in. Read README/ARCHITECTURE/ADMIN_GUIDE for the real commands.

**Blocked by:** None (can start immediately).

**Status:** resolved (merged in 9cb8bfc)

- [ ] CI triggers on `ui-refresh` pushes
- [ ] Browser-flows job defined; run it locally the way CI would (same commands) and show 21/21
- [ ] `render.yaml` matches the documented build/start/migrate/collectstatic and both cron jobs; no secret values; owner-to-fill items marked
- [ ] README/ARCHITECTURE (deployment) and CHANGELOG updated, including how to adopt the Blueprint without breaking the existing hand-made services

## Notes from the build
- Owner to fill in `render.yaml` before connecting the Blueprint: the exact names of the three existing Render services (a name that matches nothing creates a duplicate, e.g. a second deadline job), `plan` and `region`, a full `PYTHON_VERSION`, confirm the gunicorn start command, and the daily job's time (set to `0 19 * * *` UTC = 03:00 Manila). Follow "Adopting the Blueprint" in ARCHITECTURE §3.
- The CI browser-flows job has not run on GitHub yet (nothing pushed); its exact commands ran locally, 21/21 four times; run time 110 s → ~80 s.
- Follow-ups (not done): six fixed sleeps after Staff form posts remain; ADMIN_GUIDE's test command is out of date (`shared.tests`, `..\env`).
