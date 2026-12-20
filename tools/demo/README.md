# Demo and browser check (development only)

A local demo of all four portals with demo accounts, plus a browser check:
screenshots of every page and 25 scripted flows. Use it to see a UI change
working and to check nothing broke. Nothing here is deployed.

## Set up once

From the repo root, in the project's virtual environment:

```
pip install -r tools/demo/requirements.txt   # app + dev + Playwright + S3 emulator
python -m playwright install chromium
npm install                                  # map renderer on the register pages
```

Put `POSTGRES_PASSWORD=...` in `.env` (see the main README). The tools turn
`DEBUG` on for the demo unless your environment turns it off.

## Commands

Every command is `python -m tools.demo [options] COMMAND`. The options come
before the command:

| Option | Default | What it does |
|---|---|---|
| `--db NAME` | `fth_demo` | The demo database. Must start with `fth_demo`. |
| `--port N` | `8000` | The website's port. The browser tools use `http://127.0.0.1:N`. |
| `--host NAME` | none | Another name the website answers to, e.g. your LAN address to try it on a phone. Repeatable. `FTH_DEMO_HOSTS="a b"` adds more. |
| `--road-port N` | `8765` | Road-distance stand-in (straight line × 1.3) |
| `--storage-port N` | `5050` | Photo storage emulator (moto, in place of R2) |

| Command | What it does |
|---|---|
| `reset` | Drops and rebuilds the demo database (historical schema, migrations), then seeds the demo world |
| `serve` | Starts the road-distance stand-in and the photo storage emulator if nothing runs on their ports, creates this demo's bucket, then runs the website. Ctrl+C stops it all. |
| `stand-ins` | Runs only the two stand-ins, until Ctrl+C |
| `states` | Creates Orders in every state (needs the website running) |
| `skip-ahead ORDER HOURS` | Pretends HOURS have passed for one Order, then runs the deadline job |
| `screens OUT [portal ...]` | Screenshots every page of every portal (`buyer farmer mover staff`) at 390 and 1366 px wide into `OUT`, with `index.json` and `index.html` |
| `flows [--out DIR]` | Runs the 25 scripted flows; prints PASS or FAIL per flow and exits 1 if any fail. Screenshots of failures go to `DIR` (default: a temp folder). |
| `audit OUT [portal ...]` | Clicks every visible button (`buyer buyer2 farmer mover staff`) and records what each did in `OUT/results.json` |

The demo uses Fake GCash, so Buyers pay on a local page and no money moves.
Every account's password is `DemoPass123!`: `demo_farmer`, `demo_buyer`,
`demo_buyer2`, `demo_mover`, and `demo_staff` for the Staff dashboard.

## The browser check

The flows expect a freshly reset demo. In one terminal:

```
python -m tools.demo reset
python -m tools.demo serve
```

In another:

```
python -m tools.demo flows
python -m tools.demo screens ../screens/after
```

## Several demos at once

Give each its own database and port, e.g. for ticket 07:

```
python -m tools.demo --db fth_demo_t07 --port 8107 reset
python -m tools.demo --db fth_demo_t07 --port 8107 serve
python -m tools.demo --db fth_demo_t07 --port 8107 flows
```

The stand-ins are shared: the first `serve` starts them and later ones use
them. When the `serve` that runs them stops, another running `serve` starts
its own within a few seconds, and each `serve` recreates its bucket if it is
missing. Each demo database keeps its photos in its own bucket
(`fth-demo-t07`); photos kept by a stand-in that stopped are lost.

## Safety

CI runs the same check on every push and pull request (the `browser-flows`
job in `.github/workflows/ci.yml`): reset, `serve` in the background, then
`flows`, with screenshots of failures kept as the `flow-failures` artifact.

Every command refuses to run unless DEBUG is on, the database is on this
computer (`localhost`, `127.0.0.1`, `::1`) and its name starts with
`fth_demo`. So `reset` can never drop your own development database.
`DATABASE_URL` is ignored: `--db` always decides.
